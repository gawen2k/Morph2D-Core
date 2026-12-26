"""Convert a layered parallax portrait rig description into a model.

The description lists separate layers and the fields that move them: a head depth
field turned by yaw and pitch, a tilt about a neck pivot, hair that hangs back from
the turn, a jaw drop, mouth pictures fitted into a mouth box and a skin field round
the mouth. The optional face section adds lids, gaze, brows, mouth corners, blush,
breath and hair sway (authoring.parallax_face). `Rig.place` is the reference for one
point. `convert` writes a version 3 model that keys the head turn on yaw and pitch
together and fades the mouth pictures; with plain it writes a version 2 model of
single-axis stages and switched pictures, without the face section.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import exposure, images, parallax_face
from .parallax_face import MOUTH, Face
from .model import (LEGACY_BYTES, LEGACY_DEFORMERS, MAX_BYTES, MAX_DEFORMERS, Binding, Deformer, Model, Part,
                    Runtime, Sample)

FORMAT = "morph2d.parallax"
KINDS = ("still", "body", "neck", "head", "back", "side", "loose")
HAIR = ("back", "side", "loose")
MAX_PARTS = 256
TEETH = 1.7  # how much larger than the rest of a mouth the upper teeth may get when it closes
MAX_AXES = 32
MAX_SAMPLES = 256
NARROW_ROWS = 8  # a pin spanning fewer rows of the tilt grid gets a stage of its own
MAX_MESH = 181  # 2 * 181 * 181 triangles fit the runtime's 65536 per part
_EPS = 0.01


def _ss(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


def _mix(a, b, t):
    return a + (b - a) * t


def _clamp(x):
    return min(1.0, max(0.0, x))


def _fit(v, a, b, c, d):
    """Map [a, b] onto [c, d]; outside it only shifts."""
    return v + c - a if v < a else v + d - b if v > b else c + (v - a) / (b - a) * (d - c)


class Rig:
    """A validated rig description and its reference motion for one point."""

    def __init__(self, data: dict):
        if data.get("format") != FORMAT or data.get("version") != 1:
            raise ValueError("Expected a morph2d.parallax version 1 description")
        self.data = data
        self.canvas = tuple(data["canvas"])
        if len(self.canvas) != 2 or any(type(n) is not int or not 1 <= n <= 2048 for n in self.canvas):
            raise ValueError("Canvas dimensions must be integers in 1..2048")
        self.limits = {k: float(data["limits"][k]) for k in ("yaw", "pitch", "tilt")}
        if any(not 0 < v <= 60 for v in self.limits.values()):
            raise ValueError("Limits must be degrees in (0, 60]")
        self.layers = [dict(layer) for layer in data["layers"]]
        self.mesh = data.get("mesh", 48)
        seen = set()
        for layer in self.layers:
            if layer["id"] in seen:
                raise ValueError(f"Duplicate layer id {layer['id']!r}")
            seen.add(layer["id"])
            if layer["kind"] not in KINDS:
                raise ValueError(f"Unknown kind {layer['kind']!r} in {layer['id']}")
            x, y, w, h = layer["box"]
            if w <= 0 or h <= 0:
                raise ValueError(f"Empty box in {layer['id']}")
        if any(type(n) is not int or not 1 <= n <= MAX_MESH
               for n in [self.mesh] + [layer["mesh"] for layer in self.layers if "mesh" in layer]):
            raise ValueError(f"Mesh cells must be integers in 1..{MAX_MESH}")
        mouth = data.get("mouth") or {}
        self.closed = mouth.get("closed")
        self.visemes = [dict(v) for v in mouth.get("visemes", ())]
        ids = [v["id"] for v in self.visemes]
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate viseme id")
        for layer in self.layers:
            show = layer.get("show")
            if show not in (None, "closed") and show not in ids:
                raise ValueError(f"Layer {layer['id']} shows unknown viseme {show!r}")
            mask = layer.get("mask")
            if mask and mask["layer"] not in seen:
                raise ValueError(f"Layer {layer['id']} is clipped by unknown layer")
        if self.visemes and self.closed is None:
            raise ValueError("Visemes need the closed mouth box")
        self.shapes = mouth.get("shapes") or {}
        if any(shape["show"] not in (None, *ids) for shape in self.shapes.values()):
            raise ValueError("A mouth shape shows an unknown viseme")
        self.plain = False
        self.face = Face(data["face"], self.layers, self.closed) if data.get("face") else None

    def bare(self) -> Rig:
        """The rig a version 2 model can hold: no face section, and none of the pictures only it shows."""
        layers = []
        for layer in self.layers:
            if "paint" in layer:
                continue
            kept = {k: v for k, v in layer.items() if k not in ("eye", "role", "brow", "swing")}
            layers.append(dict(kept, hidden=True) if layer.get("role") in parallax_face.SHUT else kept)
        rig = Rig({k: v for k, v in dict(self.data, layers=layers).items() if k != "face"})
        rig.plain = True
        return rig

    def moving(self) -> list[dict]:
        """Visible layers and the hidden ones whose alpha clips a visible layer."""
        clips = {layer["mask"]["layer"] for layer in self.visible() if layer.get("mask")}
        return [layer for layer in self.layers if not layer.get("hidden") or layer["id"] in clips]

    def layer(self, name: str) -> dict:
        return next(layer for layer in self.layers if layer["id"] == name)

    def visible(self) -> list[dict]:
        return [layer for layer in self.layers if not layer.get("hidden")]

    def mouth_box(self, say: dict | None) -> list[float]:
        """The mouth box moves from the closed box towards each viseme box by its share."""
        box = list(self.closed)
        for v in self.visemes:
            p = (say or {}).get(v["id"], 0.0)
            for i in range(4):
                box[i] += p * (v["to"][i] - self.closed[i])
        return box

    def mouth_shift(self, pose: dict) -> list[float]:
        """How far the sides of the mouth box are from the closed mouth, in the order of MOUTH."""
        box = self.mouth_box(pose.get("say"))
        return [box[i] - self.closed[i] + pose.get(name, 0.0) for i, name in enumerate(MOUTH)]

    def mouth_range(self) -> list[tuple[float, float]]:
        """Least and most shift of each side over all shapes, with room for a wider or narrower mouth."""
        wide, m = self.closed[2] - self.closed[0], self.closed
        shifts = [[v["to"][i] - m[i] for i in range(4)] for v in self.visemes]
        shifts += [shape[key] for shape in self.shapes.values() for key in ("full", "low")]
        spare = (.12 * wide, .03 * wide, .12 * wide, .03 * wide)
        return [(math.floor(min(0.0, *(s[i] for s in shifts)) - spare[i]),
                 math.ceil(max(0.0, *(s[i] for s in shifts)) + spare[i])) for i in range(4)]

    def jaw_drop(self, box) -> float:
        jaw = self.data.get("jaw")
        if not jaw:
            return 0.0
        return jaw["drop"] * _clamp((box[3] - jaw["closed"]) / (jaw["open"] - jaw["closed"]))

    def jaw_weight(self, x, y) -> float:
        jaw = self.data["jaw"]
        return (_ss(jaw["top"], jaw["top"] + jaw["band"], y)
                * math.exp(-0.5 * ((x - jaw["center"]) / jaw["width"]) ** 2))

    def skin(self, x, y, box):
        """Skin beside the mouth follows the mouth corners and fades before the face outline."""
        skin, m = self.data["skin"], self.closed
        return self.skin_pull(x, y, skin["follow"] * (box[0] - m[0]), skin["follow"] * (box[2] - m[2]),
                              skin["lift"] * ((box[1] + box[3]) - (m[1] + m[3])) / 2)

    def skin_pull(self, x, y, left, right, cy):
        """What a pull at the left corner, the right corner and downwards does to a point of the skin."""
        skin, m = self.data["skin"], self.closed
        u = _clamp((x - m[0]) / (m[2] - m[0]))
        dx, dy = _mix(left, right, u), cy * (skin["narrow"] + (1 - skin["narrow"]) * (2 * u - 1) ** 2)
        h = _clamp((y - m[1]) / (m[3] - m[1]))
        side, reach, line = skin["side"], skin["reach"], skin["outline"]
        kx = ((m[0] - x) / _mix(side[0], side[1], h) if x < m[0]
              else max(0.0, x - m[2]) / _mix(side[2], side[3], h))
        ky = (m[1] - y) / reach[0] if y < m[1] else max(0.0, y - m[3]) / reach[1]
        rows = line["rows"]
        n = min(len(rows) - 1.001, max(0.0, (y - line["top"]) / line["step"]))
        c = int(n)
        gl, gr = _mix(rows[c][0], rows[c + 1][0], n - c), _mix(rows[c][1], rows[c + 1][1], n - c)
        gain = ((1 - _ss(skin["core"], 1, math.hypot(kx, ky)))
                * _ss(0, 1, (x - gl - line["inset"]) / line["fade"][0])
                * _ss(0, 1, (gr - line["inset"] - x) / line["fade"][1]))
        return dx * gain, dy * gain

    def settle(self, layer: dict, x, y, say=None):
        """Rest point to the point the turn starts from: mouth fit, then skin."""
        show = layer.get("show")
        if show not in (None, "closed"):
            source, box = next(v["from"] for v in self.visemes if v["id"] == show), self.mouth_box(say)
            x, y = _fit(x, source[0], source[2], box[0], box[2]), _fit(y, source[1], source[3], box[1], box[3])
        if layer.get("skin") and self.closed:
            dx, dy = self.skin(x, y, self.mouth_box(say))
            x, y = x + dx, y + dy
        return x, y

    def hold(self, layer: dict, x, y):
        """Depth, share of the head turn and share that stays at rest, for a settled point."""
        kind, d = layer["kind"], self.data["depth"]
        if kind in ("still", "body"):
            return 0.0, 0.0, 0.0
        if kind == "neck":
            neck = self.data["neck"]
            return 0.0, 1 - _ss(neck[0], neck[1], y), 0.0
        ex, ey = (x - d["center"][0]) / d["radius"][0], (y - d["center"][1]) / d["radius"][1]
        f = 1 - ex * ex - ey * ey
        f = 0.5 * (f + math.sqrt(f * f + d["soft"]))
        bump = 0.0
        for b in d["bumps"]:
            gx, gy = (x - b["center"][0]) / b["radius"][0], (y - b["center"][1]) / b["radius"][1]
            bump += b["height"] * math.exp(-0.5 * (gx * gx + gy * gy))
        z = d["height"] * f + (0.0 if kind == "back" else 0.6 if kind == "side" else 1.0) * bump
        z += layer.get("lift", 0.0) * f
        w, pin = 1.0, 0.0
        if kind in HAIR:
            back = self.data["back"]
            behind = 1.0 if kind == "back" else 1 - _ss(*back["inner"], x) if kind == "side" else 0.0
            z -= (d["height"] * back["sink"] * behind * _ss(back["top"], back["top"] + back["band"], y)
                  * _mix(1.0, back["relief_gain"], _ss(*back["relief"], x)))
            hang = layer.get("hang", (0, 1))
            t = _mix(_clamp((y - hang[0]) / hang[1]), _clamp((y - back["top"]) / back["length"]), behind)
            w = 1 - _mix(back["hold"][0], back["hold"][1], behind) * t
            if kind == "back" and back.get("tail"):
                # Hair tied up behind the head hangs from its knot, and its tips follow the head the least.
                tail = back["tail"]
                w = min(w, 1 - tail["hold"] * _ss(*tail["across"], x) * _ss(tail["top"], tail["top"] + tail["length"], y))
            if layer.get("pin") and kind != "loose":
                pin = _ss(layer["pin"][0], layer["pin"][1], y)
        return z, w, pin

    def turn(self, layer: dict, x, y, yaw=0.0, pitch=0.0, tilt=0.0, drop=0.0):
        """Move a settled point by the head pose. Angles are degrees."""
        z, w, pin = self.hold(layer, x, y)
        sy, sp = math.sin(math.radians(yaw)), math.sin(math.radians(pitch))
        vx, vy = x + z * sy, y - z * sp
        if drop and layer["kind"] == "head":
            vy += drop * self.jaw_weight(x, y)
        if w:
            head = self.data["head"]
            px, py = head["pivot"]
            hx, hy = vx + head["shift"][0] * sy - px, vy - head["shift"][1] * sp - py
            c, s = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
            hx, hy = px + c * hx - s * hy, py + s * hx + c * hy
            vx, vy = _mix(vx, hx, w), _mix(vy, hy, w)
        return _mix(vx, x, pin), _mix(vy, y, pin)

    def skin_steps(self):
        """The skin's motion taken apart: sideways, down with the lower lip and up with the corners, the upper lip.

        Sideways comes first. It is the largest where the field changes fastest, and only the first step is
        looked up at rest points.
        """
        skin, lift = self.data["skin"], self.data["skin"]["lift"] / 2
        corner = .47 * self.face.data["smile"] if self.face and self.face.data.get("smile") else 0.0

        def lower(x, y, shift, smile):
            return self.skin_pull(x, y, 0.0, 0.0, lift * shift - corner * smile)

        def upper(x, y, shift):
            return self.skin_pull(x, y, 0.0, 0.0, lift * shift)

        def side(x, y, left, right):
            return self.skin_pull(x, y, skin["follow"] * left, skin["follow"] * right, 0.0)
        return side, lower, upper

    def fit_mouth(self, layer: dict, x, y, pose: dict):
        """A point of a mouth picture in the current mouth box: lift the corners, then fit the box."""
        source, shift = self.source(layer), self.mouth_shift(pose)
        if layer.get("teeth"):
            y = self.teeth(layer, y, shift[3], shift[1])
        if self.face and self.face.data.get("smile"):
            x, y = self.face.corner(source, x, y, pose, shift[3])
        box = [a + b for a, b in zip(self.closed, shift)]
        return _fit(x, source[0], source[2], box[0], box[2]), _fit(y, source[1], source[3], box[1], box[3])

    def teeth(self, layer: dict, y, lower, upper):
        """A row of the upper teeth, taken before the picture is fitted so that the fit gives it back its height.

        The teeth hang from the upper lip and keep the size they are drawn with. Where the mouth is so narrow that
        they would fill it, they shrink with it.
        """
        source, (top, most) = self.source(layer), layer["teeth"]
        high = (self.closed[3] + lower - self.closed[1] - upper) / (source[3] - source[1])
        return top + (y - top) * min(most, max(1.0, 1 / max(high, .05)))

    def source(self, layer: dict) -> list[float]:
        """The mouth box of the shape a mouth picture was drawn with."""
        return self.closed if layer["show"] == "closed" else next(
            v["from"] for v in self.visemes if v["id"] == layer["show"])

    def swing(self, layer: dict, x, y) -> float:
        """Share of the hair sway a rest point takes: none at the root and where a long strand lies on the shoulder."""
        if not layer.get("swing") or layer["kind"] not in HAIR:
            return 0.0
        kind, back, hang = layer["kind"], self.data["back"], layer.get("hang", (0, 1))
        behind = 1.0 if kind == "back" else 1 - _ss(*back["inner"], x) if kind == "side" else 0.0
        t = _mix(_clamp((y - hang[0]) / hang[1]), _clamp((y - back["top"]) / back["length"]), behind)
        pin = _ss(layer["pin"][0], layer["pin"][1], y) if layer.get("pin") and kind != "loose" else 0.0
        return t * math.sqrt(t) * _mix(layer["swing"], back.get("swing", 1.0), behind) * (1 - pin)

    def place(self, layer: dict, x, y, pose: dict | None = None):
        """Reference position of a rest point. pose: yaw, pitch, tilt, say {viseme: share} and any face axis."""
        pose = pose or {}
        head = [pose.get(name, 0.0) for name in ("yaw", "pitch", "tilt")]
        if self.plain:
            say = pose.get("say")
            x, y = self.settle(layer, x, y, say)
            return self.turn(layer, x, y, *head, self.jaw_drop(self.mouth_box(say)) if self.closed else 0.0)
        shift = self.mouth_shift(pose) if self.closed else [0.0] * 4
        if layer.get("show") is not None and self.closed:
            x, y = self.fit_mouth(layer, x, y, pose)
        if layer.get("skin") and self.closed:
            for move, values in zip(self.skin_steps(), ((shift[0], shift[2]), (shift[3], pose.get("smile", 0.0)),
                                                        (shift[1],))):
                dx, dy = move(x, y, *values)
                x, y = x + dx, y + dy
        if self.face:
            x, y = self.face.settle(layer, x, y, pose)
            for move in (self.face.sway, self.face.wind):
                x, y = move(self.swing(layer, x, y), x, y, pose)
        x, y = self.turn(layer, x, y, *head,
                         self.jaw_drop([a + b for a, b in zip(self.closed, shift)]) if self.closed else 0.0)
        return self.face.breathe(x, y, pose) if self.face and layer["kind"] != "still" else (x, y)


@dataclass
class _Field:
    """A sampled grid deformer, evaluated the way the runtime does."""
    deformer: Deformer

    def __post_init__(self):
        self.samples = {(s.value, s.second): s for s in self.deformer.samples}

    def at(self, x, y, key, second=None):
        cols, rows, left, top, width, height = self.deformer.grid
        sample = self.samples[key, second]
        u = _clamp((x - left) / width) * (cols - 1)
        v = _clamp((y - top) / height) * (rows - 1)
        i, j = min(int(u), cols - 2), min(int(v), rows - 2)
        u, v, n = u - i, v - j, j * cols + i
        a, b, c, d = (sample.offsets[n], sample.offsets[n + 1],
                      sample.offsets[n + cols], sample.offsets[n + cols + 1])
        return (x + _mix(_mix(a[0], b[0], u), _mix(c[0], d[0], u), v),
                y + _mix(_mix(a[1], b[1], u), _mix(c[1], d[1], u), v))


@dataclass
class Converted:
    """The model, the external texture each slot expects and what the conversion used."""
    rig: Rig
    model: Model
    textures: list[tuple[str, str | None, float | None]]  # slot id, layer id, alpha cut
    plain: bool
    summary: dict = field(default_factory=dict)

    def parameters(self, yaw=0.0, pitch=0.0, tilt=0.0, viseme: str | None = None, share=1.0, **face) -> dict:
        """Axis values for a head pose, one settled viseme and values of the face axes.

        A host that cross-fades two mouth pictures drives lips and the show_<id> axes itself.
        """
        values = {"yaw": yaw, "pitch": pitch, "tilt": tilt, **face}
        if viseme is not None and self.plain:
            values["mouth"] = [v["id"] for v in self.rig.visemes].index(viseme) + 1
            values[f"say_{viseme}"] = share
        elif viseme is not None:
            values.update({"lips": 0, f"show_{viseme}": 1})
            values.update(zip(MOUTH, self.rig.mouth_shift({**face, "say": {viseme: share}})))
        return values

    def shape(self, name: str, amount=1.0) -> dict:
        """Axis values of one of the rig's mouth shapes, said fully or less."""
        shape = self.rig.shapes[name]
        values = {"lips": 0, f"show_{shape['show']}": 1} if shape["show"] else {"lips": 1}
        return dict(values, **{axis: _mix(low, full, amount)
                               for axis, low, full in zip(MOUTH, shape["low"], shape["full"])})

    def load(self, folder: Path) -> list[tuple[int, int, bytes]]:
        """Read the layer files in slot order. A cut slot keeps only alpha at or above the cut."""
        cache, result = {}, []
        for _, name, cut in self.textures:
            if name is None:
                result.append((1, 1, bytes(4)))
                continue
            if name not in cache:
                layer = self.rig.layer(name)
                x, y, w, h = layer["box"]
                cache[name] = ((w, h, parallax_face.glow(w, h, layer["paint"])) if "paint" in layer
                               else images.read_png((Path(folder) / layer["file"]).read_bytes()))
                if cache[name][:2] != (w, h):
                    raise ValueError(f"Layer file {name} does not match its box")
            w, h, rgba = cache[name]
            if cut is not None:
                edge = math.ceil(cut * 255)
                solid = bytearray(rgba)
                solid[3::4] = bytes(255 if a >= edge else 0 for a in rgba[3::4])
                rgba = bytes(solid)
            result.append((w, h, rgba))
        return result


def _mesh(layer: dict, cells: int):
    """A regular lattice over the layer box, split like the source rig splits its quads."""
    x, y, w, h = layer["box"]
    n = cells + 1
    vertices = [(round(x + w * i / cells, 3), round(y + h * j / cells, 3),
                 round(i / cells, 6), round(j / cells, 6)) for j in range(n) for i in range(n)]
    triangles = []
    for j in range(cells):
        for i in range(cells):
            a = j * n + i
            triangles += [(a, a + 1, a + n), (a + 1, a + n + 1, a + n)]
    return vertices, triangles


def _undo(stage, x, y):
    """The point a stage moves onto (x, y)."""
    sx, sy = x, y
    for _ in range(12):
        gx, gy = stage(sx, sy)
        sx, sy = sx + x - gx, sy + y - gy
        if abs(x - gx) + abs(y - gy) < 1e-6:
            break
    return sx, sy


def _solve(stage, x, y, gx, gy):
    """The offset that makes the stage move (x, y) onto (gx, gy)."""
    ox = oy = 0.0
    for _ in range(8):
        qx, qy = stage(x + ox, y + oy)
        ox, oy = ox + gx - qx, oy + gy - qy
        if abs(gx - qx) + abs(gy - qy) < 1e-6:
            break
    return ox, oy


def _largest(node: Deformer):
    return (max(abs(o[0]) for s in node.samples for o in s.offsets),
            max(abs(o[1]) for s in node.samples for o in s.offsets))


def convert(rig: Rig, *, plain: bool = False, grid: int = 32, tilt_step: float = 4.0,
            cell: float = 10.0, merge: float = 4.0, tolerance: float = 0.3) -> Converted:
    """Build the model.

    Each group of layers that move alike gets a chain: jaw, the head turn, the part of the tilt
    the layer does not follow, then the shared tilt rotation. The runtime looks a grid up at the
    point the earlier stages already moved, while the reference reads everything at the rest
    point. The version 3 model therefore keys the turn on yaw and pitch in one deformer, which
    is exact without tilt, and keys the tilt stage on tilt and pitch, solved for the points the
    turn has moved. The jaw comes first, so its drop is keyed on pitch too and solved to fall
    straight down in the turned head; a stage on yaw before it adds the rest and is left out
    below tolerance px. Layers that end above the jaw keep a chain without these stages. A layer
    pinned over a height too short for the tilt grid gets a stage of its own for the pin, looked
    up before the rest of the tilt. A third stage on tilt and yaw mends what is left for layers
    whose share of the tilt changes sideways, also left out below tolerance. The smallest of
    these optional stages go first when the model would pass the deformer limit. Mouth pictures
    fade on the axes lips and show_<id>. Layers inside a group's area and within merge px of its
    motion join it through a small stage of their own.

    The mouth box has an axis per side, so any mouth shape and the way between two of them is one
    chain of stages. Eyes, brows, mouth corners and hair sway move first, each layer through small
    stages of its own (authoring.parallax_face), and the breath moves everything last.

    With plain the model is version 2: yaw, pitch and tilt are separate single-axis stages that
    drift in combined poses, the axis mouth switches the mouth pictures, an axis per viseme moves
    the box, and the face section is left out.
    """
    if not 2 <= grid <= 32 or min(tilt_step, cell, merge, tolerance) <= 0:
        raise ValueError("Invalid grid, tilt_step, cell, merge or tolerance")
    limit = min(MAX_DEFORMERS, LEGACY_DEFORMERS) if plain else MAX_DEFORMERS
    if plain:
        rig = rig.bare()
    while True:
        result = _assemble(rig, plain, grid, tilt_step, cell, merge, tolerance, limit)
        count = result.summary["deformers"]
        if count <= limit:
            return result
        used = sorted(item["gain"] for item in result.summary["splits"] if item["used"])
        if not used:
            raise ValueError(f"Model needs {count} deformers; the runtime allows {limit}")
        tolerance = used[0] + 1e-6


def _assemble(rig, plain, grid, tilt_step, cell, merge, tolerance, limit) -> Converted:
    lim = rig.limits
    yaw_keys = [-lim["yaw"], -lim["yaw"] / 2, 0.0, lim["yaw"] / 2, lim["yaw"]]
    pitch_keys = [-lim["pitch"], -lim["pitch"] / 2, 0.0, lim["pitch"] / 2, lim["pitch"]]
    steps = max(1, math.ceil(min(MAX_SAMPLES, lim["tilt"] / tilt_step)))
    tilt_keys = [lim["tilt"] * i / steps for i in range(-steps, steps + 1)]
    visemes, face = rig.visemes, rig.face
    spans = rig.mouth_range() if visemes and not plain else []
    axes = [("pitch", -lim["pitch"], 0, lim["pitch"], "clamp"), ("tilt", -lim["tilt"], 0, lim["tilt"], "clamp")]
    if visemes:
        if plain:
            axes.append(("mouth", 0, 0, len(visemes), "clamp"))
        else:
            axes.append(("lips", 0, 1, 1, "clamp"))
            axes += [(f"show_{v['id']}", 0, 0, 1, "clamp") for v in visemes]
            axes += [(name, low, 0, high, "clamp") for name, (low, high) in zip(MOUTH, spans)]
        if plain:
            axes += [(f"say_{v['id']}", 0, 0, 1, "clamp") for v in visemes]
    if face:
        axes += [(name, *parallax_face.AXES[name], "clamp") for name in face.axes(rig.visible())]
    px, py = (rig.data.get("head") or {"pivot": (0, 0)})["pivot"]

    def sampled(name, axis, rect, keys, offset, size=None, lines=None, second=None):
        """A grid deformer. With second (axis, keys) the offset also takes that axis's key."""
        left, top, width, height = (round(float(v), 3) for v in rect)
        cols, rows = size or tuple(min(grid, max(2, math.ceil(side / cell) + 1)) for side in (width, height))
        if lines and top < lines[0] < lines[1] < top + height:
            # Put two rows on the lines where the field bends, so the grid does not round them off.
            for between in range(grid, 0, -1):
                row = (lines[1] - lines[0]) / between
                above = math.ceil((lines[0] - top) / row)
                count = above + between + math.ceil((top + height - lines[1]) / row) + 1
                if count <= grid:
                    top, height, rows = round(lines[0] - above * row, 3), round((count - 1) * row, 3), count
                    break
        nodes = [(left + width * i / (cols - 1), top + height * j / (rows - 1))
                 for j in range(rows) for i in range(cols)]
        if second is None:
            return Deformer(name, None, axis, [
                Sample(k, 0, (0, 0), [tuple(round(c, 3) for c in offset(x, y, k)) for x, y in nodes])
                for k in keys], (cols, rows, left, top, width, height))
        return Deformer(name, None, axis, [
            Sample(k, 0, (0, 0), [tuple(round(c, 3) for c in offset(x, y, k, other)) for x, y in nodes], second=other)
            for other in second[1] for k in keys], (cols, rows, left, top, width, height), second=second[0])

    def bounds(layers, pad=(0.0, 0.0)):
        return (min(m["box"][0] for m in layers) - pad[0], min(m["box"][1] for m in layers) - pad[1],
                max(m["box"][0] + m["box"][2] for m in layers) + pad[0],
                max(m["box"][1] + m["box"][3] for m in layers) + pad[1])

    def travel(layer):
        # How far fitting the mouth moves the edges of a mouth picture, and how far eyes and brows go.
        if face and layer.get("role") == "iris":
            eye = face.eyes[layer["eye"]]
            far = [*map(abs, eye.get("far") or [0.0] * 4)]
            return max(eye["gaze"][0], *far[:2]), max(*eye["gaze"][1:], *far[2:])
        if face and layer.get("brow"):
            return 1.5 * face.data["brow"], 2 * face.data["brow"]
        if layer.get("show") is None or plain and layer["show"] == "closed" or not visemes:
            return 0.0, 0.0
        source = rig.source(layer)
        if not plain:
            most = [max(abs(rig.closed[i] + end - source[i]) for end in spans[i]) for i in range(4)]
            return max(most[0], most[2]), max(most[1], most[3]) + 2 * (face.data.get("smile") or 0 if face else 0)
        boxes = [rig.closed] + [v["to"] for v in visemes]
        return tuple(max(abs(box[i] - source[i]) for box in boxes for i in (axis, axis + 2)) for axis in (0, 1))

    # Layers with the same motion form a variant; a variant close to another rides on its chain.
    # The jaw takes a stage or two per viseme, so layers that end above it keep a chain without them.
    variants: dict[tuple, dict] = {}
    for layer in rig.moving():
        if layer["kind"] in ("still", "body"):
            continue
        ref = {k: layer[k] for k in ("kind", "lift", "hang", "pin", "swing") if layer.get(k) is not None}
        jaw = bool(visemes and rig.data.get("jaw") and ref["kind"] == "head" and (
            plain or layer["box"][1] + layer["box"][3] + travel(layer)[1] > rig.data["jaw"]["top"]))
        key = (jaw, ref["kind"], ref.get("lift", 0.0), tuple(ref.get("hang", ())), tuple(ref.get("pin", ())),
               ref.get("swing"))
        variants.setdefault(key, {"ref": ref, "jaw": jaw, "layers": [], "riders": []})["layers"].append(layer)
    groups = []
    for variant in sorted(variants.values(), key=lambda v: -len(v["layers"])):
        x0, y0, x1, y1 = bounds(variant["layers"])
        points = [(x0 + (x1 - x0) * i / 8, y0 + (y1 - y0) * j / 8) for i in range(9) for j in range(9)]

        def gap(base, pose):
            return max(math.dist(rig.turn(variant["ref"], x, y, **pose), rig.turn(base["ref"], x, y, **pose))
                       for x, y in points)
        for base in groups:
            a, b, c, d = bounds(base["layers"], (merge, merge))
            if (base["jaw"] == variant["jaw"] and base["ref"]["kind"] == variant["ref"]["kind"]
                    and not (face and variant["ref"].get("swing"))
                    and a <= x0 and b <= y0 and x1 <= c and y1 <= d
                    and max(gap(base, {"tilt": t}) for t in (-lim["tilt"], lim["tilt"])) < _EPS
                    and max(gap(base, pose) for pose in ({"yaw": yaw_keys[0]}, {"yaw": yaw_keys[-1]},
                                                         {"pitch": pitch_keys[0]}, {"pitch": pitch_keys[-1]})) < merge):
                base["riders"].append(variant)
                break
        else:
            groups.append(variant)

    deformers: list[Deformer] = []
    spin = breath = None
    if face and face.data.get("breath"):
        breath = sampled("breath", "breath", (0, 0, *rig.canvas), (-1, 0, 1), lambda x, y, k: (
            0.0, face.breathe(x, y, {"breath": k})[1] - y), (2, 32))
    entry: dict[str, str | None] = {}
    notes, splits = [], []
    for number, group in enumerate(groups):
        ref, name = group["ref"], f"{group['ref']['kind']}{number}"
        members = group["layers"] + [m for rider in group["riders"] for m in rider["layers"]]
        # Points reach a stage already moved by the ones before it; lookups clamp outside a grid.
        x0 = y0 = math.inf
        x1 = y1 = -math.inf
        for m in members:
            box = bounds([m], travel(m))
            x0, y0, x1, y1 = min(x0, box[0]), min(y0, box[1]), max(x1, box[2]), max(y1, box[3])
        reach = [0.0, 0.0]

        def rect():
            return (x0 - reach[0] - 1, y0 - reach[1] - 1,
                    x1 - x0 + 2 * reach[0] + 2, y1 - y0 + 2 * reach[1] + 2)

        def moved(x, y, yaw=0.0, pitch=0.0, tilt=0.0, who=ref):
            return rig.turn(who, x, y, yaw, pitch, tilt)

        def step(x, y, pose, start=None, who=ref):
            ax, ay = moved(x, y, who=who, **(start or {}))
            bx, by = moved(x, y, who=who, **dict(start or {}, **pose))
            return bx - ax, by - ay

        # A rider first moves by its difference from the group, sampled on its own small grid.
        own_entry = {}
        for count, rider in enumerate(group["riders"]):
            a, b, c, d = (pick(box) for pick, box in zip((min, min, max, max), zip(
                *(bounds([m], [1 + v for v in travel(m)]) for m in rider["layers"]))))
            first = None
            stages = ((("pitch", pitch_keys, None), ("yaw", yaw_keys, None)) if plain
                      else (("yaw", yaw_keys, ("pitch", pitch_keys)),))
            for axis, keys, second in stages:
                def differ(x, y, k, other=0.0, axis=axis, second=second, who=rider["ref"]):
                    pose = {axis: k} if second is None else {axis: k, second[0]: other}
                    mine, theirs = step(x, y, pose, who=who), step(x, y, pose)
                    return mine[0] - theirs[0], mine[1] - theirs[1]
                node = sampled(f"{name}_r{count}_{axis if plain else 'turn'}", axis, (a, b, c - a, d - b), keys,
                               differ, second=second)
                dx, dy = _largest(node)
                if max(dx, dy) >= _EPS:
                    node.parent, first = first, node.id
                    deformers.append(node)
                    reach[0], reach[1] = max(reach[0], dx), max(reach[1], dy)
            for m in rider["layers"]:
                own_entry[m["id"]] = first
        reach[0], reach[1] = 2 * reach[0], 2 * reach[1]  # a rider's two stages can add up

        chain: list[Deformer] = []

        def add(node):
            dx, dy = _largest(node)
            if max(dx, dy) < _EPS:
                return None
            reach[0] += dx
            reach[1] += dy
            chain.append(node)
            return node

        if face and ref.get("swing"):
            # Hair sways at its rest place first, so every later stage takes the strand where it hangs.
            for move, one, two in ((face.sway, "sway_x", "sway_y"), (face.wind, "wind_sin", "wind_cos")):
                if not face.data.get(one.split("_")[0]):
                    continue

                def swung(x, y, k, other, move=move, one=one, two=two):
                    nx, ny = move(rig.swing(ref, x, y), x, y, {one: k, two: other})
                    return nx - x, ny - y
                ends = parallax_face.AXES[one]
                add(sampled(f"{name}_{one.split('_')[0]}", one, rect(), ends, swung, second=(two, ends)))

        def lowered(x, y, fallen, yaw, pitch):
            # The turn reads its depth at the point the jaw has lowered, and depth changes fast
            # under the chin. These offsets are solved so that the turned point falls straight down.
            if not fallen:
                return 0.0, 0.0
            tx, ty = moved(x, y, yaw, pitch)
            return _solve(lambda a, b: moved(a, b, yaw, pitch), x, y, tx, ty + fallen)

        if group["jaw"] and plain:
            jaw = rig.data["jaw"]
            for v in visemes:
                span = v["to"][3] - rig.closed[3]
                keys = {0.0, 1.0}
                for edge in (jaw["closed"], jaw["open"]):
                    if span and 0 < (edge - rig.closed[3]) / span < 1:
                        keys.add((edge - rig.closed[3]) / span)
                keys = sorted(keys)

                def fall(x, y, p, v=v):
                    return rig.jaw_drop(rig.mouth_box({v["id"]: p})) * rig.jaw_weight(x, y)
                add(sampled(f"{name}_jaw_{v['id']}", f"say_{v['id']}", rect(), keys,
                            lambda x, y, p: (0.0, fall(x, y, p))))
        elif group["jaw"]:
            jaw, (low, high) = rig.data["jaw"], spans[3]
            edges = [round(jaw[key] - rig.closed[3], 3) for key in ("closed", "open")]
            keys = sorted({low, 0, high, *(edge for edge in edges if low < edge < high)})

            def fallen(x, y, shift):
                return rig.jaw_drop([0, 0, 0, rig.closed[3] + shift]) * rig.jaw_weight(x, y)
            left, top, width, height = rect()
            above = max(0.0, jaw["top"] - 1 - top)  # nothing falls there, so rows start below
            area = (left, top + above, width, height - above)
            drop = sampled(f"{name}_jaw", "mouth_b", area, keys,
                           lambda x, y, k, pitch: lowered(x, y, fallen(x, y, k), 0.0, pitch),
                           second=("pitch", [pitch_keys[0], 0.0, pitch_keys[-1]]))
            if max(_largest(drop)) >= _EPS:
                field = _Field(drop)

                def swing(x, y, k, yaw):
                    # What yaw adds, solved so that the stage above, looked up after this one, completes it.
                    if not yaw or not fallen(x, y, k):
                        return 0.0, 0.0
                    ox, oy = lowered(x, y, fallen(x, y, k), yaw, 0.0)
                    return _solve(lambda a, b: field.at(a, b, k, 0.0), x, y, x + ox, y + oy)
                side = sampled(f"{name}_jawside", "mouth_b", area, keys, swing,
                               second=("yaw", [yaw_keys[0], 0.0, yaw_keys[-1]]))
                gain = max(_largest(side))
                splits.append({"stage": side.id, "gain": round(gain, 3), "used": gain >= tolerance})
                if gain >= tolerance:
                    add(side)
                add(drop)

        turn = None
        if plain:
            add(sampled(f"{name}_yaw", "yaw", rect(), yaw_keys, lambda x, y, k: step(x, y, {"yaw": k})))
            add(sampled(f"{name}_pitch", "pitch", rect(), pitch_keys, lambda x, y, k: step(x, y, {"pitch": k})))
        else:
            turn = add(sampled(f"{name}_turn", "yaw", rect(), yaw_keys,
                               lambda x, y, k, other: step(x, y, {"yaw": k, "pitch": other}),
                               second=("pitch", pitch_keys)))

        def unspun(x, y, yaw=0.0, pitch=0.0, tilt=0.0, who=ref):
            # Where the point has to be before the shared rotation turns it about the pivot.
            c, s = math.cos(math.radians(-tilt)), math.sin(math.radians(-tilt))
            tx, ty = moved(x, y, yaw, pitch, tilt, who)
            return px + c * (tx - px) - s * (ty - py), py + s * (tx - px) + c * (ty - py)

        found: dict[tuple, tuple] = {}

        def origin(x, y, yaw, pitch, who=ref):
            # The rest point that the turn moves onto (x, y). The rig's own motion is undone, not the
            # sampled stage: outside its grid a stage repeats its edge, which no turned point follows.
            if turn is None:
                return x, y
            key = x, y, yaw, pitch, who is ref  # the same points come back for every tilt
            if key not in found:
                found[key] = _undo(lambda a, b: moved(a, b, yaw, pitch, who=who), x, y)
            return found[key]

        def aim(x, y, k, yaw, pitch, who=ref):
            # Where a point the turn has moved to (x, y) has to be before the shared rotation.
            return unspun(*origin(x, y, yaw, pitch, who), yaw, pitch, k, who)

        def below(quiet, pad=(0.0, 0.0)):
            # The group's area without the rows on top where quiet(x, y, tilt, pitch) stays under _EPS.
            # A grid repeats its edge, so its rows are better spent where something changes.
            left, top, width, height = rect()
            left, width, height = left - pad[0], width + 2 * pad[0], height + pad[1]
            first = next((j for j in range(128) if any(
                quiet(left + width * i / 8, top + height * j / 128, k, pitch) >= _EPS
                for i in range(9) for k in (tilt_keys[0], tilt_keys[-1]) for pitch in pitch_keys)), 1)
            skip = height * max(0, first - 1) / 128
            return left, top + skip, width, height - skip

        turned = max(math.dist(moved(x, y, tilt=lim["tilt"]), (x, y)) for x in (x0, x1) for y in (y0, y1))
        if turned >= _EPS:
            bend, free, pinned = None, ref, None
            if ref["kind"] in HAIR:
                back, hang = rig.data["back"], ref.get("hang", (0, 1))
                bend = ((back["top"], back["top"] + back["length"]) if ref["kind"] == "back"
                        else (hang[0], hang[0] + hang[1]))
                outer, inside = back["inner"]
                behind = x0 < inside if outer < inside else x1 > inside
                if ref["kind"] == "side" and behind and hang[0] < back["top"] and not plain:
                    bend = (hang[0], back["top"])  # where the part that moves like back hair starts to hang
            # Too many keys only matter if the stage is kept, and its ends tell that much sooner.
            crowded = len(tilt_keys) * (1 if plain else len(pitch_keys)) > MAX_SAMPLES
            lean_keys = [tilt_keys[0], 0.0, tilt_keys[-1]] if crowded else tilt_keys
            if plain:
                def untilt(x, y, k):
                    ux, uy = unspun(x, y, tilt=k)
                    ox, oy = moved(x, y)
                    return ux - ox, uy - oy
                lean = sampled(f"{name}_untilt", "tilt", rect(), lean_keys, untilt, lines=bend)
            else:
                def lean_for(who, pad=(0.0, 0.0)):
                    def untilt(x, y, k, pitch):
                        if not k:
                            return 0.0, 0.0
                        ux, uy = aim(x, y, k, 0.0, pitch, who)
                        return ux - x, uy - y
                    area = below(lambda x, y, k, pitch: math.hypot(*untilt(x, y, k, pitch)), pad)
                    return sampled(f"{name}_untilt", "tilt", area, lean_keys, untilt, lines=bend,
                                   second=("pitch", pitch_keys))
                lean = lean_for(ref)
                if ref.get("pin"):
                    # The share changes within the pin's height. If that is only a few rows of the grid
                    # and a grid of its own has them clearly closer, the pin goes first and the rest is
                    # built as if there were no pin. A wide pin stays in the tilt stage, because the
                    # split leaves out how the pin and a sideways turn add up.
                    unpinned = {key: value for key, value in ref.items() if key != "pin"}
                    area = below(lambda x, y, k, pitch: math.dist(aim(x, y, k, 0.0, pitch),
                                                                  aim(x, y, k, 0.0, pitch, unpinned)))
                    row = lean.grid[5] / (lean.grid[1] - 1)
                    if ref["pin"][1] - ref["pin"][0] < NARROW_ROWS * row and 4 * area[3] / (grid - 1) < 3 * row:
                        free = unpinned
                if free is not ref:
                    # The pin moves points before the tilt stage looks them up, so that grid reaches further.
                    shifts = [[abs(a - b) for a, b in zip(aim(x, y, k, 0.0, 0.0), aim(x, y, k, 0.0, 0.0, free))]
                              for x in (x0, x1) for y in (y0, (y0 + y1) / 2, y1) for k in (tilt_keys[0], tilt_keys[-1])]
                    lean = lean_for(free, [max(s[axis] for s in shifts) for axis in (0, 1)])
                    field = _Field(lean)

                    def pin(x, y, k, pitch):
                        # Solved so that the tilt stage, looked up at the pinned point, lands on the goal.
                        if not k or y <= area[1] + 1e-3:
                            return 0.0, 0.0
                        return _solve(lambda a, b: field.at(a, b, k, pitch), x, y, *aim(x, y, k, 0.0, pitch))
                    pinned = sampled(f"{name}_pin", "tilt", area, lean_keys, pin, (lean.grid[0], grid),
                                     second=("pitch", pitch_keys))
            if pinned or max(_largest(lean)) >= _EPS:
                if crowded:
                    raise ValueError(f"tilt_step {tilt_step} gives {name}_untilt more keys than the {MAX_SAMPLES} "
                                     "the runtime allows; use a larger one")
                if pinned:
                    add(pinned)
                if turn is not None:
                    after = _Field(lean)

                    def sideways(x, y, k, yaw):
                        # Solved so that the tilt stage, looked up at the mended point, lands on the goal.
                        if not k or not yaw:
                            return 0.0, 0.0
                        return _solve(lambda a, b: after.at(a, b, k, 0.0), x, y, *aim(x, y, k, yaw, 0.0, free))
                    mend = sampled(f"{name}_sideways", "tilt", lean.grid[2:], [tilt_keys[0], 0.0, tilt_keys[-1]],
                                   sideways, lean.grid[:2], second=("yaw", [yaw_keys[0], 0.0, yaw_keys[-1]]))
                    gain = max(_largest(mend))
                    splits.append({"stage": mend.id, "gain": round(gain, 3), "used": gain >= tolerance})
                    if gain >= tolerance:
                        add(mend)
                add(lean)
            if spin is None:
                spin = Deformer("tilt", breath and breath.id, "tilt", [Sample(k, k, (px, py)) for k in (-lim["tilt"], 0.0, lim["tilt"])])
            chain.append(spin)
        for node, parent in zip(chain, chain[1:] + [breath]):
            if node is not spin:
                node.parent = parent.id if parent else None
                deformers.append(node)
        first = chain[0].id if chain else breath and breath.id
        for node in deformers:
            if node.id.startswith(f"{name}_r") and node.parent is None:
                node.parent = first
        notes.append({"group": name, "layers": [m["id"] for m in group["layers"]],
                      "riders": [[m["id"] for m in rider["layers"]] for rider in group["riders"]],
                      "stages": [n.id for n in chain]})

        lips: dict[tuple, str] = {}
        for m in members:
            head = own_entry.get(m["id"]) or first
            made = []  # the layer's own stages, first one first
            if m.get("skin") and rig.closed and visemes:
                # Grid nodes sit on the layer's own lattice, so its vertices take the field exactly.
                bx, by, bw, bh = m["box"]
                skin, box, cells = rig.data["skin"], rig.closed, m.get("mesh", rig.mesh)
                span = (box[0] - max(skin["side"][:2]), box[1] - skin["reach"][0],
                        box[2] + max(skin["side"][2:]), box[3] + skin["reach"][1])
                i0 = max(0, math.floor((span[0] - bx) / (bw / cells)))
                i1 = min(cells, math.ceil((span[2] - bx) / (bw / cells)))
                j0 = max(0, math.floor((span[1] - by) / (bh / cells)))
                j1 = min(cells, math.ceil((span[3] - by) / (bh / cells)))
                size = (min(grid, max(2, i1 - i0 + 1)), min(grid, max(2, j1 - j0 + 1)))
                area = (bx + bw * i0 / cells, by + bh * j0 / cells,
                        bw * (i1 - i0) / cells, bh * (j1 - j0) / cells)
                if plain:
                    made += [sampled(f"{m['id']}_skin_{v['id']}", f"say_{v['id']}", area, [0.0, 1.0],
                                     lambda x, y, p, v=v: rig.skin(x, y, rig.mouth_box({v["id"]: p})), size)
                             for v in visemes]
                else:
                    across, lower, upper = rig.skin_steps()
                    fine = tuple(min(grid, max(n, 2, math.ceil(side / cell) + 1)) for n, side in zip(size, area[2:]))
                    ends = [(low, 0, high) for low, high in spans]
                    smiles = ("smile", parallax_face.AXES["smile"]) if face and face.data.get("smile") else None
                    made.append(sampled(f"{m['id']}_skin_side", "mouth_l", area, ends[0], across, size,
                                        second=("mouth_r", ends[2])))
                    made.append(sampled(f"{m['id']}_skin_lower", "mouth_b", area, ends[3],
                                        lambda x, y, k, smile=0.0: lower(x, y, k, smile), fine, second=smiles))
                    made.append(sampled(f"{m['id']}_skin_upper", "mouth_t", area, ends[1], upper, fine))
            if m.get("show") is not None and visemes and plain and m["show"] != "closed":
                v = next(v for v in visemes if v["id"] == m["show"])
                a, b, c, d = v["from"]
                samples = []
                for p in (0.0, 1.0):
                    box = rig.mouth_box({v["id"]: p})
                    left, right = round(box[0] - a, 3), round(box[2] - c, 3)
                    up, down = round(box[1] - b, 3), round(box[3] - d, 3)
                    samples.append(Sample(p, 0, (0, 0), [(left, up), (right, up), (left, down), (right, down)]))
                made.append(Deformer(f"{m['id']}_fit", None, f"say_{v['id']}", samples, (2, 2, a, b, c - a, d - b)))
            elif m.get("show") is not None and visemes and not plain:
                shared = lips.get((m["show"], head))  # the upper and the lower lip move alike
                teeth = m.get("teeth") and sampled(
                    f"{m['id']}_teeth", "mouth_b", (m["box"][0], m["teeth"][0], m["box"][2], m["box"][1] + m["box"][3] - m["teeth"][0]),
                    [low + (high - low) * i / 8 for low, high in (spans[3],) for i in range(9)],
                    lambda x, y, lower, upper, m=m: (0.0, rig.teeth(m, y, lower, upper) - y), (2, 2),
                    second=("mouth_t", (spans[1][0], 0, spans[1][1])))
                if shared and not teeth:
                    entry[m["id"]] = shared
                    continue
                if shared:
                    head = shared
                else:
                    made += _mouth_stages(rig, m, spans, sampled)
                    if made:
                        lips[m["show"], head] = made[0].id
                if teeth:
                    made.insert(0, teeth)
            if face:
                made += face.stages(m, sampled)
            for node in reversed(made):
                if max(_largest(node)) >= _EPS:
                    node.parent, head = head, node.id
                    deformers.append(node)
            entry[m["id"]] = head
    if spin is not None:
        deformers.append(spin)
    if breath:
        deformers.append(breath)
        entry.update((layer["id"], breath.id) for layer in rig.moving() if layer["kind"] == "body")

    textures: list[tuple[str, str | None, float | None]] = [("blank", None, None)]
    parts, bindings = [], []
    masks: dict[tuple, str] = {}
    roles: dict[str, set] = {}
    for layer in rig.visible():
        if layer.get("eye"):
            roles.setdefault(layer["eye"], set()).add(layer["role"])
    order = 0
    for layer in rig.visible():
        name = layer["id"]
        cells = layer.get("mesh", rig.mesh) if name in entry and entry[name] else 1
        vertices, triangles = _mesh(layer, cells)
        textures.append((name, name, None))
        show = layer.get("show")
        index = None if show in (None, "closed") else [v["id"] for v in visemes].index(show) + 1
        parts.append(Part(name, "blank" if index and plain else name, vertices, triangles, []))
        switches, fade, fades, own_axis = [], None, [(0, 0), (1, 1)], "mouth"
        if not plain:
            fade = None if show is None or not visemes else "lips" if show == "closed" else f"show_{show}"
            if face and (layer.get("eye") or layer.get("blush")):
                fade, fades = parallax_face.fades(layer, face.eyes.get(layer.get("eye")))
            if face and layer.get("role") in parallax_face.SHUT and "joy" in roles.get(layer["eye"], ()):
                # The joy axis swaps the picture of the shut eye.
                own_axis, there = "joy", layer["role"] == "joy"
                switches = [(.5, name if there else "blank", order)]
                if there:
                    parts[-1].texture = "blank"
        elif show == "closed" and visemes:
            switches = [(0.5, "blank", order)]
        elif index:
            switches = [(index - 0.5, name, order)]
            if index < len(visemes):
                switches.append((index + 0.5, "blank", order))
        mask = None
        if layer.get("mask"):
            source, cut = rig.layer(layer["mask"]["layer"]), layer["mask"].get("cut")
            mask = masks.get((source["id"], cut))
            if mask is None:
                mask = masks[source["id"], cut] = f"{source['id']}_mask"
                slot = source["id"]
                if cut is not None:
                    slot = f"{source['id']}_cut"
                    textures.append((slot, source["id"], cut))
                elif source.get("hidden"):
                    textures.append((slot, slot, None))
                cells = source.get("mesh", rig.mesh) if entry.get(source["id"]) else 1
                parts.append(Part(mask, slot, *_mesh(source, cells), []))
                bindings.append(Binding(mask, entry.get(source["id"])))
        bindings.append(Binding(name, entry.get(name), mask, 1, order, own_axis if switches else None, switches,
                                fade, fades if fade else []))
        order += 1
    if len({t[0] for t in textures}) != len(textures) or len({p.id for p in parts}) != len(parts):
        raise ValueError("Layer ids collide with generated texture or mask ids")
    if len(parts) > MAX_PARTS or len(axes) + 1 > MAX_AXES:
        raise ValueError(f"Model needs {len(parts)} parts and {len(axes) + 1} axes; "
                         f"the runtime allows {MAX_PARTS} and {MAX_AXES}")
    model = Model(rig.canvas, ("yaw", -lim["yaw"], 0, lim["yaw"]),
                  {slot: [["00000000"]] for slot, _, _ in textures}, parts, axes, deformers, bindings)
    summary = {
        "axes": [model.parameter[0]] + [a[0] for a in axes],
        "deformers": len(deformers), "parts": len(parts), "textures": len(textures),
        "vertices": sum(len(p.vertices) for p in parts),
        "triangles": sum(len(p.triangles) for p in parts),
        "deformer_samples": sum(len(d.samples) for d in deformers),
        "most_samples": max((len(d.samples) for d in deformers), default=0),
        "grid_points": sum(d.grid[0] * d.grid[1] * len(d.samples) for d in deformers if d.grid),
        "groups": notes, "splits": splits, "tolerance": tolerance, "version": 2 if plain else 3,
        "limits": {"deformers": limit, "parts": MAX_PARTS, "axes": MAX_AXES,
                   "bytes": LEGACY_BYTES if plain else MAX_BYTES},
    }
    return Converted(rig, model, textures, plain, summary)


def _mouth_stages(rig: Rig, layer: dict, spans, sampled) -> list[Deformer]:
    """Corner lift and fit of one mouth picture, first stage first."""
    name, source, made = layer["id"], rig.source(layer), []
    a, b, c, d = source
    area, ends = (a, b, c - a, d - b), [(low, 0, high) for low, high in spans]
    if rig.face and rig.face.data.get("smile"):
        reach = (c - a) / 8  # the corners go on lifting a little beyond the box

        def lifted(x, y, k, lower):
            nx, ny = rig.face.corner(source, x, y, {"smile": k}, lower)
            return nx - x, ny - y
        low, _, high = ends[3]
        made.append(sampled(f"{name}_corner", "smile", (a - reach, b, c - a + 2 * reach, d - b),
                            parallax_face.AXES["smile"], lifted, (21, 2),
                            second=("mouth_b", sorted({low, 0, *(round(high * i / 5, 3) for i in range(1, 6))}))))
    closed = rig.closed
    made.append(sampled(f"{name}_wide", "mouth_l", area, ends[0], lambda x, y, left, right: (
        closed[0] + left - a if x < (a + c) / 2 else closed[2] + right - c, 0.0), (2, 2), second=("mouth_r", ends[2])))
    made.append(sampled(f"{name}_high", "mouth_b", area, ends[3], lambda x, y, lower, upper: (
        0.0, closed[1] + upper - b if y < (b + d) / 2 else closed[3] + lower - d), (2, 2), second=("mouth_t", ends[1])))
    return made


def geometry_error(converted: Converted, info: dict, pose: dict, *, every: int = 1) -> dict:
    """Compare a preview's vertices with the reference. Returns px error per layer and overall.

    Previews list drawn parts only, so mask sources are not compared. every looks at one vertex out of so many.
    """
    rig, worst, total, count, layers = converted.rig, 0.0, 0.0, 0, {}
    for drawn in info["parts"]:
        layer = rig.layer(drawn["id"])
        if drawn.get("texture") == "blank" or drawn.get("opacity") == 0:
            continue
        part = next(p for p in converted.model.parts if p.id == drawn["id"])
        high = 0.0
        for (x, y, _, _), (ex, ey) in zip(part.vertices[::every], drawn["vertices"][::every]):
            rx, ry = rig.place(layer, x, y, pose)
            e = math.hypot(ex - rx, ey - ry)
            high, total, count = max(high, e), total + e, count + 1
        layers[drawn["id"]] = round(high, 3)
        worst = max(worst, high)
    return {"max": round(worst, 3), "mean": round(total / max(1, count), 4), "layers": layers}


def _ramp(keys, value):
    for (a, low), (b, high) in zip(keys, keys[1:]):
        if value <= b:
            return _mix(low, high, _clamp((value - a) / (b - a)))
    return keys[-1][1]


def baked(converted: Converted, pose: dict) -> bytes:
    """A one-pose model with the reference positions in vertex keys and no deformers.

    Its render differs from the source rig only by sampling and blending, so it gives the
    floor that the deformer model is measured against. Axis t: 0 is rest, 1 is the pose.
    """
    rig = converted.rig
    said = next((k for k, share in (pose.get("say") or {}).items() if share), "closed")
    parts, opacities = [], {}
    for part in converted.model.parts:
        mask = part.id.endswith("_mask") and part.id not in {layer["id"] for layer in rig.layers}
        layer = rig.layer(part.id[:-5] if mask else part.id)
        texture = part.texture if mask else part.id
        if not mask and layer.get("show") is not None and layer["show"] != said:
            texture = "blank"
        if not mask and rig.face and (layer.get("eye") or layer.get("blush")):
            axis, keys = parallax_face.fades(layer, rig.face.eyes.get(layer.get("eye")))
            wrong = layer.get("role") in parallax_face.SHUT and (pose.get("joy", 0) >= .5) != (layer["role"] == "joy")
            opacities[part.id] = 0 if wrong else _ramp(keys, pose.get(axis, 0))
        offsets = []
        for x, y, _, _ in part.vertices:
            px, py = rig.place(layer, x, y, pose)
            offsets.append((round(px - x, 3), round(py - y, 3)))
        parts.append(Part(part.id, texture, part.vertices, part.triangles,
                          [(0, [(0, 0)] * len(offsets)), (1, offsets)]))
    masks = [Binding(b.part, None, b.mask, opacities.get(b.part, 1)) for b in converted.model.bindings
             if b.mask or b.part in opacities]
    return Model(rig.canvas, ("t", 0, 0, 1), converted.model.textures, parts, [], [], masks).encode()


def _rests(hair: list, strands: tuple, dress: list, cloth: tuple, share=.05) -> bool:
    """Whether enough strands, taken column by column, end on the dress or behind it."""
    (w, h, strands), (width, height, cloth) = strands, cloth
    x, y, left, top = round(hair[0]), round(hair[1]), round(dress[0]), round(dress[1])
    columns = ends = 0
    for column in range(w):
        alpha = strands[4 * column + 3::4 * w]
        row = next((r for r in range(h - 1, -1, -1) if alpha[r] > 128), None)
        if row is None:
            continue
        columns += 1
        u, v = x + column - left, y + row - top
        ends += 0 <= u < width and 0 <= v < height and cloth[4 * (v * width + u) + 3] > 128
    return ends > share * columns


def _tail(box: list, picture: tuple, ear: list, near: int, a: float) -> dict | None:
    """Where hair tied up behind the head hangs: it stands out behind the ear by more than half the head's width."""
    (left, top), (width, height, rgba) = box[:2], picture
    rows = []
    for row in range(0, height, 4):
        alpha = rgba[4 * row * width + 3:4 * (row + 1) * width:4]
        solid = [i for i, value in enumerate(alpha) if value > 128]
        if solid:
            rows.append((top + row, left + solid[0], left + solid[-1]))
    # Beside the ear, where loose hair lies close to the head.
    beside = [ear[0] - first if near == 0 else last - ear[2] for y, first, last in rows if ear[1] <= y <= ear[3]]
    if not beside or min(beside) < .6 * a:
        return None
    edge, far = (ear[0], ear[0] - min(beside)) if near == 0 else (ear[2], ear[2] + min(beside))
    return {"across": [edge, _mix(edge, far, .8)], "top": rows[0][0] + .3 * (ear[1] - rows[0][0]),
            "length": max(1.0, 1.1 * (ear[3] - rows[0][0])), "hold": .85}


def describe(source: dict, folder: Path, *, limits=(15.0, 10.0, 16.0), mesh: int | None = None) -> dict:
    """Derive a rig description from measured face stats and layer boxes.

    mesh is the number of cells along each side of every moving layer. Without it a layer gets cells of about
    a sixteenth of half the head's width, 4 to 48 a side.

    source: canvas, layers [{id, box, file}] back to front and stats (head, eyes, ear, nose,
    mouth, mouths {M, A, E, I, O}, dressTop). Layer ids name their role the way the browser
    test rig does (paper, dress, neck, back, nape, under, lock*, fly, face, lip*, m<shape>,
    white*/iris*, closed*/joy*).
    """
    st, layers = source["stats"], source["layers"]
    box = {layer["id"]: layer["box"] for layer in layers}
    x0, y0, x1, y1 = st["head"]
    a, b = (x1 - x0) / 2, (y1 - y0) / 2
    mx, my = (st["mouth"][0] + st["mouth"][2]) / 2, (st["mouth"][1] + st["mouth"][3]) / 2
    ex = (st["eyes"][0]["cx"] + st["eyes"][1]["cx"]) / 2
    ey = (st["eyes"][0]["cy"] + st["eyes"][1]["cy"]) / 2
    ear, m, shapes = st["ear"], st["mouths"]["M"], st["mouths"]
    # The visible ear tells which side of the head faces the viewer. The hair rules below are written from that
    # side towards the far one, so a mirrored picture gets the mirrored rig.
    right = (ear[0] + ear[2]) / 2 > ex
    near, far, outer, face_side, along = (1, 0, ear[2], ear[0], -1) if right else (0, 1, ear[0], ear[2], 1)
    locks = ("lockL", "lockR")
    order = [layer["id"] for layer in layers]
    tucked = {name for name in locks if name in order and "ear" in order and order.index(name) < order.index("ear")}
    pivot = [(face_side + mx) / 2, y1 + 40]

    def bottom(name):
        return box[name][1] + box[name][3]

    hang = {}
    if "back" in box:
        hang["back"] = hang["nape"] = [ear[3] - 10, max(260, bottom("back") - ear[3] + 20)]
    for name, eye, rise in ((locks[near], near, 40), (locks[far], far, 60)):
        if name in box:
            # A strand below the ear comes out from behind it and is held there.
            top = ear[3] - 20 if name in tucked else st["eyes"][eye]["cy"] - rise
            hang[name] = [top, bottom(name) - top]
    hang["fly"] = [-200, 2600]
    hang["under"] = [hang.get(locks[far], [st["eyes"][far]["cy"] - 60])[0], 1400]
    files = {layer["id"]: layer["file"] for layer in layers}

    def read(name):
        return images.read_png((Path(folder) / files[name]).read_bytes())

    tail = _tail(box["back"], read("back"), ear, near, a) if "back" in box else None

    # Hair is held by the shoulders where its ends lie on them; a bob that only hangs lower than the collar swings.
    pin = None
    if "back" in box and bottom("back") > st["dressTop"] and (
            "dress" not in box or _rests(box["back"], read("back"), box["dress"], read("dress"))):
        pin = [ear[3] - 40, st["dressTop"] - 40]
    long_under = "under" in box and bottom("under") > st["dressTop"] - 40

    def kind(name):
        if name == "paper":
            return "still"
        if name == "dress":
            return "body"
        if name == "neck":
            return "neck"
        if name in ("back", "nape"):
            return "back"
        if name.startswith("lock") or "under" in name:
            return "side"
        return "loose" if name == "fly" else "head"

    lift = {"crown": 9, "fly": 9, "lockL": 12, "lockR": 12, "nose": 5, "lashL": 2, "lashR": 2, "browL": 3, "browR": 3}
    opening = {"A": 0.92, "E": 0.85, "I": 1.0, "O": 1.0}
    visemes = []
    for key in "AEIO":
        if key in shapes and "m" + key in box:
            goal = list(shapes[key]) if key == "O" else [m[i] + (shapes[key][i] - m[i]) * opening[key] for i in range(4)]
            visemes.append({"id": key.lower(), "from": list(shapes[key]), "to": [round(v, 4) for v in goal]})
    neck = [y1 - 60, max(y1 + 110, st["dressTop"] - 20)]
    face, fields, painted = parallax_face.describe(st, box, source["canvas"], near=near, hang=hang, neck=neck, a=a, read=read)
    out = []
    for layer in layers:
        name = layer["id"]
        item = {"id": name, "file": layer["file"], "box": layer["box"], "kind": kind(name), **fields.get(name, {})}
        if name in lift and name not in tucked:
            item["lift"] = lift[name]
        if item["kind"] in HAIR:
            item["hang"] = hang.get(name, [0, 1])
            if pin and item["kind"] != "loose":
                item["pin"] = [max(pin[0], pin[1] - 120), pin[1]] if name == "under" and long_under else pin
        if name.startswith(("closed", "joy")) and name not in fields or name == "mouthOpen":
            item["hidden"] = True
        if name in ("lipLower", "lipUpper"):
            item["show"] = "closed"
        if len(name) == 2 and name[0] == "m" and name[1] in "AEIO":
            if any(v["id"] == name[1].lower() for v in visemes):
                item["show"] = name[1].lower()
            else:
                item["hidden"] = True
        if len(name) == 2 and name[0] == "t" and any(v["id"] == name[1].lower() for v in visemes):
            # The upper teeth of an open mouth, over the picture they were taken from.
            width, _, rgba = read(name)
            rows = [i // width for i in range(len(rgba) // 4) if rgba[4 * i + 3] > 128]
            item.update(show=name[1].lower(), teeth=[layer["box"][1] + rows[0], TEETH])
        if name == "face":
            item["skin"] = True
        if name == "chin":
            item["mask"] = {"layer": "neck", "cut": 0.5}
        if name.startswith("iris") and "white" + name[4:] in box:
            item["mask"] = {"layer": "white" + name[4:]}
        out.append(item)
    if painted:
        # Over the open and the shut eyes: the shut picture brings its own cheek and would cut the blush off.
        last = max(i for i, item in enumerate(out) if item.get("eye"))
        out[last + 1:last + 1] = painted
    if mesh is None:
        for item in out:
            if item["kind"] != "still":
                item["mesh"] = min(48, max(4, math.ceil(16 * max(item["box"][2:]) / a)))
    rig = {
        "format": FORMAT, "version": 1, "canvas": source["canvas"], "mesh": 48 if mesh is None else mesh,
        "limits": dict(zip(("yaw", "pitch", "tilt"), limits)),
        "depth": {"center": [(x0 + x1) / 2, (y0 + y1) / 2], "radius": [1.27 * a, 1.22 * b],
                  "height": 0.86 * a, "soft": 0.012,
                  "bumps": [{"center": [st["nose"][0], st["nose"][1]], "radius": [0.17 * a, 0.2 * b], "height": 0.17 * a},
                            {"center": [mx, my], "radius": [0.3 * a, 0.17 * b], "height": 0.05 * a},
                            {"center": [mx, y1 - 10], "radius": [0.42 * a, 0.2 * b], "height": 0.15 * a},
                            {"center": [ex, ey - 30], "radius": [0.6 * a, 0.22 * b], "height": 0.03 * a},
                            {"center": [ex, ey + 60], "radius": [0.75 * a, 0.42 * b], "height": 0.05 * a}]},
        "head": {"pivot": pivot, "shift": [0.09 * a, 0.05 * a]},
        "neck": neck,
        "back": {"top": hang.get("back", [ear[3] - 10])[0], "length": hang.get("back", [0, 260])[1],
                 "sink": 0.42, "band": 170, "hold": [0.4, 0.62],
                 "inner": [outer - 60 * along, face_side + 40 * along],
                 "relief": [pivot[0] - 40 * along, pivot[0] + 80 * along], "relief_gain": 0.2,
                 "swing": fields.get("back", fields.get("nape", {"swing": 1.0}))["swing"]},
        "face": face, "layers": out,
    }
    if tail:
        rig["back"]["tail"] = tail
    if visemes:
        rig["mouth"] = {"closed": list(m), "visemes": visemes,
                        "shapes": parallax_face.shapes(st, {v["id"].upper() for v in visemes})}
        rig["jaw"] = {"drop": 14, "top": my + 6, "band": 110, "center": mx, "width": 170,
                      "closed": m[3], "open": shapes["A"][3] if "A" in shapes else m[3] + 1}
    if visemes and "face" in box:
        fx, fy, fw, fh = box["face"]
        width, height, rgba = images.read_png((Path(folder) / next(
            layer["file"] for layer in layers if layer["id"] == "face")).read_bytes())

        def outline(y):
            row = math.floor(y - fy + 0.5)
            if not 0 <= row < height:
                return [fx - 1, fx]
            alpha = rgba[4 * row * width + 3:4 * (row + 1) * width:4]
            solid = [i for i, value in enumerate(alpha) if value > 128]
            return [fx + solid[0], fx + solid[-1]] if solid else [fx - 1, fx]

        wide = m[2] - m[0]

        def radius(v):
            return min(0.62 * wide, max(0.33 * wide, 1.35 * v))

        def fade(v):
            return min(45, max(12, 0.75 * v))

        top, low, mid = outline(m[1]), outline(m[3]), outline((m[1] + m[3]) / 2)
        start, step = st["nose"][1], (y1 + 6 - st["nose"][1]) / 9
        rows, last = [], None
        for j in range(10):
            edge = outline(start + j * step)
            if edge[0] < fx:
                edge = last or top
            rows.append(edge)
            last = edge
        rig["skin"] = {"follow": 0.5, "lift": 0.45, "narrow": 0.4, "core": 0.2,
                       "side": [radius(m[0] - top[0]), radius(m[0] - low[0]), radius(top[1] - m[2]), radius(low[1] - m[2])],
                       "reach": [max(16, 0.8 * (m[1] - st["nose"][1])), max(30, 0.9 * (y1 - m[3]))],
                       "outline": {"top": start, "step": step, "rows": rows, "inset": 2,
                                   "fade": [fade(m[0] - mid[0]), fade(mid[1] - m[2])]}}
    else:
        for item in out:
            item.pop("skin", None)
    return rig


SIDES = ("left", "top", "right", "bottom")


def _outlines(source: dict, folder: Path) -> dict[str, list]:
    """Outline of every layer in canvas pixels, as pixel centres."""
    result = {}
    for layer in source["layers"]:
        width, height, rgba = images.read_png((Path(folder) / layer["file"]).read_bytes())
        x, y = layer["box"][:2]
        if [width, height] != list(layer["box"][2:]):
            raise ValueError(f"Layer file {layer['id']} does not match its box")
        result[layer["id"]] = [(x + u + .5, y + v + .5) for u, v in images.outline(width, height, rgba)]
    return result


def _reach(rig: Rig, outlines: dict) -> tuple[list, list]:
    """Room left between the moving layers and each side of the canvas over the end poses.

    Returns the least room per side with the layer and pose it comes from, and the room at rest. A layer
    cut off by the canvas at rest is not asked to keep clear of that side.
    """
    width, height = rig.canvas
    ends = [(-limit, 0.0, limit) for limit in (rig.limits["yaw"], rig.limits["pitch"], rig.limits["tilt"])]
    poses = [dict(zip(("yaw", "pitch", "tilt"), v)) for v in itertools.product(*ends) if sum(map(bool, v)) != 2]
    room, still = [(math.inf, None, None)] * 4, [math.inf] * 4

    def sides(points):
        xs, ys = [x for x, _ in points], [y for _, y in points]
        return min(xs) - .5, min(ys) - .5, width - max(xs) - .5, height - max(ys) - .5
    for layer in rig.visible():
        points = outlines.get(layer["id"])  # none for a painted layer, which lies on another one
        if layer["kind"] == "still" or not points:
            continue
        rest = sides(points)
        still = [min(a, b) for a, b in zip(still, rest)]
        if layer["kind"] == "body":
            continue
        for pose in poses:
            moved = sides([rig.turn(layer, x, y, **pose) for x, y in points])
            for side in range(4):
                if rest[side] >= 1 and moved[side] < room[side][0]:
                    room[side] = (moved[side], layer["id"], pose)
    return room, still


def _moved_stats(stats: dict, scale: float, dx: float, dy: float) -> dict:
    """Face measurements of a figure drawn at another scale and place."""
    def x(v):
        return round(v * scale + dx, 2)

    def y(v):
        return round(v * scale + dy, 2)

    def box(b):
        return [x(b[0]), y(b[1]), x(b[2]), y(b[3])]
    change = {"head": box, "ear": box, "mouth": box, "nose": lambda p: [x(p[0]), y(p[1])], "dressTop": y,
              "mouths": lambda m: {key: box(b) for key, b in m.items()},
              "eyes": lambda eyes: [{**e, "cx": x(e["cx"]), "cy": y(e["cy"]), "r": round(e["r"] * scale, 2)} for e in eyes]}
    unknown = set(stats) - set(change)
    if unknown:
        raise ValueError(f"Do not know how to move the measurements {sorted(unknown)}")
    return {key: change[key](value) for key, value in stats.items()}


def fit(source: dict, folder: Path, *, margin: float | None = None, limits=(15.0, 10.0, 16.0)) -> dict:
    """Scale and shift that keep the figure inside the canvas in every end pose of the head.

    margin is the room to leave on each side, 2 % of the canvas width unless given. Hair sway comes on
    top of the poses measured here. The figure shrinks towards the side it stands closest to. Where the
    canvas cuts the artwork off at rest it stays on that edge, and no room is asked for there. The scale is
    1 when moving the figure is enough. Nothing is written; see refit.
    """
    size = source["canvas"]
    margin = .02 * size[0] if margin is None else margin
    if not 0 <= margin < min(size) / 4:
        raise ValueError("Invalid margin")
    outlines = _outlines(source, folder)

    def place(scale, shift):
        boxes = [dict(layer, box=[layer["box"][0] * scale + shift[0], layer["box"][1] * scale + shift[1],
                                  layer["box"][2] * scale, layer["box"][3] * scale]) for layer in source["layers"]]
        moved = {name: [(x * scale + shift[0], y * scale + shift[1]) for x, y in points]
                 for name, points in outlines.items()}
        # Only the head pose is measured, so the mouth pictures and the skin round them are left out.
        stats = _moved_stats(source["stats"], scale, *shift)
        rig = describe(dict(source, layers=boxes, stats=dict(stats, mouths={"M": stats["mouths"]["M"]})),
                       folder, limits=limits)
        return _reach(Rig(rig), moved)

    def solve(scale, shift, room):
        # Take the motion to grow with the figure. Constants in describe make that slightly wrong,
        # so the result is measured again.
        spans = [((room[axis][0] - shift[axis]) / scale, (size[axis] - room[axis + 2][0] - shift[axis]) / scale)
                 for axis in (0, 1)]
        most = [1.0]
        for axis, (low, high) in enumerate(spans):
            if cut[axis] and cut[axis + 2]:
                continue
            if cut[axis]:
                most.append((size[axis] - margin) / high)
            elif cut[axis + 2]:
                most.append((size[axis] - margin) / (size[axis] - low))
            else:
                most.append((size[axis] - 2 * margin) / (high - low))
        scale = 1.0 if min(most) >= 1 else math.floor(min(most) * 1000) / 1000
        result = []
        for axis, (low, high) in enumerate(spans):
            near, far = max(0.0, rest[axis]), max(0.0, rest[axis + 2])
            centre = size[axis] * (near / (near + far) if near + far else .5)
            if cut[axis] or cut[axis + 2]:
                result.append(size[axis] * (1 - scale) if cut[axis + 2] else 0.0)
            else:
                result.append(min(max(centre * (1 - scale), margin - low * scale), size[axis] - margin - high * scale))
        return scale, [float(round(v)) for v in result] if scale == 1 else result

    scale, shift = 1.0, [0.0, 0.0]
    first, rest = place(scale, shift)
    room, cut = first, [gap < 1 for gap in rest]

    def short():
        return [side for side in range(4) if not cut[side] and room[side][0] < margin - .5]
    for _ in range(6):
        if not short():
            break
        scale, shift = solve(scale, shift, room)
        room, _ = place(scale, shift)
    ends = [side for side, c in zip(SIDES, cut) if c]
    if short() or scale < 1 and any(cut[axis] and cut[axis + 2] for axis in (0, 1)):
        raise ValueError(f"No scale keeps {margin:g} px free: the artwork is cut off by the canvas at the "
                         f"{' and '.join(ends) or 'no side'}. Draw the figure smaller instead")

    def told(room):
        return {side: {"room": round(r[0], 1), "layer": r[1], "pose": r[2]} for side, r in zip(SIDES, room) if r[1]}
    return {"scale": scale, "shift": [round(v, 3) for v in shift], "margin": margin, "before": told(first),
            "after": told(room), "cut": ends}


def refit(runtime: Runtime, source: dict, folder: Path, output: Path, scale: float, shift) -> dict:
    """Write the layers and source.json with every layer but the backdrop scaled and shifted."""
    width, height = source["canvas"]
    still = {layer["id"] for layer in describe(source, folder)["layers"] if layer["kind"] == "still"}
    layers = []
    for layer in source["layers"]:
        data, box = (Path(folder) / layer["file"]).read_bytes(), layer["box"]
        if layer["id"] not in still and (scale != 1 or any(shift)):
            w, h, rgba = images.read_png(data)
            left, top = box[0] * scale + shift[0], box[1] * scale + shift[1]
            x0, y0 = max(0, math.floor(left) - 1), max(0, math.floor(top) - 1)
            x1, y1 = (min(limit, math.ceil(edge + side * scale) + 1)
                      for limit, edge, side in ((width, left, w), (height, top, h)))
            if x1 <= x0 or y1 <= y0:
                raise ValueError(f"Layer {layer['id']} leaves the canvas")
            data = images.png(x1 - x0, y1 - y0, runtime.resample(
                w, h, rgba, scale, left - x0, top - y0, x1 - x0, y1 - y0))
            box = [x0, y0, x1 - x0, y1 - y0]
        path = Path(output) / layer["file"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        layers.append(dict(layer, box=box))
    result = dict(source, layers=layers, stats=_moved_stats(source["stats"], scale, *shift))
    (Path(output) / "source.json").write_text(json.dumps(result))
    return result


def _numbers(text: str) -> list[int]:
    return [int(v) for v in text.split(",")]


def _empty(folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        raise SystemExit(f"{folder} is not empty")


def check(runtime: Runtime, converted: Converted, textures, **options) -> exposure.Exposure:
    """Look for artwork the rest pose hides at the ends and corners of the head axes, mouth closed."""
    hair = [layer["id"] for layer in converted.rig.visible() if layer["kind"] in HAIR or layer["id"] == "crown"]
    still = [layer["id"] for layer in converted.rig.visible() if layer["kind"] == "still"]
    return exposure.audit(runtime, converted.model, textures,
                          exposure.end_poses(converted.model, "yaw", "pitch", "tilt"),
                          **{"backdrop": still, "grained": hair, **options})


def _main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    sub = commands.add_parser("describe", help="stats and layer boxes to a rig description")
    sub.add_argument("source", type=Path)
    sub.add_argument("output", type=Path)
    sub.add_argument("--mesh", type=int, help="cells along each side of a moving layer; by the layer's size unless given")
    sub.add_argument("--limits", type=float, nargs=3, default=(15.0, 10.0, 16.0), metavar=("YAW", "PITCH", "TILT"))
    sub = commands.add_parser("convert", help="rig description to a model and optional renders")
    sub.add_argument("library", type=Path)
    sub.add_argument("rig", type=Path)
    sub.add_argument("output", type=Path, help="new or empty folder for rig.m2d, summary.json and renders")
    sub.add_argument("--plain", action="store_true",
                     help="write a version 2 model: single-axis stages and switched mouth pictures")
    sub.add_argument("--exact", action="store_true",
                     help="render each pose from a one-pose model holding the reference positions")
    sub.add_argument("--pose", action="append", default=[], metavar="NAME:YAW,PITCH,TILT[,VISEME]",
                     help="render NAME.png at this pose and record the vertex error")
    sub.add_argument("--check", action="store_true",
                     help="look for artwork the rest pose hides at every end pose; write exposure.json and a marked "
                          "picture of the worst pose of every kind, exit with 1 on a defect")
    sub.add_argument("--baseline", type=Path, metavar="JSON", help="exposure.json of an earlier version to compare with")
    sub = commands.add_parser("fit", help="shrink and shift the figure until the end poses stay inside the canvas")
    sub.add_argument("library", type=Path)
    sub.add_argument("source", type=Path, help="source.json, as for describe")
    sub.add_argument("output", type=Path, help="new or empty folder for the layers and source.json")
    sub.add_argument("--margin", type=float, help="px to keep free on each side, 2 %% of the width by default")
    sub.add_argument("--limits", type=float, nargs=3, default=(15.0, 10.0, 16.0), metavar=("YAW", "PITCH", "TILT"))
    sub.add_argument("--measure", action="store_true", help="print the room and the scale, write nothing")
    sub = commands.add_parser("compare", help="pixel statistics of renders against a reference picture")
    sub.add_argument("reference", type=Path, help="PNG holding one or more reference pictures")
    sub.add_argument("--cell", action="append", nargs=3, default=[], metavar=("X,Y", "RENDER", "DIFF"),
                     help="compare RENDER.png with the reference at X,Y; write reference, render and 4x difference")
    sub.add_argument("--ignore", type=_numbers, metavar="W,H", help="leave out this top-left corner of every cell")
    args = parser.parse_args()
    if args.command == "describe":
        source = json.loads(args.source.read_text())
        rig = describe(source, args.source.parent, limits=tuple(args.limits), mesh=args.mesh)
        args.output.write_text(json.dumps(rig, indent=1))
        return
    if args.command == "compare":
        wide, tall, sheet = images.read_png(args.reference.read_bytes())
        for at, render, diff in args.cell:
            left, top = _numbers(at)
            width, height, pixels = images.read_png(Path(render).read_bytes())
            if left < 0 or top < 0 or left + width > wide or top + height > tall:
                raise SystemExit(f"Cell {at} of {width}x{height} lies outside the {wide}x{tall} reference")
            rows = [sheet[4 * ((top + y) * wide + left):4 * ((top + y) * wide + left + width)] for y in range(height)]
            if args.ignore:
                across = min(args.ignore[0], width)
                for y in range(min(args.ignore[1], height)):
                    rows[y] = pixels[4 * y * width:4 * (y * width + across)] + rows[y][4 * across:]
            stats, peak = images.difference(width, height, b"".join(rows), pixels)
            heat = bytes(min(255, 4 * v) for v in peak)
            heat = b"".join(bytes((v, v, v, 255)) for v in heat)
            Path(diff).write_bytes(images.png(3 * width, height, b"".join(
                rows[y] + pixels[4 * y * width:4 * (y + 1) * width] + heat[4 * y * width:4 * (y + 1) * width]
                for y in range(height))))
            print(json.dumps(dict(stats, render=render)), flush=True)
        return
    if args.command == "fit":
        source, folder = json.loads(args.source.read_text()), args.source.parent
        result = fit(source, folder, margin=args.margin, limits=tuple(args.limits))
        if not args.measure:
            _empty(args.output)
            refit(Runtime(args.library), source, folder, args.output, result["scale"], result["shift"])
        print(json.dumps(result))
        return
    if args.baseline and not args.check:
        parser.error("--baseline needs --check")
    rig = Rig(json.loads(args.rig.read_text()))
    started = time.perf_counter()
    converted = convert(rig, plain=args.plain)
    seconds = time.perf_counter() - started
    runtime = Runtime(args.library)
    _empty(args.output)
    runtime.export(converted.model, args.output / "rig.m2d")
    data = (args.output / "rig.m2d").read_bytes()
    summary = dict(converted.summary, bytes=len(data), convert_seconds=round(seconds, 2), poses={})
    textures = converted.load(args.rig.parent) if args.pose or args.check else None
    for item in args.pose:
        name, _, values = item.partition(":")
        fields = values.split(",")
        yaw, pitch, tilt = (float(v) for v in fields[:3])
        viseme = fields[3] if len(fields) > 3 else None
        pose = {"yaw": yaw, "pitch": pitch, "tilt": tilt, "say": {viseme: 1.0} if viseme else None}
        one = baked(converted, pose) if args.exact else data
        started = time.perf_counter()
        info, pixels = runtime.preview_layered(
            one, {"t": 1} if args.exact else converted.parameters(yaw, pitch, tilt, viseme), textures)
        seconds = time.perf_counter() - started
        (args.output / f"{name}.png").write_bytes(images.png(*rig.canvas, pixels))
        summary["poses"][name] = dict(geometry_error(converted, info, pose), render_seconds=round(seconds, 3),
                                      model_bytes=len(one))
        print(name, summary["poses"][name]["max"], flush=True)
    (args.output / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({k: summary[k] for k in ("deformers", "parts", "vertices", "bytes")}))
    if args.check:
        found = check(runtime, converted, textures)
        report = found.report()
        if args.baseline:
            report["worse"] = exposure.compare(json.loads(args.baseline.read_text()), report)
        for index in found.worst():
            _, pixels = runtime.preview_layered(data, found.poses[index], textures)
            name = "exposure_{yaw:g}_{pitch:g}_{tilt:g}.png".format(**found.poses[index])
            (args.output / name).write_bytes(images.png(*rig.canvas, found.overlay(index, pixels)))
        (args.output / "exposure.json").write_text(json.dumps(report, indent=1))
        for issue in found.issues + [dict(item, level="worse") for item in report.get("worse", ())]:
            print(json.dumps(issue), flush=True)
        if any(issue["level"] == "defect" for issue in found.issues):
            raise SystemExit(1)


if __name__ == "__main__":
    _main()
