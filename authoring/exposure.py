"""Find what a pose brings to light in a layered rig: rims, flat fills, leftovers and gaps.

Mesh checks (inspect_pose, quality) see how a part is bent. They do not see that the pose uncovers
artwork nobody has looked at, because the rest pose hides it. Here every pixel of a pose is traced
back to the place its part has it at rest, and four kinds are counted:

rim       the edge of a layer, covered at rest, now shows against the backdrop
flat      an area without texture, covered at rest, now shows in a layer that is textured elsewhere
leftover  an uneven spot of the backdrop shows where the figure stood at rest
gap       parts that touched at rest came apart and the backdrop shows between them

A fifth, outside, says how far a part reaches over the edge of the canvas. Layers are never told
apart by name.
"""

from __future__ import annotations

import ctypes as ct
import itertools
import json
import re
from dataclasses import dataclass, field

from .model import Model, ModelError, Runtime, _LayeredBuffer

KINDS = ("rim", "flat", "leftover", "gap")
MARKS = dict(zip(KINDS, (1, 2, 4, 8)))
COLOURS = {"rim": (255, 40, 40), "flat": (255, 200, 0), "leftover": (40, 120, 255), "gap": (255, 0, 200)}
MAX_POSES = 64
# The portrait size the limits were measured on.
_AREA = 1086 * 1448


class _Settings(ct.Structure):
    _fields_ = [("band", ct.c_int), ("near", ct.c_int), ("grain_radius", ct.c_int), ("grain", ct.c_double),
                ("flat_share", ct.c_double), ("smooth_radius", ct.c_int), ("leftover", ct.c_double),
                ("rough_share", ct.c_double), ("smallest_gap", ct.c_int), ("smallest_piece", ct.c_int),
                ("box", ct.c_int * 4)]


@dataclass(frozen=True)
class Limits:
    """(notice, defect) in px of a 1086x1448 picture. rim grows with the side of the canvas, the rest with its area."""
    rim: tuple[float, float] = (150, 600)
    flat: tuple[float, float] = (3000, 8000)
    leftover: tuple[float, float] = (200, 600)
    gap: tuple[float, float] = (150, 800)
    outside: tuple[float, float] = (0, 8)

    def __post_init__(self):
        if any(not 0 <= low <= high for low, high in (self.rim, self.flat, self.leftover, self.gap, self.outside)):
            raise ValueError("Expected 0 <= notice <= defect")

    def on(self, canvas) -> dict:
        area = canvas[0] * canvas[1] / _AREA
        share = {"rim": area ** .5, "outside": 1}
        return {name: tuple(v * share.get(name, area) for v in getattr(self, name))
                for name in (*KINDS, "outside")}


@dataclass
class Exposure:
    """Measured poses. issues follow the layout of inspect_pose, with level notice or defect added."""
    canvas: tuple[int, int]
    poses: list[dict]
    layers: list[dict]
    found: list[dict]
    issues: list[dict]
    marks: list[bytes] = field(repr=False)

    def report(self) -> dict:
        """Everything but the marks, ready for json. compare() takes two of these."""
        return {"canvas": list(self.canvas), "layers": self.layers, "issues": self.issues,
                "poses": [dict(parameters=pose, **found) for pose, found in zip(self.poses, self.found)]}

    def worst(self) -> list[int]:
        """Poses worth looking at: for every kind with an issue the one with the most of it."""
        return sorted({max(range(len(self.found)), key=lambda i: self.found[i][code]["total"])
                       for code in KINDS if any(issue["code"] == code for issue in self.issues)})

    def overlay(self, pose: int, rgba: bytes) -> bytes:
        """The rendered pose with the marked pixels painted over in the colours of COLOURS."""
        marks = self.marks[pose]
        if len(rgba) != 4 * len(marks):
            raise ValueError("Expected the picture of this pose")
        paint = {}
        for value in range(1, 16):
            name = next(k for k in reversed(KINDS) if value & MARKS[k])
            paint[value] = bytes((*COLOURS[name], 255))
        out = bytearray(rgba)
        for run in re.finditer(rb"[^\0]+", marks):
            out[4 * run.start():4 * run.end()] = b"".join(paint[v] for v in run.group())
        return bytes(out)


def end_poses(model: Model, *names: str) -> list[dict]:
    """Rest, both ends of every named axis, and every corner where all of them are at an end."""
    axes = {axis[0]: axis for axis in [model.parameter, *model.axes]}
    if not names or not set(names) <= axes.keys():
        raise ValueError("Expected axes of the model")
    rest = {name: axes[name][2] for name in names}
    single = [dict(rest, **{name: axes[name][end]}) for name in names for end in (1, 3)]
    corners = [dict(zip(names, ends)) for ends in itertools.product(*((axes[n][1], axes[n][3]) for n in names))]
    result = []
    for pose in [rest] + single + (corners if len(names) > 1 else []):
        if pose not in result:
            result.append(pose)
    return result


def _cropped(reach, canvas):
    """The sides on which a part already ends at the edge of the canvas in the rest pose."""
    x0, y0, x1, y1 = reach
    return x0 <= 0, y0 <= 0, x1 >= canvas[0], y1 >= canvas[1]


def audit(runtime: Runtime, model: Model | bytes, textures, poses, *, backdrop=None, grained=None, box=None,
          limits: Limits = Limits(), band: int = 2, near: int = 3, grain: float = 2.2, leftover: float = 10.0,
          smallest_gap: int = 20, smallest_piece: int = 6) -> Exposure:
    """Measure what every pose shows that the first pose hides.

    textures is what preview_layered takes. poses[0] is the pose the artwork was approved in; axes left
    out of a pose keep their default. backdrop names the parts behind the figure. Without it the lowest
    part is used if it fills nine tenths of the canvas, otherwise the figure stands on nothing. grained
    names the parts that should be textured everywhere, such as hair or cloth. Without it these are the
    parts with less than 15 % flat area among what the rest pose shows of them. A patterned backdrop,
    uneven in more than 5 % of what shows at rest, is not searched for leftovers.

    box (x, y, width, height) adds to every pose who is on top inside it: px, how many of them were
    hidden at rest, how many of those are rim, and their extent.
    """
    poses = [dict(pose) for pose in poses]
    if not 1 <= len(poses) <= MAX_POSES:
        raise ValueError(f"Expected 1 to {MAX_POSES} poses")
    names = sorted({name for pose in poses for name in pose})
    data = model if isinstance(model, bytes) else model.encode()
    if any(not isinstance(rgba, bytes) or min(width, height) < 1 or len(rgba) != 4 * width * height
           for width, height, rgba in textures):
        raise ValueError("Expected tightly packed RGBA8 bytes matching dimensions")
    if any(len(pose) != len(names) for pose in poses):
        default = (runtime.preview_layered(data, {}, textures)[0].get("parameters", {}) if isinstance(model, bytes)
                   else {axis[0]: axis[2] for axis in [model.parameter, *model.axes]})
        if not set(names) <= default.keys():
            raise ValueError("Unknown parameter")
        poses = [{name: pose.get(name, default[name]) for name in names} for pose in poses]
    lists = ["*" if given is None else "\n".join(given) for given in (backdrop, grained)]
    count = len(textures)
    buffers = (_LayeredBuffer * count)(*(_LayeredBuffer(rgba, len(rgba), w, h) for w, h, rgba in textures))
    keys = (ct.c_char_p * len(names))(*(name.encode("ascii") for name in names))
    values = (ct.c_double * (len(names) * len(poses)))(*(pose[name] for pose in poses for name in names))
    settings = _Settings(band, near, 3, grain, .15, 40, leftover, .05, smallest_gap, smallest_piece,
                         (ct.c_int * 4)(*(box or (0, 0, 0, 0))))
    measure = runtime._lib.morph2d_exposure
    measure.argtypes = [ct.c_char_p, ct.c_size_t, ct.POINTER(ct.c_char_p), ct.POINTER(ct.c_double), ct.c_size_t,
                        ct.c_size_t, ct.POINTER(_LayeredBuffer), ct.c_size_t, ct.c_char_p, ct.c_char_p,
                        ct.POINTER(_Settings), runtime._receive]
    measure.restype = ct.c_int
    result = []
    receive = runtime._receive(lambda header, marks, size: result.append(
        (json.loads(header), ct.string_at(marks, size) if size else b"")))
    if measure(data, len(data), keys, values, len(names), len(poses), buffers, count,
               *(text.encode("ascii") for text in lists), ct.byref(settings), receive) or not result:
        raise RuntimeError("Native exposure check failed")
    info, marks = result[0]
    if "error" in info:
        raise ModelError(info["error"])

    canvas = info["width"], info["height"]
    layers = info["layers"]
    known = {layer["id"] for layer in layers}
    for given in (backdrop, grained):
        if given is not None and not set(given) <= known:
            raise ValueError(f"Unknown parts {sorted(set(given) - known)}")
    limit = limits.on(canvas)
    rest = info["poses"][0]["reach"]
    behind = {layer["id"] for layer in layers if layer["backdrop"]}
    issues = []
    for index, (pose, found) in enumerate(zip(poses, info["poses"])):
        def add(code, part, position, actual, **detail):
            notice, defect = limit[code]
            if actual > notice:
                issues.append(dict(code=code, part=part, frame=index, parameters=pose, position=position,
                                   actual=actual, limit=round(notice, 2),
                                   level="defect" if actual > defect else "notice", **detail))
        for code in KINDS:
            item = found[code]
            if item["total"]:
                add(code, max(item["parts"], key=item["parts"].get), item["position"], item["total"],
                    parts=item["parts"])
        for name, reach in found["reach"].items():
            if name in rest and name not in behind:
                over = (-reach[0], -reach[1], reach[2] - canvas[0], reach[3] - canvas[1])
                over = [0 if cut else v for v, cut in zip(over, _cropped(rest[name], canvas))]
                if max(over) > 0:
                    side = over.index(max(over))
                    middle = (reach[0] + reach[2]) // 2, (reach[1] + reach[3]) // 2
                    add("outside", name, [middle[0], reach[side]] if side % 2 else [reach[side], middle[1]],
                        max(over), side=("left", "top", "right", "bottom")[side])
    size = canvas[0] * canvas[1]
    return Exposure(canvas, poses, layers, info["poses"], issues,
                    [marks[i * size:(i + 1) * size] for i in range(len(poses))])


def compare(before: dict, after: dict, *, least: float = 100, share: float = .25) -> list[dict]:
    """What got worse between two reports: counts that rose by more than least px and by more than share."""
    earlier = {json.dumps(pose["parameters"], sort_keys=True): pose for pose in before["poses"]}
    worse = []
    for index, pose in enumerate(after["poses"]):
        old = earlier.get(json.dumps(pose["parameters"], sort_keys=True))
        if old is None:
            continue
        for code in KINDS:
            a, b = old[code]["total"], pose[code]["total"]
            if b - a > max(least, share * a):
                worse.append(dict(code=code, frame=index, parameters=pose["parameters"],
                                  position=pose[code]["position"], before=a, after=b))
    return worse
