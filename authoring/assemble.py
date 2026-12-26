"""Assemble a portrait drawn in pieces into rig layers.

The pieces are whole drawings on one canvas: the bald body, a colour map of it, the concept picture, the body
with other eyes and mouths, and back hair, crown and two front strands on a green background. The native part
cuts the body into face, ear, neck and dress, takes eyes, brows and lips off the skin and closes it below them,
frees the hair from the green, gives it the colours of the concept and paints the shadows. The result is what
authoring.parallax describe and fit read: layers/*.png and source.json.

Every length and colour is worked out from the pictures. A settings file names the few places that have to be
found by looking.
"""

from __future__ import annotations

import argparse
import ctypes as ct
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import images
from .model import Runtime, _LayeredBuffer

PIECES = ("body", "segb", "concept", "alt", "joy", "m_e", "m_i", "m_o", "back", "crown", "lockL", "lockR", "neck")
OPTIONAL = {"joy", "m_e", "m_i", "m_o", "neck"}
HAIR = ("back", "crown", "lockL", "lockR")
CUT = ("face", "ear")
LAYERS = ("paper", "neck", "chin", "dress", "ear", "face", "nose", "mA", "tA", "mE", "tE", "mI", "mO", "lipLower", "lipUpper", "fly",
          *HAIR, *(part + side for part in ("sock", "white", "iris", "lash", "closed", "joy", "brow") for side in "LR"))
Picture = tuple[int, int, bytes]

# What the numbers of a value are. x mirrors with the picture, near and far count from the side of the ear.
VALUES = {
    "paper": "colour", "skin": "colour", "brow_ink": "colour",
    "paper_patch": "patch", "skin_patch": "patch",
    "match": "box", "mouth_zone": "box", "mouth_box": "box", "lobe": "box",
    "split": "x", "jaw": "jaw", "iris_ink_left": "inks", "iris_ink_right": "inks", "neck_from": "pair",
    "paper_blue": "number", "warm": "number", "tips_below": "number", "hair_green": "number", "hair_blue": "number",
    "root_line": "number", "jaw_shade": "shares", "forehead_shade": "shares", "dress_top": "number",
}
SIZES = {"colour": 3, "patch": 3, "box": 4, "x": 1, "jaw": 3, "inks": 6, "shares": 3, "pair": 2, "number": 1}


@dataclass
class Assembled:
    """Layers back to front as (id, box, RGBA), the measured face, two composites and what was worked out."""
    canvas: tuple[int, int]
    layers: list[tuple[str, list[int], bytes]]
    stats: dict
    rest: bytes
    bald: bytes
    report: dict = field(default_factory=dict)

    def source(self) -> dict:
        return {"canvas": list(self.canvas),
                "layers": [{"id": name, "box": box, "file": f"layers/{name}.png"} for name, box, _ in self.layers],
                "stats": self.stats}

    def write(self, folder: Path) -> None:
        folder = Path(folder)
        (folder / "layers").mkdir(parents=True)
        for name, (_, _, width, height), rgba in self.layers:
            (folder / "layers" / f"{name}.png").write_bytes(images.png(width, height, rgba))
        for name in ("rest", "bald"):
            (folder / f"{name}.png").write_bytes(images.png(*self.canvas, getattr(self, name)))
        (folder / "source.json").write_text(json.dumps(self.source(), indent=1))
        (folder / "assembly.json").write_text(json.dumps(self.report, indent=1))


def mirrored(width: int, rgba: bytes) -> bytes:
    """The picture seen in a mirror."""
    pixels, stride = memoryview(rgba).cast("I"), width
    return b"".join(pixels[i:i + stride][::-1].tobytes() for i in range(0, len(pixels), stride))


def twin(name: str) -> str:
    """The id on the other side of the picture."""
    return name[:-1] + {"L": "R", "R": "L"}[name[-1]] if name[-1] in "LR" else name


def ear_on_the_right(colour_map: Picture) -> bool:
    """Whether the colour map shows the ear (magenta) to the right of the face (yellow)."""
    width, height, rgba = colour_map
    ear = face = ears = faces = 0
    for y in range(0, height, 3):
        row = rgba[4 * y * width:4 * (y + 1) * width]
        for x, (r, g, b) in enumerate(zip(row[::12], row[1::12], row[2::12])):
            if r > 200 and g < 80 and b > 200:
                ear, ears = ear + x, ears + 1
            elif r > 200 and g > 200 and b < 80:
                face, faces = face + x, faces + 1
    if ears < 25 or not faces:
        raise ValueError("The colour map does not show " + ("the ear" if faces else "the face"))
    return ear / ears > face / faces


def _numbers(what, values, count: int) -> list[float]:
    values = [values] if isinstance(values, (int, float)) and not isinstance(values, bool) else values
    if (not isinstance(values, (list, tuple)) or len(values) != count
            or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not abs(v) < 1e6 for v in values)):
        raise ValueError(f"{what} needs {count} number{'s' * (count > 1)}")
    return [float(v) for v in values]


def _flip(kind: str, v: list[float], width: int) -> list[float]:
    if kind == "box":
        return [width - v[2], v[1], width - v[0], v[3]]
    if kind == "patch":
        return [width - v[0] - v[2], v[1], v[2]]
    if kind == "x":
        return [width - v[0]]
    if kind == "jaw":
        return [width - v[0], width - v[1], v[2]]
    return v


def _settings(hand: dict, width: int, flip: bool) -> str:
    """The settings as the lines the native part reads, turned round with the pictures."""
    unknown = set(hand) - {"values", "cut", "solid", "strands", "erase"}
    if unknown:
        raise ValueError(f"Unknown settings {sorted(unknown)}")
    lines = []

    def add(name, numbers):
        lines.append(" ".join([name, *(f"{v:.10g}" for v in numbers)]))

    def side(name):
        return twin(name) if flip else name
    for name, values in hand.get("values", {}).items():
        if name not in VALUES:
            raise ValueError(f"Unknown value {name!r}; known are {', '.join(sorted(VALUES))}")
        kind = VALUES[name]
        values = _numbers(name, values, SIZES[kind])
        if flip and kind == "inks":
            name = {"iris_ink_left": "iris_ink_right", "iris_ink_right": "iris_ink_left"}[name]
        add(f"value.{name}", _flip(kind, values, width) if flip else values)
    for group, names in (("cut", CUT), ("solid", HAIR)):
        for name, boxes in hand.get(group, {}).items():
            if name not in names:
                raise ValueError(f"{group} knows {', '.join(names)}, not {name!r}")
            for box in boxes:
                box = _numbers(f"{group} {name}", box, 4)
                add(f"{group}.{side(name)}", _flip("box", box, width) if flip else box)
    for strand in hand.get("strands", ()):
        if len(strand) != 2 or len(strand[0]) != len(strand[1]) or len(strand[0]) < 2:
            raise ValueError("A strand needs two outlines with the same number of points, at least two")
        points = [_numbers("A strand point", p, 2) for line in strand for p in line]
        add("strand", [v for x, y in points for v in (width - 1 - x if flip else x, y)])
    for item in hand.get("erase", ()):
        if not isinstance(item, dict) or set(item) - {"layer", "box", "fade"} or not {"layer", "box"} <= set(item):
            raise ValueError("An erased place needs layer and box, and may have fade")
        if item["layer"] not in LAYERS:
            raise ValueError(f"Unknown layer {item['layer']!r}; known are {', '.join(LAYERS)}")
        box = _numbers("erase", item["box"], 4)
        add(f"erase.{side(item['layer'])}",
            [*(_flip("box", box, width) if flip else box), *(-v if flip else v for v in _numbers("fade", item.get("fade", 0), 1))])
    return "\n".join(lines)


def assemble(runtime: Runtime, pieces: dict[str, Picture], hand: dict | None = None) -> Assembled:
    """Cut the pieces into layers.

    pieces maps the names in PIECES to (width, height, straight RGBA8); those in OPTIONAL may be missing. hand
    holds what was found by looking, in the pixels of the given pictures:

    values   {name: numbers} instead of the ones worked out, by the names in the report
    cut      {"face" | "ear": [box, ...]} places to clear, boxes as [left, top, right, bottom]
    solid    {hair piece: [box, ...]} where the green was painted into a strand
    strands  [[outline, outline], ...] thin single strands on the forehead, points from root to tip
    erase    [{"layer": id, "box": box, "fade": px}, ...] places to clear in a finished layer. With fade the
             picture runs out over that many px from the left side of the box, below 0 from the right side
    """
    unknown, missing = set(pieces) - set(PIECES), set(PIECES) - OPTIONAL - set(pieces)
    if unknown or missing:
        raise ValueError(f"Missing pieces {sorted(missing)}" if missing else f"Unknown pieces {sorted(unknown)}")
    width, height, _ = pieces["body"]
    if min(width, height) < 256 or max(width, height) > 4096:
        raise ValueError("The pictures must be 256 to 4096 px wide and high")
    for name, (w, h, rgba) in pieces.items():
        if (w, h) != (width, height):
            raise ValueError(f"{name} is {w}x{h}, the body is {width}x{height}")
        if not isinstance(rgba, bytes) or len(rgba) != 4 * w * h:
            raise ValueError(f"{name} is not tightly packed RGBA8")
    flip = ear_on_the_right(pieces["segb"])
    settings = _settings(hand or {}, width, flip)
    buffers = (_LayeredBuffer * len(PIECES))()
    for k, name in enumerate(PIECES):
        piece = pieces.get(twin(name) if flip else name)
        if piece:
            rgba = mirrored(width, piece[2]) if flip else piece[2]
            buffers[k] = _LayeredBuffer(rgba, len(rgba), width, height)
    layers, composites, result = [], {}, {}

    @runtime._receive
    def receive(header, pixels, size):
        head = json.loads(header)
        if "box" not in head:
            result.update(head)
            return
        x, y, w, h = head["box"]
        data = ct.string_at(pixels, size)
        data = mirrored(w, data) if flip else data
        if "picture" in head:
            composites[head["picture"]] = data
        else:
            layers.append((twin(head["layer"]) if flip else head["layer"], [width - x - w if flip else x, y, w, h], data))

    run = runtime._lib.morph2d_assemble
    run.argtypes = [ct.POINTER(_LayeredBuffer), ct.c_size_t, ct.c_char_p, runtime._receive]
    run.restype = ct.c_int
    if run(buffers, len(PIECES), settings.encode("ascii"), receive) or not result:
        raise RuntimeError("Native assembly failed")
    if "error" in result:
        raise ValueError(result["error"])
    report = result["report"]
    stats = report.pop("stats")
    if flip:
        def box(b):
            return [width - b[2], b[1], width - b[0], b[3]]
        stats.update(head=box(stats["head"]), ear=box(stats["ear"]), mouth=box(stats["mouth"]),
                     nose=[width - stats["nose"][0], stats["nose"][1]],
                     eyes=[dict(eye, cx=width - eye["cx"]) for eye in reversed(stats["eyes"])],
                     mouths={key: box(b) for key, b in stats["mouths"].items()})
        values = {name: _flip(VALUES[name], v, width) for name, v in report["values"].items()}
        left, right = values["iris_ink_left"], values["iris_ink_right"]
        report["values"] = dict(values, iris_ink_left=right, iris_ink_right=left)
        report["pieces"] = {twin(name): count for name, count in report["pieces"].items()}
    return Assembled((width, height), layers, stats, composites["rest"], composites["bald"],
                     dict(report, ear="right" if flip else "left"))


def load(runtime: Runtime, folder: Path) -> dict[str, Picture]:
    """Read the pieces of a folder, body.png and so on. Other files are left alone."""
    folder = Path(folder)
    missing = [name for name in PIECES if name not in OPTIONAL and not (folder / f"{name}.png").is_file()]
    if missing:
        raise ValueError(f"Missing pieces in {folder}: {', '.join(name + '.png' for name in missing)}")
    return {name: images.read_png((folder / f"{name}.png").read_bytes(), runtime.unfilter)
            for name in PIECES if (folder / f"{name}.png").is_file()}


def _main() -> None:
    parser = argparse.ArgumentParser(prog="python -m authoring.assemble", description=__doc__.splitlines()[0])
    parser.add_argument("library", type=Path)
    parser.add_argument("pieces", type=Path, help="folder with body.png, segb.png, concept.png, alt.png and the hair")
    parser.add_argument("output", type=Path, help="new or empty folder for layers/, source.json and assembly.json")
    parser.add_argument("--hand", type=Path, metavar="JSON", help="places found by looking and values to replace")
    args = parser.parse_args()
    if args.output.exists() and (not args.output.is_dir() or any(args.output.iterdir())):
        raise SystemExit(f"{args.output} is not an empty folder")
    started = time.perf_counter()
    try:
        hand = json.loads(args.hand.read_text()) if args.hand else None
        runtime = Runtime(args.library)
        made = assemble(runtime, load(runtime, args.pieces), hand)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    made.write(args.output)
    print(json.dumps({"layers": len(made.layers), "ear": made.report["ear"], "eye_gap": made.report["eye_gap"],
                      "fit": made.report["fit"], "pieces": made.report["pieces"],
                      "seconds": round(time.perf_counter() - started, 1)}))
    for note in made.report["notes"]:
        print("note:", note)


if __name__ == "__main__":
    _main()
