"""Bundle a trusted Emscripten SINGLE_FILE build and the example rigs for offline playback."""
import argparse
from base64 import b64encode
import json
from pathlib import Path

from .actors import knight, portrait
from .hierarchy import hierarchy
from .rigs import chain, button


def write(engine, target, portrait_png):
    models = [knight(), portrait(), hierarchy(), chain(), button()]
    assets = [b64encode(m.encode()).decode() for m in models]
    script = engine.read_text()
    if "\0" in script or "</script" in script.lower():
        raise ValueError("Build with -sSINGLE_FILE_BINARY_ENCODE=0")
    template = Path(__file__).resolve().parents[1]/"examples/viewer.html"
    fallback = "data:image/png;base64," + b64encode(portrait_png.read_bytes()).decode()
    target.write_text(template.read_text().replace("__ASSETS__", json.dumps(assets))
                      .replace("__PORTRAIT__", fallback).replace("__ENGINE__", script))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("engine", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("portrait_png", type=Path)
    args = parser.parse_args()
    write(args.engine, args.target, args.portrait_png)
