"""Build the player page: one HTML file with the engine inside that opens character files.

It needs no server and no network. Characters given here are inside the page from the start.
"""
from __future__ import annotations

import argparse
from base64 import b64encode
import html
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [*(f"src/{n}.cpp" for n in ("model", "evaluate", "render", "motion", "performer", "speech")), "web/engine.cpp"]
FLAGS = ["-O3", "-std=c++20", "-fwasm-exceptions", "-Iinclude", "-sSINGLE_FILE=1", "-sSINGLE_FILE_BINARY_ENCODE=0",
         "-sENVIRONMENT=web,node", "-sMODULARIZE=1", "-sEXPORT_NAME=createEngine", "-sEXPORTED_FUNCTIONS=_malloc,_free",
         "-sEXPORTED_RUNTIME_METHODS=HEAPU8", "-sALLOW_MEMORY_GROWTH=1"]


def compile_engine(target: Path) -> None:
    """Compile the SDK and web/engine.cpp for browsers. Takes em++ from PATH."""
    if not (ROOT / SOURCES[-1]).exists():
        raise ValueError("the engine is compiled in the source tree: pass --engine")
    if not shutil.which("em++"):
        raise ValueError("em++ is not on PATH: activate Emscripten or pass --engine")
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["em++", *FLAGS, *SOURCES, "-o", str(target.resolve())], cwd=ROOT, check=True)


def _script(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if "\0" in text or "</script" in text.lower() or "<!--" in text:
        raise ValueError(f"{path.name} cannot stand inside a page")
    return text


def _character(path: Path) -> dict:
    with zipfile.ZipFile(path) as package:
        info = json.loads(package.read("character.json"))
    if info.get("format") != "morph2d.character" or info.get("version") != 1:
        raise ValueError(f"{path.name} is not a character file")
    return {"name": info.get("name") or path.stem, "data": b64encode(path.read_bytes()).decode()}


def write(target: Path, engine: Path, characters=(), scripts=(), title: str = "Morph2D") -> Path:
    """Put the page together from a compiled engine, character files and scripts that drive `window.morph2d`."""
    bundle = json.dumps([_character(Path(c)) for c in characters], ensure_ascii=False).replace("<", "\\u003c")
    slots = {
        "__TITLE__": html.escape(title),
        "__ENGINE__": _script(Path(engine)),
        "__BUNDLE__": bundle,
        "__PAGE__": _script(ROOT / "web/page.js"),
        "__SCRIPTS__": "".join(f"<script>\n{_script(Path(s))}</script>\n" for s in scripts),
    }
    page = (ROOT / "web/page.html").read_text(encoding="utf-8")
    # Each slot is filled once, so a name inside the engine or a character is left alone.
    out, rest = [], page
    for slot, value in slots.items():
        before, found, rest = rest.partition(slot)
        if not found:
            raise ValueError(f"web/page.html lacks {slot}")
        out += [before, value]
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("".join([*out, rest]), encoding="utf-8")
    return target


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, help="HTML file to write")
    parser.add_argument("characters", type=Path, nargs="*", help=".m2c files inside the page")
    parser.add_argument("--engine", type=Path, help="compiled engine; compiled there first when the file does not exist")
    parser.add_argument("--script", type=Path, action="append", default=[], help="script that drives window.morph2d")
    parser.add_argument("--title", default="Morph2D")
    args = parser.parse_args(argv)
    try:
        with tempfile.TemporaryDirectory() as scratch:
            engine = args.engine or Path(scratch) / "engine.js"
            if not engine.exists():
                compile_engine(engine)
            write(args.target, engine, args.characters, args.script, args.title)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        print(f"error: {error}")
        return 1
    print(f"{args.target.name} {args.target.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
