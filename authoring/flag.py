"""Build the flag from two independent texture layers and a corner displacement rig."""

import argparse
from pathlib import Path

from .model import Model, Part, Runtime


def flag(displacement=8) -> Model:
    red, ivory, teal = "ed624dff", "fff3caff", "167e88ff"
    textures = {
        "metal": [["52617aff", "283247ff"]],
        "banner": [[red] * 8, [red, ivory, ivory, red] * 2, [ivory] * 8, [teal] * 8],
    }
    pole = Part("pole", "metal", [(12, 8, 0, 0), (18, 8, 1, 0), (18, 88, 1, 1), (12, 88, 0, 1)],
                [(0, 1, 2), (0, 2, 3)], [])
    keys = []
    for value in (-1, 0, 1):
        offset = (0, displacement * value)
        keys.append((value, [(0, 0), offset, offset, (0, 0)]))
    cloth = Part("cloth", "banner", [(16, 16, 0, 0), (80, 16, 1, 0), (80, 48, 1, 1), (16, 48, 0, 1)],
                 [(0, 1, 2), (0, 2, 3)], keys)
    return Model((96, 96), ("bend", -1, 0, 1), textures, [pole, cloth])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("library", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--displacement", type=int, default=8)
    args = parser.parse_args()
    Runtime(args.library).export(flag(args.displacement), args.output)
