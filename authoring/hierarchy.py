"""A rigid pivot and a five-column cloth grid sharing the same rest canvas."""

import argparse
from pathlib import Path

from .flag import flag
from .model import Binding, Deformer, Model, Part, Runtime, Sample


def mesh(name, texture, xs, ys):
    vertices, triangles = [], []
    for y in ys:
        for x in xs:
            vertices.append((x, y, (x-xs[0])/(xs[-1]-xs[0]), (y-ys[0])/(ys[-1]-ys[0])))
            if x != xs[-1] and y != ys[-1]:
                i = len(vertices) - 1
                j = i + len(xs)
                triangles.extend([(i, i+1, j+1), (i, j+1, j)])
    return Part(name, texture, vertices, triangles, [])


def hierarchy():
    pole = mesh("pole", "metal", [52, 56, 58], [36, 44, 76, 132])
    cloth = mesh("cloth", "banner", [56, 72, 88, 104, 120], [44, 76])
    turn = Deformer("turn", None, "tilt", [Sample(t, t, (56, 100)) for t in (-30, 0, 30)])
    wave = Deformer("wave", "turn", "bend", [
        Sample(k, 0, (56, 44), [(0, k*y) for y in [0, -5, 3, 10, 14]] * 2)
        for k in (-1, 0, 1)
    ], grid=(5, 2, 56, 44, 64, 32))
    return Model((160, 144), ("bend", -1, 0, 1), flag().textures, [pole, cloth],
                 axes=[("tilt", -30, 0, 30, "clamp")], deformers=[wave, turn],
                 bindings=[Binding("pole", "turn"), Binding("cloth", "wave")])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("library", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    Runtime(args.library).export(hierarchy(), args.output)
