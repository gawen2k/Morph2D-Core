"""Make a finished character file out of a folder of drawn pieces, in one go.

build runs every step in order: assemble the pieces, keep the figure inside the canvas, describe and convert the
rig, look for flaws at the end poses, play the standard motions, and pack model, textures, performer setup and
motions into one .m2c file. The folder may also hold the layers and source.json of a figure that is already
assembled. Nothing here needs a language model; a person looks at the contact sheet at the end.

A .m2c file is a zip archive with character.json, rig.m2d, performer.txt, textures/*.png and motions/*.motion.
"""

from __future__ import annotations

import argparse
import json
import math
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import artcheck, assemble, exposure, images, parallax, performer
from .model import ModelError, Runtime

FORMAT, VERSION = "morph2d.character", 1
MAX_BYTES = 256 * 1024 * 1024
FACES = ("calm", "smile", "joy", "sad", "worry", "angry", "surprise", "shy")
# Where the corners of the mouth have to end up, in percent of its width: at least so far up or down.
CORNERS = {"smile": 3, "joy": 3, "sad": -3, "worry": -3, "angry": -3}
CHANGE, APART = 2.5, 2.0  # least share of the face, in percent, an expression changes and two of them differ by
_DATE = (2000, 1, 1, 0, 0, 0)  # the same input gives the same file


@dataclass
class Character:
    """What a .m2c file holds. textures are (slot, width, height, straight RGBA8) in the order of the model."""
    name: str
    model: bytes
    setup: str
    textures: list[tuple[str, int, int, bytes]]
    motions: dict[str, bytes]
    canvas: tuple[int, int]
    face: dict = field(default_factory=dict)

    def write(self, path: Path) -> None:
        slots = []
        manifest = {"format": FORMAT, "version": VERSION, "name": self.name, "canvas": list(self.canvas),
                    "face": self.face, "model": "rig.m2d", "setup": "performer.txt", "textures": slots,
                    "motions": [f"motions/{name}.motion" for name in self.motions]}
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            def put(name, data, packed=False):
                item = zipfile.ZipInfo(name, _DATE)
                item.compress_type = zipfile.ZIP_STORED if packed else zipfile.ZIP_DEFLATED
                archive.writestr(item, data)
            for slot, width, height, rgba in self.textures:
                slots.append({"slot": slot, "size": [width, height], "file": f"textures/{slot}.png"})
                put(slots[-1]["file"], images.png(width, height, rgba), packed=True)
            put("rig.m2d", self.model)
            put("performer.txt", self.setup)
            for name, data in self.motions.items():
                put(f"motions/{name}.motion", data)
            put("character.json", json.dumps(manifest, ensure_ascii=False, indent=1))

    def buffers(self) -> list[tuple[int, int, bytes]]:
        """The textures the way Runtime.preview_layered takes them."""
        return [item[1:] for item in self.textures]


def read(runtime: Runtime, path: Path) -> Character:
    """Read a .m2c file."""
    try:
        with zipfile.ZipFile(path) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_BYTES:
                raise ValueError("The character file is too large")
            manifest = json.loads(archive.read("character.json"))
            if (manifest.get("format"), manifest.get("version")) != (FORMAT, VERSION):
                raise ValueError(f"Expected a {FORMAT} version {VERSION} file")
            textures = []
            for item in manifest["textures"]:
                width, height, rgba = images.read_png(archive.read(item["file"]), runtime.unfilter)
                if [width, height] != item["size"]:
                    raise ValueError(f"Texture {item['slot']} is not the size it says")
                textures.append((item["slot"], width, height, rgba))
            return Character(manifest["name"], archive.read(manifest["model"]), archive.read(manifest["setup"]).decode(),
                             textures, {Path(name).stem: archive.read(name) for name in manifest["motions"]},
                             tuple(manifest["canvas"]), manifest["face"])
    except (zipfile.BadZipFile, KeyError, json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError(f"{path} is not a character file: {error}") from None


def _quiet(actions: dict[str, bytes]) -> dict[str, bytes]:
    """Without what moves by itself, so that a picture shows the one thing asked for."""
    return {name: data for name, data in actions.items() if b"start always" not in data}


def poses(runtime: Runtime, character: Character, limits: dict[str, float]) -> list[tuple[str, dict]]:
    """The poses of the contact sheet: rest, every face, every mouth shape and the corners of the head turn."""
    actions = _quiet(character.motions)
    faces = [name for name in FACES if name in actions]
    faces += [name for name, data in sorted(actions.items()) if name not in faces and b"\ngroup expression\n" in data]
    shapes = [line.split()[1] for line in character.setup.splitlines() if line.startswith("shape ")]
    made = []
    for name in faces:
        made.append((name, [f"play {name}", "settle", "advance 0.001"]))
    said = {f"mouth_{shape}": f"morph2d_motion 1\nid mouth_{shape}\nplay hold\nmouth\ncue 0 {shape}\n".encode()
            for shape in shapes if shape != "M"}
    made += [(name, [f"play {name}", "settle", "advance 0.001"]) for name in said]
    for yaw, pitch, tilt in ((-1, 0, 0), (1, 0, 0), (0, -1, 0), (0, 1, 0), (1, 1, -1), (-1, 1, 1), (1, -1, 1), (-1, -1, -1)):
        turn = {"yaw": yaw * limits["yaw"], "pitch": pitch * limits["pitch"], "tilt": tilt * limits["tilt"]}
        made.append(("turn {yaw:g},{pitch:g},{tilt:g}".format(**turn),
                     [*(f"set {axis} {value}" for axis, value in turn.items()), "settle", "advance 0.001"]))
    return [(name, performer.perform(runtime, character.model, script, setup=character.setup,
                                     actions={**actions, **said})["frames"][-1]) for name, script in made]


def sheet(runtime: Runtime, character: Character, frames: list[dict], *, width: int = 240, columns: int = 8,
          look=lambda index, info: None) -> bytes:
    """Small pictures of the given axis values side by side, as a PNG. look is given what each preview measured."""
    wide, high = character.canvas
    scale = width / wide
    height, buffers = max(1, round(high * scale)), character.buffers()

    def draw(index, frame):
        info, pixels = runtime.preview_layered(character.model, frame, buffers)
        look(index, info)
        return runtime.resample(wide, high, pixels, scale, 0, 0, width, height)
    with ThreadPoolExecutor(2) as pool:
        tiles = list(pool.map(draw, range(len(frames)), frames))
    tiles += [bytes(4 * width * height)] * (-len(tiles) % columns)
    rows = (b"".join(tile[4 * y * width:4 * (y + 1) * width] for tile in tiles[i:i + columns])
            for i in range(0, len(tiles), columns) for y in range(height))
    return images.png(width * columns, height * len(tiles) // columns, b"".join(rows))


def expressions(runtime: Runtime, character: Character, shown: list[tuple[str, dict]], mouth: list) -> dict:
    """How much every expression changes the face and where it takes the corners of the mouth.

    The head is held still for this. shown is what poses gives and mouth the box of the closed mouth. A face that
    smiles in the artwork stays friendly when it should look angry; here that shows as corners that stay up.
    """
    known = [name for name, data in character.motions.items() if name in FACES or b"\ngroup expression\n" in data]
    frames = {name: {k: v for k, v in frame.items() if k not in ("yaw", "pitch", "tilt")} for name, frame in shown if name in known}
    if "calm" not in frames:
        return {}
    (left, top, right, bottom), eyes = character.face["head"], character.face["eyes"][1]
    scale, top = 120 / (right - left), max(top, eyes - .3 * (right - left))
    size, buffers, rest = (120, round((bottom - top) * scale)), character.buffers(), {}

    def draw(name):
        _, pixels = runtime.preview_layered(character.model, frames[name], buffers)
        if name == "calm":
            rest["corners"] = artcheck.corners((*character.canvas, pixels), mouth)
        small = runtime.resample(*character.canvas, pixels, scale, -left * scale, -top * scale, *size)
        return [.3 * r + .59 * g + .11 * b for r, g, b in zip(small[::4], small[1::4], small[2::4])]
    with ThreadPoolExecutor(2) as pool:
        pictures = dict(zip(frames, pool.map(draw, frames)))

    def apart(a, b):
        return 100 * sum(min(1, abs(u - v) / 48) for u, v in zip(pictures[a], pictures[b])) / len(pictures[a])
    made = {}
    for name in frames:
        if name == "calm":
            continue
        other = min((n for n in frames if n not in (name, "calm")), key=lambda n: apart(name, n), default=None)
        item = made[name] = {"change": round(apart(name, "calm"), 1), "weak": []}
        if item["change"] < CHANGE:
            item["weak"].append("it hardly differs from the resting face")
        if other and apart(name, other) < APART:
            item["weak"].append(f"it looks like {other}")
        if rest["corners"] is not None:
            # 1 on the smile axis is a tenth of the mouth's width.
            item["corners"] = round(rest["corners"] + 10 * frames[name].get("smile", 0), 1)
            goal = CORNERS.get(name, 0)
            if goal and item["corners"] / goal < 1:
                item["weak"].append(f"the mouth's corners end up at {item['corners']:+g} % of its width, "
                                    f"{'at least' if goal > 0 else 'at most'} {goal:+g} % is wanted")
    return {"rest_corners": None if rest["corners"] is None else round(rest["corners"], 1), "faces": made}


def pack(converted: parallax.Converted, folder: Path, stats: dict, name: str, motions: dict[str, bytes]) -> Character:
    """Put a converted portrait together with its motions. folder holds the layers of the rig."""
    textures = []
    for (slot, _, cut), (width, height, rgba) in zip(converted.textures, converted.load(folder)):
        if cut is not None:  # only clips, so its colours need no room
            rgba = b"".join(b"\0\0\0\xff" if a else b"\0\0\0\0" for a in rgba[3::4])
        textures.append((slot, width, height, rgba))
    head, eyes = stats["head"], stats["eyes"]
    face = {"eyes": [round(sum(eye[key] for eye in eyes) / 2, 2) for key in ("cx", "cy")],
            "head": [round(v, 2) for v in head]}
    return Character(name, converted.model.encode(), performer.setup(converted), textures, motions,
                     converted.rig.canvas, face)


def build(runtime: Runtime, folder: Path, output: Path, *, name: str | None = None, hand: Path | None = None,
          motions=(), margin: float | None = None, limits=(15.0, 10.0, 16.0), say=lambda text: None) -> dict:
    """Make output/<name>.m2c, sheet.png, report.json and work/ from a folder. Returns the report.

    folder holds the pieces authoring.assemble takes, or source.json with its layers. hand.json and a folder
    motions in it are taken along. motions are more folders of motion files. say is told about every step.
    """
    folder, output = Path(folder), Path(output)
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError(f"{output} is not an empty folder")
    own = folder / "motions"
    actions = performer.motions(performer.STANDARD, *([own] if own.is_dir() else []), *motions)
    name = name or folder.resolve().name
    if not name.isprintable() or not 1 <= len(name) <= 64 or set(name) & set('/\\:*?"<>|') or name.startswith("."):
        raise ValueError("The name has to be a file name of at most 64 characters")
    work, report, seconds = output / "work", {"name": name, "notes": []}, {}
    notes, started = report["notes"], time.perf_counter()

    def step(title):
        nonlocal started
        now = time.perf_counter()
        if report.get("step"):
            seconds[report["step"]] = round(now - started, 1)
        report["step"], started = title, now
        if title:
            say(title)

    if (folder / "source.json").is_file():
        step("read")
        source, layers = json.loads((folder / "source.json").read_text()), folder
    else:
        step("assemble")
        pieces = assemble.load(runtime, folder)
        hand = hand or (folder / "hand.json" if (folder / "hand.json").is_file() else None)
        made = assemble.assemble(runtime, pieces, json.loads(Path(hand).read_text()) if hand else None)
        layers = work / "assembled"
        made.write(layers)
        source = made.source()
        report["assembled"] = {key: made.report[key] for key in ("ear", "eye_gap", "fit", "pieces")}
        notes += [f"assemble: {note}" for note in made.report["notes"]]
        for piece, effect in (("joy", "no laughing eyes"), ("m_e", "a wider A for E"), ("m_i", "E or A for I and S"),
                              ("m_o", "a narrow A for O and U")):
            if piece not in pieces:
                notes.append(f"assemble: {piece}.png is missing, so there is {effect}")

    step("fit")
    try:
        fitted = parallax.fit(source, layers, margin=margin, limits=limits)
    except ValueError as error:
        notes.append(f"fit: left as drawn. {error}")
    else:
        report["fit"] = {key: fitted[key] for key in ("scale", "shift", "cut", "after")}
        if fitted["scale"] != 1 or any(fitted["shift"]):
            target = work / "fitted"
            source = parallax.refit(runtime, source, layers, target, fitted["scale"], fitted["shift"])
            layers = target

    step("convert")
    description = parallax.describe(source, layers, limits=limits)
    work.mkdir(parents=True, exist_ok=True)
    (work / "rig.json").write_text(json.dumps(description, indent=1))
    converted = parallax.convert(parallax.Rig(description))
    report["model"] = {key: converted.summary[key] for key in ("deformers", "parts", "vertices", "triangles")}
    character = pack(converted, layers, source["stats"], name, actions)
    report["model"]["bytes"] = len(character.model)

    step("check")
    found = parallax.check(runtime, converted, character.buffers())
    for index in found.worst():
        _, pixels = runtime.preview_layered(character.model, found.poses[index], character.buffers())
        file = "exposure_{yaw:g}_{pitch:g}_{tilt:g}.png".format(**found.poses[index])
        (output / file).write_bytes(images.png(*character.canvas, found.overlay(index, pixels)))
    levels = [issue["level"] for issue in found.issues]
    report["check"] = {"defects": levels.count("defect"), "notices": levels.count("notice"), "issues": found.issues}

    step("perform")
    played = performer.perform(runtime, character.model, "advance 0.01", setup=character.setup, actions=actions)
    report["motions"] = {"names": sorted(actions), "missing_axes": played["missing"]}
    shown = poses(runtime, character, converted.rig.limits)
    errors = {}

    def measure(index, info):
        errors[shown[index][0]] = parallax.geometry_error(converted, info, shown[index][1], every=7)["max"]
    (output / "sheet.png").write_bytes(sheet(runtime, character, [frame for _, frame in shown], look=measure))
    by = max(errors, key=errors.get)
    worst = errors[by]
    report["model"]["worst_vertex"] = {"px": worst, "pose": by}
    if not worst < 5 or not math.isfinite(worst):
        notes.append(f"convert: vertices are up to {worst} px off the rig in {by}")
    report["sheet"] = [pose for pose, _ in shown]

    step("expressions")
    report["expressions"] = expressions(runtime, character, shown, source["stats"]["mouths"]["M"])
    for face, item in report["expressions"].get("faces", {}).items():
        notes += [f"expression {face} is weak: {why}" for why in item["weak"]]

    step("pack")
    file = output / f"{name}.m2c"
    character.write(file)
    report["file"] = {"name": file.name, "bytes": file.stat().st_size}
    step(None)
    del report["step"]
    report["seconds"] = dict(seconds, total=round(sum(seconds.values()), 1))
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    return report


def _main() -> None:
    parser = argparse.ArgumentParser(prog="python -m authoring.character", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    sub = commands.add_parser("build", help="pieces or assembled layers to a finished .m2c file")
    sub.add_argument("library", type=Path)
    sub.add_argument("folder", type=Path, help="body.png, segb.png and the other pieces, or source.json and layers/")
    sub.add_argument("output", type=Path, help="new or empty folder for the .m2c file, sheet.png, report.json and work/")
    sub.add_argument("--name", help="what the character is called, the name of the folder unless given")
    sub.add_argument("--hand", type=Path, metavar="JSON", help="settings for authoring.assemble, hand.json of the folder unless given")
    sub.add_argument("--motions", type=Path, action="append", default=[], metavar="FOLDER",
                     help="more .motion files; may be given again, later files replace earlier ones of the same name")
    sub.add_argument("--margin", type=float, help="px to keep free on each side, 2 %% of the width by default")
    sub.add_argument("--limits", type=float, nargs=3, default=(15.0, 10.0, 16.0), metavar=("YAW", "PITCH", "TILT"))
    sub = commands.add_parser("add", help="put motion files into a .m2c file, or replace those of the same name")
    sub.add_argument("library", type=Path)
    sub.add_argument("file", type=Path)
    sub.add_argument("output", type=Path, help="the new .m2c file")
    sub.add_argument("motions", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        runtime = Runtime(args.library)
        if args.command == "add":
            if args.output.exists():
                raise ValueError(f"{args.output} exists")
            character = read(runtime, args.file)
            character.motions.update((path.stem, path.read_bytes()) for path in args.motions)
            played = performer.perform(runtime, character.model, "advance 0.01", setup=character.setup,
                                       actions=character.motions)
            character.write(args.output)
            print(json.dumps({"motions": sorted(character.motions), "missing_axes": played["missing"]}))
            return
        report = build(runtime, args.folder, args.output, name=args.name, hand=args.hand, motions=args.motions,
                       margin=args.margin, limits=tuple(args.limits), say=lambda text: print(text, flush=True))
    except ModelError as error:
        raise SystemExit("{target}: {code} at {path}, expected {expected}".format(**{
            "path": "?", "expected": "a valid file", **error.diagnostic})) from None
    except (ValueError, OSError) as error:
        raise SystemExit(str(error)) from None
    print(json.dumps({key: report[key] for key in ("file", "model", "seconds")}))
    print(f"check: {report['check']['defects']} defects, {report['check']['notices']} notices")
    for note in report["notes"]:
        print("note:", note)
    if report["check"]["defects"]:
        raise SystemExit(1)


if __name__ == "__main__":
    _main()
