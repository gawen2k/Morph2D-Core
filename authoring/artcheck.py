"""Measure a drawn portrait and its pieces before they are assembled, and say what to draw again.

Run it on the concept and the body as soon as they are drawn, with the colour map, and on the whole folder when
the hair is there. Positions come from the colour map; without one they are given by hand. Every check has a
value, the range it should lie in and a level: ok, look (outside a starting value, look at the picture) or
redraw. Nothing here changes a picture.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from . import images
from .model import Runtime

# Colours of the map, as authoring.assemble reads them.
KEYS = {"face": (255, 255, 0), "ear": (255, 0, 255), "neck": (255, 128, 0), "dress": (128, 0, 128),
        "white": (0, 255, 255), "iris": (0, 0, 255), "brow": (0, 0, 0), "upper": (255, 0, 0), "lower": (128, 0, 0),
        "nose": (0, 255, 0), "paper": (255, 255, 255)}
HAIR = ("back", "crown", "lockL", "lockR")
STEP = 2  # the map is read at every second pixel of every second row
# name: least and most that pass, least and most that are only worth a look
RANGES = {
    "tilt": (-5, 5, -7, 7),                 # degrees the line of the eyes leans
    "nod": (.25, .5, .15, .58),             # height of the ear below the eyes over that of the mouth
    "turn": (0, .22, 0, .35),               # nose beside the middle of the eyes over their distance
    "corners": (-2, 5, -4, 7),              # percent of its width the mouth's corners lie above its middle
    "brows": (-6, 100, -16, 100),           # percent of its length the inner end of a brow lies above the outer one
    "ears": (1, 1, 1, 1),
}
ROOM = {"side": (.10, .055), "top": (.04, .015)}  # share of the width or height free beside hair: enough, least


def _pieces(cells: set) -> list[set]:
    """Connected groups of (column, row), the largest first."""
    left, found = set(cells), []
    while left:
        todo = [left.pop()]
        group = set(todo)
        while todo:
            x, y = todo.pop()
            for near in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if near in left:
                    left.discard(near)
                    group.add(near)
                    todo.append(near)
        found.append(group)
    return sorted(found, key=len, reverse=True)


def _middle(cells) -> list[float]:
    return [STEP * sum(c[k] for c in cells) / len(cells) + STEP / 2 for k in (0, 1)]


def _box(cells) -> list[int]:
    xs, ys = [c[0] for c in cells], [c[1] for c in cells]
    return [STEP * min(xs), STEP * min(ys), STEP * (max(xs) + 1), STEP * (max(ys) + 1)]


def read_map(picture: tuple[int, int, bytes]) -> dict:
    """Where eyes, brows, ears, nose and mouth are, from a colour map."""
    width, height, rgba = picture
    areas: dict[str, set] = {name: set() for name in ("ear", "iris", "brow", "nose", "upper", "lower", "dress")}
    known: dict[bytes, str] = {}
    for row in range(0, height // STEP):
        line = rgba[4 * STEP * row * width:4 * (STEP * row + 1) * width]
        for column in range(width // STEP):
            pixel = line[4 * STEP * column:4 * STEP * column + 3]
            name = known.get(pixel)
            if name is None:
                name = known[pixel] = min(KEYS, key=lambda key: sum((a - b) ** 2 for a, b in zip(KEYS[key], pixel)))
            if name in areas:
                areas[name].add((column, row))
    found = {name: _pieces(cells) for name, cells in areas.items()}
    lips = _pieces(areas["upper"] | areas["lower"])
    least = {"iris": 2, "brow": 2, "nose": 1}
    missing = [name for name, count in least.items() if len(found[name]) < count or len(found[name][count - 1]) < 12]
    if missing or not lips:
        raise ValueError(f"The colour map does not show {', '.join(missing or ['the lips'])}")
    ears = [e for e in found["ear"] if len(e) > .1 * len(found["ear"][0])] if found["ear"] else []
    eyes = sorted(_middle(e) for e in found["iris"][:2])
    dress = found["dress"][0] if found["dress"] else set()  # without specks of its colour elsewhere
    return {"shoulders": STEP * min((c[1] for c in dress), default=height // STEP),
            # Clothes that the canvas cuts off on both sides leave no way to draw the whole figure smaller later.
            "fixed": min((c[0] for c in dress), default=9) < 2 and max((c[0] for c in dress), default=0) > width // STEP - 3,
            "eyes": eyes, "ears": [_middle(e) for e in ears],
            "nose": [_middle(found["nose"][0])[0], _box(found["nose"][0])[3]],
            "mouth": _box(lips[0]), "brows": sorted((_box(b) for b in found["brow"][:2]), key=lambda b: b[0])}


def _light(rgba, i):
    return .3 * rgba[i] + .59 * rgba[i + 1] + .11 * rgba[i + 2]


def _line(picture, box) -> list[tuple[int, float]]:
    """The darkest row of every column in a box, where one stands out, followed from the middle outwards."""
    width, height, rgba = picture
    x0, y0, x1, y1 = (max(0, round(box[0])), max(0, round(box[1])), min(width, round(box[2])), min(height, round(box[3])))
    columns = {}
    for x in range(x0, x1):
        values = [_light(rgba, 4 * (y * width + x)) for y in range(y0, y1)]
        plain = sorted(values)[len(values) // 2]
        dark = [(plain - v) ** 2 if v < plain - 25 else 0 for v in values]
        if sum(dark) and max(dark) > 900:
            columns[x] = dark
    if not columns:
        return []

    def centre(dark, near):
        low, high = (0, len(dark)) if near is None else (max(0, round(near) - 4), min(len(dark), round(near) + 5))
        total = sum(dark[low:high])
        return sum(k * dark[k] for k in range(low, high)) / total if total else None
    start = min(columns, key=lambda x: abs(x - (x0 + x1) / 2))
    first = max(range(len(columns[start])), key=columns[start].__getitem__)
    made = {start: centre(columns[start], first)}
    for way in (-1, 1):
        x, near, gap = start + way, made[start], 0
        while x0 <= x < x1 and gap < 5:
            here = centre(columns[x], near) if x in columns else None
            if here is None:
                gap += 1
            else:
                made[x], near, gap = here, here, 0
            x += way
    return [(x, y0 + made[x] + .5) for x in sorted(made)]


def corners(picture: tuple[int, int, bytes], mouth) -> float | None:
    """How far the corners of a closed mouth lie above its middle, in percent of its width."""
    wide, high = mouth[2] - mouth[0], mouth[3] - mouth[1]
    line = _line(picture, (mouth[0] - .12 * wide, mouth[1] - .15 * wide, mouth[2] + .12 * wide, mouth[1] + max(.75 * high, .2 * wide)))
    if len(line) < .5 * wide:
        return None
    span = line[-1][0] - line[0][0]

    def mean(low, high):
        rows = [y for x, y in line if low <= (x - line[0][0]) / span <= high]
        return sum(rows) / len(rows)
    return 100 * (mean(.35, .65) - (mean(0, .06) + mean(.94, 1)) / 2) / span


def pose(found: dict) -> dict:
    """Tilt, nod and turn of the head, measured along and across the line of the eyes."""
    (ax, ay), (bx, by) = found["eyes"]
    span = math.hypot(bx - ax, by - ay)
    u, v = (bx - ax) / span, (by - ay) / span

    def along(p):
        return (p[0] - (ax + bx) / 2) * u + (p[1] - (ay + by) / 2) * v

    def below(p):
        return -(p[0] - ax) * v + (p[1] - ay) * u
    mouth = found["mouth"]
    made = {"tilt": math.degrees(math.atan2(by - ay, bx - ax)), "turn": abs(along(found["nose"])) / span}
    if found["ears"]:
        made["nod"] = below(found["ears"][0]) / below([(mouth[0] + mouth[2]) / 2, (mouth[1] + mouth[3]) / 2])
    return made


def _judge(name, value) -> dict:
    low, high, least, most = RANGES[name]
    level = "ok" if low <= value <= high else "look" if least <= value <= most else "redraw"
    return {"check": name, "value": round(value, 3), "range": [low, high], "level": level}


def check_picture(picture: tuple[int, int, bytes], found: dict) -> list[dict]:
    """The checks a single picture of the whole figure can take."""
    checks = [_judge(name, value) for name, value in pose(found).items()]
    if "ears" in found:
        checks.append(_judge("ears", len(found["ears"])))
    lift = corners(picture, found["mouth"])
    checks.append(_judge("corners", lift) if lift is not None else
                  {"check": "corners", "value": None, "range": list(RANGES["corners"][:2]), "level": "look"})
    ends = []
    for side, (x0, y0, x1, y1) in enumerate(found.get("brows", ())):
        line = _line(picture, (x0, y0 - 3, x1, y1 + 3))
        if len(line) >= .5 * (x1 - x0):
            part = max(2, len(line) // 6)
            left, right = (sum(y for _, y in end) / part for end in (line[:part], line[-part:]))
            inner, outer = (right, left) if side == 0 else (left, right)
            ends.append(100 * (outer - inner) / (x1 - x0))
    if ends:
        checks.append(_judge("brows", min(ends)))
    return checks


def check_hair(name: str, picture: tuple[int, int, bytes]) -> tuple[list[dict], list[int]]:
    """Whether a hair piece on green hangs together and runs out instead of being cut off. Also gives its box."""
    width, height, rgba = picture
    cells = set()
    for row in range(height // STEP):
        line = rgba[4 * STEP * row * width:4 * (STEP * row + 1) * width]
        for column in range(width // STEP):
            i = 4 * STEP * column
            if line[i + 1] - max(line[i], line[i + 2]) < 60:
                cells.add((column, row))
    groups = _pieces(cells)
    if not groups:
        return [{"check": f"{name}: pieces", "value": 0, "range": [.99, 1], "level": "redraw"}], [0, 0, 0, 0]
    share = len(groups[0]) / len(cells)
    checks = [{"check": f"{name}: pieces", "value": round(share, 4), "range": [.99, 1],
               "level": "ok" if share >= .99 else "look" if share >= .95 else "redraw"}]
    # A strand that ends in a level line was cut off. Its end is as wide as the strand just above.
    whole, flat = groups[0], 0
    last = height // STEP - 2
    for column, row in whole:
        if (column, row + 1) in whole or (column - 1, row) in whole and (column - 1, row + 1) not in whole or row >= last:
            continue
        run = 1
        while (column + run, row) in whole and (column + run, row + 1) not in whole:
            run += 1
        above = sum((column + k, row - 6) in whole for k in range(run))
        if run >= .02 * width / STEP and above >= .8 * run:
            flat = max(flat, STEP * run)
    checks.append({"check": f"{name}: cut end px", "value": flat, "range": [0, 0], "level": "ok" if not flat else "look"})
    return checks, _box(whole)


def figure_box(picture: tuple[int, int, bytes], until: int) -> list[int]:
    """Box of what stands out from the paper above a row. The paper is what the upper corners show."""
    width, height, rgba = picture
    sky = [rgba[4 * i:4 * i + 3] for i in (width * 4 + 4, width * 4 + width - 5)]
    paper = [sum(p[k] for p in sky) / 2 for k in range(3)]
    cells = set()
    for row in range(min(until, height) // STEP):
        line = rgba[4 * STEP * row * width:4 * (STEP * row + 1) * width]
        for column in range(width // STEP):
            i = 4 * STEP * column
            if abs(line[i] - paper[0]) + abs(line[i + 1] - paper[1]) + abs(line[i + 2] - paper[2]) > 75:
                cells.add((column, row))
    groups = _pieces(cells)
    if not groups:
        raise ValueError("Nothing stands out from the paper")
    return _box(groups[0])


def check_room(box: list, canvas: tuple[int, int], fixed: bool) -> list[dict]:
    """Room beside and above the hair for turning and tilting.

    A figure that is too large can be drawn smaller by the converter, unless the canvas cuts its clothes off on
    both sides (fixed). Then the pictures have to be drawn with more room.
    """
    made = []
    for side, share in (("left", box[0] / canvas[0]), ("right", 1 - box[2] / canvas[0]), ("top", box[1] / canvas[1])):
        enough, least = ROOM["top" if side == "top" else "side"]
        made.append({"check": f"room {side}", "value": round(share, 3), "range": [enough, 1],
                     "level": "ok" if share >= enough else "redraw" if fixed and share < least else "look"})
    return made


def check(runtime: Runtime, folder: Path) -> dict[str, list[dict]]:
    """Every check the pictures of a folder allow: concept and body with segb, and the hair pieces."""
    folder = Path(folder)

    def read(name):
        path = folder / f"{name}.png"
        return images.read_png(path.read_bytes(), runtime.unfilter) if path.is_file() else None
    report, colours, fixed = {}, read("segb"), False
    if colours:
        found = read_map(colours)
        fixed = found["fixed"]
        for name in ("concept", "body"):
            picture = read(name)
            if picture and picture[:2] == colours[:2]:
                report[name] = check_picture(picture, found)
                if name == "concept":
                    report[name] += check_room(figure_box(picture, found["shoulders"]), picture[:2], fixed)
    boxes, canvas = {}, None
    for name in HAIR:
        picture = read(name)
        if picture:
            canvas = picture[:2]
            report[name], boxes[name] = check_hair(name, picture)
    if canvas:
        ends = list(zip(*boxes.values()))
        report["figure"] = check_room([min(ends[0]), min(ends[1]), max(ends[2]), max(ends[3])], canvas, fixed)
    if not report:
        raise ValueError(f"{folder} holds neither segb.png with concept.png or body.png nor hair pieces")
    return report


def _place(text: str) -> tuple[str, list[float]]:
    name, _, numbers = text.partition("=")
    values = [float(v) for v in numbers.split(",")]
    if len(values) != {"eyes": 4, "ear": 2, "nose": 2, "mouth": 4}.get(name):
        raise ValueError(f"Expected eyes=x,y,x,y ear=x,y nose=x,y or mouth=left,top,right,bottom, not {text!r}")
    return name, values


def _main() -> None:
    parser = argparse.ArgumentParser(prog="python -m authoring.artcheck", description=__doc__.splitlines()[0])
    parser.add_argument("library", type=Path)
    parser.add_argument("pictures", type=Path, help="folder with the pieces, or one picture together with --map or --at")
    parser.add_argument("--map", type=Path, help="colour map of the picture")
    parser.add_argument("--at", nargs=4, metavar="PLACE", help="places read by eye: eyes=x,y,x,y ear=x,y nose=x,y mouth=x0,y0,x1,y1")
    parser.add_argument("--json", action="store_true", help="print the numbers as JSON")
    args = parser.parse_args()
    try:
        runtime = Runtime(args.library)
        if args.pictures.is_dir():
            report = check(runtime, args.pictures)
        else:
            picture = images.read_png(args.pictures.read_bytes(), runtime.unfilter)
            if args.map:
                found = read_map(images.read_png(args.map.read_bytes(), runtime.unfilter))
            elif args.at:
                at = dict(map(_place, args.at))
                found = {"eyes": sorted([at["eyes"][:2], at["eyes"][2:]]), "ears": [at["ear"]], "nose": at["nose"], "mouth": at["mouth"]}
            else:
                raise ValueError("One picture needs --map or --at")
            report = {args.pictures.stem: check_picture(picture, found)}
    except (ValueError, KeyError, OSError) as error:
        raise SystemExit(str(error)) from None
    if args.json:
        print(json.dumps(report, indent=1))
    else:
        for name, checks in report.items():
            for item in checks:
                print(f"{item['level']:7}{name:9}{item['check']:24}{item['value']}  ({item['range'][0]}..{item['range'][1]})")
    if any(item["level"] == "redraw" for checks in report.values() for item in checks):
        raise SystemExit(1)


if __name__ == "__main__":
    _main()
