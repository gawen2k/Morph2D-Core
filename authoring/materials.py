"""Physics presets for hair, cloth and accessories in normalized art units. Any profile can be replaced per asset."""

import ctypes as ct
from dataclasses import dataclass, replace
from math import isfinite


@dataclass(frozen=True)
class Material:
    mass: float
    stiffness: float
    damping: float
    drag: float
    gravity: float
    bend: float
    friction: float


MATERIALS = {
    "skin": Material(1, 340, .90, .02, 12, .18, .7),
    "muscle": Material(1.3, 580, .96, 0, 16, .08, .8),
    "tissue": Material(1.2, 225, .72, 0, 21, .45, .6),
    "hair": Material(.8, 112, .46, 1.1, 12, .65, .4),
    "silk": Material(.55, 84, .52, 1.25, 10, .78, .18),
    "cotton": Material(1, 146, .70, .9, 18, .42, .64),
    "velvet": Material(1.9, 169, .84, .65, 27, .5, .8),
    "leather": Material(1.6, 330, .78, .34, 32, .12, .64),
    "armor": Material(3, 820, 1, .01, 60, 0, .7),
    "metal": Material(1.8, 64, .24, .17, 45, 0, .22),
    "gem": Material(1.55, 80, .27, .12, 36, 0, .18),
    "feather": Material(.25, 62, .39, 1.45, 6, .84, .35),
    "veil": Material(.28, 71, .58, 1.32, 8, .91, .24),
    "fur": Material(.44, 155, .71, 1.08, 9, .56, .65),
}
# Inherit hair gravity and friction while varying swing, drag and the second joint.
HAIR = {
    "bob": (1, 210, .67, .72, .36), "long": (1.1, 92, .52, .98, .72),
    "wave": (.94, 126, .43, 1, .57), "curl": (.85, 192, .36, .76, .41),
    "ponytail": (1.45, 115, .32, .8, .65), "twin": (.9, 109, .38, .98, .55),
    "braid": (1.75, 184, .58, .56, .24), "bang": (.43, 225, .71, .66, .3),
    "wisp": (.2, 90, .44, 1.28, .85),
}


def material(name):
    if isinstance(name, Material):
        return name
    if name in HAIR:
        mass, k, damping, drag, bend = HAIR[name]
        return replace(MATERIALS["hair"], mass=mass, stiffness=k, damping=damping, drag=drag, bend=bend)
    return MATERIALS[name]


def simulate(runtime, profile, ticks):
    """Each 120 Hz input is (wind, anchor acceleration, min/max middle, min/max tip)."""
    m = material(profile)
    if not 0 < len(ticks) <= 28801 or any(len(t) != 6 for t in ticks):
        raise ValueError("Invalid simulation ticks")
    run = runtime._lib.morph2d_chain
    ptr = ct.POINTER(ct.c_double)
    run.argtypes = [ptr, ptr, ct.c_size_t, ptr]
    run.restype = ct.c_int
    coeff = (ct.c_double*7)(m.mass, m.stiffness, m.damping, m.drag, m.gravity, m.bend, m.friction)
    data = (ct.c_double*(6*len(ticks)))(*(x for row in ticks for x in row))
    out = (ct.c_double*(2*len(ticks)))()
    if run(coeff, data, len(ticks), out) or not all(map(isfinite, out)):
        raise ValueError("Invalid material, input or contact limits")
    return list(zip(out[::2], out[1::2]))
