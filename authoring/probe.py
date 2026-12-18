"""Assemble a standalone Godot probe from the current build's platform libraries."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil

from .model import Runtime
from .flag import flag
from .actors import knight, portrait
from .rigs import inputs


def prepare(rt, out, libraries):
    out.mkdir(parents=True, exist_ok=True)
    (out/"bin").mkdir(exist_ok=True)
    (out/".godot").mkdir(exist_ok=True)
    (out/".godot/extension_list.cfg").write_text("res://morph2d.gdextension\n")
    for lib in libraries:
        shutil.copyfile(lib, out/"bin"/lib.name)
    source = Path(__file__).resolve().parents[1]/"godot/project"
    for name in ("actors.gd","actors.tscn","morph2d.gdextension","export_presets.cfg"):
        shutil.copyfile(source/name, out/name)
    config = (source/"project.godot").read_text().replace("flag.tscn","actors.tscn")
    (out/"project.godot").write_text(config.replace("Morph2D Flag","Morph2D Actors"))
    rt.export(flag(), out/"flag.m2d")
    frames = []
    for dialogue, name, model in [(False,"knight",knight()),(True,"portrait",portrait())]:
        rt.export(model, out/(name+".m2d"))
        data = model.encode()
        for i in range(16 if dialogue else 256):
            angle = (-(i//8)*11.25)%360
            t = i/8 if dialogue else (i%8)/8
            args = dict(time=t, heading=angle, aim=angle+45, attack=math.sin(math.tau*t))
            info, pixels = rt.preview_many(data, inputs(rt, **args, dialogue=dialogue))
            frames.append(dict(**args, parts=info["parts"],
                               hash=hashlib.sha256(pixels.hex().encode()).hexdigest()))
    (out/"reference.json").write_text(json.dumps(frames))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("library", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("extensions", nargs="+", type=Path)
    args = parser.parse_args()
    prepare(Runtime(args.library), args.directory, args.extensions)
