"""Reusable grid and socket controls. Character-specific art lives in actors.py."""

import ctypes as ct
from math import cos, radians, sin

from .hierarchy import mesh
from .model import Binding, Deformer, Model, Sample


def inputs(runtime, time, heading=0, aim=None, attack=0, armor=0, dialogue=False):
    emit = ct.CFUNCTYPE(None, ct.c_char_p, ct.c_double)
    values = {}
    sample = runtime._lib.morph2d_example
    sample.argtypes = [ct.c_bool] + [ct.c_double]*5 + [emit]
    sample.restype = ct.c_int
    if sample(dialogue, time, heading, heading if aim is None else aim, attack, armor,
              emit(lambda k, v: values.update({k.decode(): v}))):
        raise ValueError("Invalid input")
    return values


def requirements(model, mapping, roles):
    ids = {part.id for part in model.parts}
    return {role: mapping.get(role) in ids for role in roles}


def grid(model, name, axis, offsets, parent=None, rect=(0, 0, 96, 96)):
    keys = []
    for k, delta in offsets:
        keys.append(Sample(k, 0, (0, 0), [delta]*4 if isinstance(delta, tuple) else delta))
    model.deformers.append(Deformer(name, parent, axis, keys, (2, 2, *rect)))
    return name


def scale(model, name, axis, rect, factors, parent=None):
    x, y, w, h = rect
    return grid(model, name, axis, [(t, [(u*w*(sx-1), v*h*(sy-1))
                                        for v in (-.5, .5) for u in (-.5, .5)])
                                   for t, sx, sy in factors], parent, rect)


def rotate(model, name, axis, angles, pivot, parent=None):
    model.deformers.append(Deformer(name, parent, axis, [Sample(t, a, pivot) for t, a in angles]))
    return name


def socket(model, name, axis, side, forward, parent=None):
    def xy(a):
        c, s = cos(radians(a)), sin(radians(a))
        return (side*c-forward*s, (side*s+forward*c)*.5)
    return grid(model, name, axis, [(a, xy(a)) for a in range(0, 360, 45)], parent)


def part(model, name, texture, rect, node=None, layer=None, axis=None, switches=(), mask=None):
    x, y, w, h = rect
    model.parts.append(mesh(name, texture, [x, x+w], [y, y+h]))
    model.bindings.append(Binding(name, node, mask, 1, layer, axis, list(switches)))


def button(name="button"):
    model = Model((96, 96), ("press", 0, 0, 1),
                  {"pad": [["193044ff","193044ff","193044ff"],["12726eff","f8cf64ff","12726eff"],
                           ["193044ff","193044ff","193044ff"]]}, [])
    rect = (20, 32, 56, 32)
    node = scale(model, "push", "press", rect, [(0, 1, 1), (1, .85, .7)])
    part(model, name, "pad", rect, node)
    return model


def chain(prefix="tail"):
    model = Model((96, 96), ("root", -1, 0, 1), {}, [], axes=[
        ("mid", -1, 0, 1, "clamp"), ("tip", -1, 0, 1, "clamp")])
    parent = None
    for i, (axis, color) in enumerate(zip(("root", "mid", "tip"), ("16475aff", "1c847fff", "ffa84aff"))):
        name = prefix+str(i)
        model.textures[name] = [[color]]
        parent = rotate(model, name, axis, [(-1, -25), (1, 25)], (16+20*i, 48), parent)
        part(model, name, name, (16+20*i, 42+i, 21, 12-i*2), parent)
    return model
