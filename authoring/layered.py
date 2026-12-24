"""General-purpose multi-layer rigging, secondary motion, and independent scene export."""

from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import groupby
import math
from pathlib import Path
import tempfile
from typing import Callable

from . import artwork, images
from .hierarchy import mesh
from .materials import Material, material, simulate
from .model import Binding, Deformer, Model, Number, Point, Runtime, Sample


def smoothstep(t: float) -> float:
    t = min(1.0, max(0.0, float(t)))
    return t * t * (3.0 - 2.0 * t)


def grid_deformer(name: str, axis: str, parent: str | None,
                  rect: tuple[Number, Number, Number, Number],
                  field: Callable[[float, float], Point],
                  *, signed: bool = True, cols: int = 13, rows: int = 15) -> Deformer:
    """Build a Morph2D v2 grid deformer from a continuous canvas-space displacement field."""
    x, y, w, h = rect
    if w <= 0 or h <= 0 or not (2 <= cols <= 32 and 2 <= rows <= 32):
        raise ValueError("Invalid grid deformer bounds or resolution")
    points = [field(x + w * i / (cols - 1), y + h * j / (rows - 1))
              for j in range(rows) for i in range(cols)]
    keys = (-1, 1) if signed else (0, 1)
    samples = [
        Sample(k, 0, (0, 0), [(round(k * u, 5), round(k * v, 5)) for u, v in points])
        for k in keys
    ]
    return Deformer(name, parent, axis, samples, (cols, rows, x, y, w, h))


def translation_deformer(name: str, axis: str, parent: str | None,
                         canvas: tuple[int, int], delta: Point, *, signed: bool = True) -> Deformer:
    """Uniform translation deformer across the canvas."""
    dx, dy = delta
    return grid_deformer(name, axis, parent, (0, 0, canvas[0], canvas[1]),
                         lambda _x, _y: (dx, dy), signed=signed, cols=2, rows=2)


def rotation_deformer(name: str, axis: str, parent: str | None,
                      pivot: Point, degrees: float, *, signed: bool = True) -> Deformer:
    """Pure hierarchical rotation deformer around a canvas pivot."""
    if not (-180.0 <= degrees <= 180.0) or not all(math.isfinite(v) for v in (*pivot, degrees)):
        raise ValueError("Invalid rotation deformer parameters")
    keys = (-1, 0, 1) if signed else (0, 1)
    samples = [Sample(k, round(k * degrees, 5), pivot) for k in keys]
    return Deformer(name, parent, axis, samples)


def squash_deformer(name: str, axis: str, parent: str | None, canvas: tuple[int, int],
                    pivot: Point, scale_x: float, scale_y: float,
                    *, falloff_height: float | None = None, signed: bool = True,
                    cols: int = 13, rows: int = 15) -> Deformer:
    """Squash-and-stretch deformer anchored at pivot=(px, py)."""
    px, py = pivot
    span = float(falloff_height if falloff_height is not None else max(1, canvas[1]))
    if span <= 0:
        raise ValueError("Expected positive falloff_height")

    def field(x: float, y: float) -> Point:
        rise = py - y
        weight = smoothstep(rise / span) if rise > 0 else 0.0
        return (scale_x * (x - px), scale_y * rise * weight)

    return grid_deformer(name, axis, parent, (0, 0, canvas[0], canvas[1]),
                         field, signed=signed, cols=cols, rows=rows)


@dataclass(frozen=True)
class AnchoredSway:
    """Declarative directional bend/sway deformer for any orientation (hair, cloth, tail, rim)."""
    anchor: Point
    direction: Point
    length: float
    tip: Point
    middle: Point | None = None
    width_falloff: float | None = None
    material: str | Material = "cotton"
    limits: tuple[float, float, float, float] = (-1.0, 1.0, -1.0, 1.0)
    cols: int = 13
    rows: int = 15

    def __post_init__(self):
        material(self.material)
        mag = math.hypot(*self.direction)
        if mag <= 1e-9 or not math.isfinite(mag) or self.length <= 0 or not math.isfinite(self.length):
            raise ValueError("AnchoredSway requires a non-zero direction and positive length")
        if not all(math.isfinite(v) for v in (*self.anchor, *self.tip)):
            raise ValueError("AnchoredSway anchor and tip must be finite")
        if self.middle is not None and not all(math.isfinite(v) for v in self.middle):
            raise ValueError("AnchoredSway middle must be finite")
        if self.width_falloff is not None and (self.width_falloff <= 0 or not math.isfinite(self.width_falloff)):
            raise ValueError("AnchoredSway width_falloff must be positive")
        if len(self.limits) != 4 or not all(-1.0 <= a <= 0.0 <= b <= 1.0
                                            for a, b in zip(self.limits[::2], self.limits[1::2])):
            raise ValueError("Invalid AnchoredSway limits")

    def field(self, mode: str = "tip") -> Callable[[float, float], Point]:
        ax, ay = self.anchor
        mag = math.hypot(*self.direction)
        ux, uy = self.direction[0] / mag, self.direction[1] / mag
        delta = self.middle if mode == "mid" else self.tip
        if delta is None:
            raise ValueError("Middle displacement is not configured")
        tx, ty = delta
        length = self.length
        wf = self.width_falloff

        def evaluate(x: float, y: float) -> Point:
            rx, ry = x - ax, y - ay
            along = (rx * ux + ry * uy) / length
            if along <= 0.0:
                return (0.0, 0.0)
            f = min(1.0, along)
            gain = (math.sin(math.pi * f) ** 1.5) if mode == "mid" else smoothstep(f ** 1.25)
            if wf is not None:
                perp = abs(-rx * uy + ry * ux)
                gain *= 1.0 - smoothstep(perp / wf)
            return (tx * gain, ty * gain)

        return evaluate


@dataclass(frozen=True)
class RootControl:
    """One root/body deformer and its driving axis."""
    axis: str
    deformer: Deformer
    minimum: float = -1.0
    initial: float = 0.0
    maximum: float = 1.0
    mode: str = "clamp"

    def __post_init__(self):
        if self.deformer.axis != self.axis:
            raise ValueError(f"RootControl axis {self.axis!r} does not match deformer axis {self.deformer.axis!r}")
        if not (self.minimum <= self.initial <= self.maximum and self.minimum < self.maximum):
            raise ValueError("Invalid RootControl axis range")
        if self.mode not in ("clamp", "wrap"):
            raise ValueError("Invalid RootControl axis mode")
        if self.mode == "wrap" and self.initial == self.maximum:
            raise ValueError("Periodic defaults must be below maximum")

    def compile(self) -> Deformer:
        if self.mode != "wrap":
            return self.deformer
        kept = []
        # A deformer keyed on a second axis holds one curve per second-axis key.
        for _, row in groupby(self.deformer.samples, key=lambda sample: sample.second):
            keys = list(row)
            if keys[-1].value == self.maximum:
                # A closed curve can include a duplicate endpoint in authoring only.
                a, b = keys[0], keys.pop()
                if (not keys or a.value != self.minimum or a.pivot != b.pivot
                        or a.offsets != b.offsets or (a.degrees - b.degrees) % 360):
                    raise ValueError("Periodic endpoint must match the first sample")
            kept += keys
        return replace(self.deformer, samples=kept)


@dataclass(frozen=True)
class LayerSpec:
    """One external RGBA8 layer in a LayeredRig."""
    id: str
    rgba: bytes
    label: str = ""
    parent: str | None = None
    sway: AnchoredSway | None = None
    field: Callable[[float, float], Point] | None = None
    axis: str | None = None
    opacity: float = 1.0
    order: int | None = None
    padding: int = 3
    cell_size: float = 24.0
    grid_size: tuple[int, int] = (13, 15)
    contour: bool = False

    def __post_init__(self):
        if not self.id:
            raise ValueError("LayerSpec id must be non-empty")
        if not isinstance(self.rgba, bytes):
            raise TypeError("LayerSpec rgba must be immutable bytes")
        if self.sway is not None and self.field is not None:
            raise ValueError(f"Layer {self.id!r} cannot specify both sway and field")
        if not 0.0 <= self.opacity <= 1.0:
            raise ValueError("Invalid layer opacity")
        if self.padding < 0 or self.cell_size <= 0:
            raise ValueError("Invalid layer padding or cell_size")


class LayeredRenderer:
    """Bound C++ layered renderer compatible with inspect_pose.inspect and quality.audit."""

    def __init__(self, runtime: Runtime, canvas: tuple[int, int],
                 textures: tuple[tuple[int, int, bytes], ...], *, pixel_art: bool = False):
        self._runtime = runtime
        self.canvas = canvas
        self.textures = textures
        self.pixel_art = pixel_art

    def preview_many(self, data: bytes, parameters: dict[str, Number]) -> tuple[dict, bytes]:
        return self._runtime.preview_layered(data, parameters, self.textures, pixel_art=self.pixel_art)


def _trim_mesh(part, rgba, width, height, padding):
    """Keep occupied grid cells and a sampling margin around the alpha silhouette."""
    alpha = rgba[3::4]
    margin = max(1, padding)
    kept = []
    for i in range(0, len(part.triangles), 2):
        a, _, c = part.triangles[i]
        x, y = part.vertices[a][:2]
        right, bottom = part.vertices[c][:2]
        left = max(0, math.floor(x) - margin)
        end = min(width, math.ceil(right) + margin)
        rows = range(max(0, math.floor(y) - margin), min(height, math.ceil(bottom) + margin))
        if any(any(alpha[r*width+left:r*width+end]) for r in rows):
            kept.extend(part.triangles[i:i+2])
    used = sorted({v for triangle in kept for v in triangle})
    mapping = {old: new for new, old in enumerate(used)}
    part.vertices = [part.vertices[i] for i in used]
    part.triangles = [tuple(mapping[i] for i in tri) for tri in kept]


def _linspace(a: float, b: float, steps: int) -> list[float]:
    return [a + (b - a) * i / steps for i in range(steps + 1)]


@dataclass(frozen=True)
class LayeredRig:
    """General-purpose multi-layer 2D rig with external RGBA8 textures and C++ secondary physics."""
    canvas: tuple[int, int]
    layers: tuple[LayerSpec, ...]
    roots: tuple[RootControl, ...] = ()
    pixel_art: bool = False

    def __post_init__(self):
        if len(self.canvas) != 2 or any(type(n) is not int or not 1 <= n <= 2048 for n in self.canvas):
            raise ValueError("Canvas dimensions must be integers in 1..2048")
        if not self.layers:
            raise ValueError("LayeredRig requires at least one layer")
        expected = self.canvas[0] * self.canvas[1] * 4
        seen = set()
        for layer in self.layers:
            if layer.id in seen:
                raise ValueError(f"Duplicate layer id {layer.id!r}")
            seen.add(layer.id)
            if len(layer.rgba) != expected:
                raise ValueError(f"Layer {layer.id!r} RGBA length does not match canvas")

    def _axis_specs(self) -> list[tuple[str, float, float, float, str]]:
        specs: list[tuple[str, float, float, float, str]] = []
        seen: set[str] = set()

        def add(axis: str, lo: float, init: float, hi: float, mode: str = "clamp"):
            if axis in seen:
                return
            seen.add(axis)
            specs.append((axis, lo, init, hi, mode))

        for root in self.roots:
            add(root.axis, root.minimum, root.initial, root.maximum, root.mode)
        for layer in self.layers:
            if layer.sway is not None:
                if layer.sway.middle is not None:
                    add(f"{layer.id}_mid", -1.0, 0.0, 1.0, "clamp")
                    add(f"{layer.id}_tip", -1.0, 0.0, 1.0, "clamp")
                else:
                    add(layer.id, -1.0, 0.0, 1.0, "clamp")
            elif layer.field is not None:
                add(layer.axis or layer.id, -1.0, 0.0, 1.0, "clamp")
        if not specs:
            add("idle", -1.0, 0.0, 1.0, "clamp")
        return specs

    def model(self) -> Model:
        """Compile all layers, meshes, root controls, and sway deformers into a Morph2D v2 Model."""
        w, h = self.canvas
        axes = self._axis_specs()
        if len(axes) > 32:
            raise ValueError(f"LayeredRig uses {len(axes)} axes, exceeding v2 limit of 32")
        # The mandatory primary parameter in v2 is always clamped.
        if axes[0][-1] == "wrap":
            index = next((i for i, spec in enumerate(axes) if spec[-1] == "clamp"), None)
            if index is None:
                if len(axes) == 32:
                    raise ValueError("v2 needs space for one clamped parameter")
                names = {spec[0] for spec in axes}
                name = next(f"idle{i}" for i in range(33) if f"idle{i}" not in names)
                axes.insert(0, (name, -1, 0, 1, "clamp"))
            else:
                axes.insert(0, axes.pop(index))
        first = axes[0]
        extra_axes = axes[1:]
        textures = {layer.id: [["00000000"]] for layer in self.layers}
        deformers: list[Deformer] = [root.compile() for root in self.roots]
        default_parent = self.roots[-1].deformer.id if self.roots else None
        parts = []
        bindings = []

        for idx, layer in enumerate(self.layers):
            bbox = images.bounds(w, h, layer.rgba)
            if bbox is None:
                raise ValueError(f"Layer {layer.id!r} is completely transparent")
            bx, by, bw, bh = bbox
            left = max(0, bx - layer.padding)
            top = max(0, by - layer.padding)
            right = min(w, bx + bw + layer.padding)
            bottom = min(h, by + bh + layer.padding)
            if right <= left:
                right = min(w, left + 1)
            if bottom <= top:
                bottom = min(h, top + 1)
            nc = max(6, math.ceil((right - left) / layer.cell_size))
            nr = max(6, math.ceil((bottom - top) / layer.cell_size))
            part = mesh(layer.id, layer.id, _linspace(left, right, nc), _linspace(top, bottom, nr))
            part.vertices = [(px, py, round(px / w, 9), round(py / h, 9)) for px, py, _, _ in part.vertices]
            if layer.contour:
                _trim_mesh(part, layer.rgba, w, h, layer.padding)
            parts.append(part)

            parent_id = default_parent if layer.parent is None else layer.parent
            rect = (left, top, right - left, bottom - top)
            node_id = parent_id
            if layer.sway is not None:
                sway = layer.sway
                if sway.middle is not None:
                    mid_id = f"{layer.id}_mid"
                    tip_id = f"{layer.id}_tip"
                    deformers.append(grid_deformer(
                        mid_id, mid_id, parent_id, rect, sway.field("mid"),
                        signed=True, cols=sway.cols, rows=sway.rows,
                    ))
                    deformers.append(grid_deformer(
                        tip_id, tip_id, mid_id, rect, sway.field("tip"),
                        signed=True, cols=sway.cols, rows=sway.rows,
                    ))
                    node_id = tip_id
                else:
                    deformers.append(grid_deformer(
                        layer.id, layer.id, parent_id, rect, sway.field("tip"),
                        signed=True, cols=sway.cols, rows=sway.rows,
                    ))
                    node_id = layer.id
            elif layer.field is not None:
                axis_id = layer.axis or layer.id
                cols, rows = layer.grid_size
                deformers.append(grid_deformer(
                    f"{layer.id}_field", axis_id, parent_id, rect, layer.field,
                    signed=True, cols=cols, rows=rows,
                ))
                node_id = f"{layer.id}_field"

            bindings.append(Binding(
                layer.id, node_id, opacity=layer.opacity,
                order=idx if layer.order is None else layer.order,
            ))

        if len(deformers) > 64:
            raise ValueError(f"LayeredRig uses {len(deformers)} deformers, exceeding v2 limit of 64")
        return Model(self.canvas, (first[0], first[1], first[2], first[3]),
                     textures, parts, extra_axes, deformers, bindings)

    def bind(self, runtime: Runtime, model: Model) -> LayeredRenderer:
        """Bind external layer textures to the C++ layered renderer."""
        if model.canvas != self.canvas or list(model.textures.keys()) != [l.id for l in self.layers]:
            raise ValueError("Model texture layout does not match LayeredRig")
        w, h = self.canvas
        textures = tuple((w, h, layer.rgba) for layer in self.layers)
        return LayeredRenderer(runtime, self.canvas, textures, pixel_art=self.pixel_art)

    def verify_rest(self, runtime: Runtime, model: Model,
                    reference_rgba: bytes | None = None) -> dict:
        """Render the rest pose in C++ and compare pixel-by-pixel against the reference composite."""
        renderer = self.bind(runtime, model)
        _, rendered = renderer.preview_many(model.encode(), {})
        ref = self._document().composite() if reference_rgba is None else reference_rgba
        return images.compare_rgba(ref, rendered)

    def bake_secondary(self, runtime: Runtime, duration: float, *, hz: int = 30,
                       root_curves: dict[str, Callable[[float], float]] | None = None,
                       acceleration_axis: str | None = None,
                       acceleration_scale: float = 1.0,
                       wind: float | Callable[[float], float] = 0.0,
                       impulse: Callable[[float], float] | None = None,
                       envelope: Callable[[float], float] | None = None,
                       loop: bool = False) -> list[dict[str, float]]:
        """Evaluate root curves and drive AnchoredSway layers via C++ morph2d::Chain at 120 Hz.

        The second difference of acceleration_axis per tick, times acceleration_scale, is the
        acceleration of the root. The layers lag behind it: with a positive scale a tip that points
        the way the axis moves trails at the start and swings on after a stop. Use a negative scale
        for a tip that points the other way. impulse is added to this acceleration; wind pushes
        towards the tip.
        """
        if not (0.0 < duration <= 120.0) or hz <= 0 or 120 % hz != 0:
            raise ValueError("Duration must be in (0, 120] and hz must divide 120")
        samples = round(duration * hz) + 1
        if samples < 2 or abs((samples - 1) / hz - duration) > 1e-6:
            raise ValueError("Duration must align with hz")
        step = 120 // hz
        sim_steps = (samples - 1) * step
        curves = dict(root_curves or {})
        periodic = {root.axis for root in self.roots if root.mode == "wrap"}
        if set(curves) - {axis[0] for axis in self._axis_specs()}:
            raise ValueError("Unknown root curve")
        wind_fn = wind if callable(wind) else (lambda _t, w=float(wind): w)
        env_fn = envelope if envelope is not None else (lambda _t: 1.0)
        imp_fn = impulse if impulse is not None else (lambda _t: 0.0)
        accel_fn = curves.get(acceleration_axis) if acceleration_axis else None

        # Pre-roll whole cycles for at least four seconds within the bridge budget.
        warmup = sim_steps * math.ceil(480 / sim_steps) if loop else 0
        total_ticks = warmup + sim_steps + 1
        h = 1.0 / 120.0
        forcing_table = []
        for idx in range(total_ticks):
            t = ((idx - warmup) % sim_steps) / 120.0 if loop else (idx / 120.0)
            accel = imp_fn(t)
            if accel_fn is not None:
                tp = (t + h) % duration if loop else (t + h)
                tm = (t - h) % duration if loop else max(0.0, t - h)
                accel += (accel_fn(tp) - 2.0 * accel_fn(t) + accel_fn(tm)) * acceleration_scale
            accel = max(-96.0, min(96.0, accel))
            forcing_table.append((float(wind_fn(t)), float(accel)))

        sway_responses: dict[str, list[tuple[float, float]]] = {}
        for layer in self.layers:
            if layer.sway is None:
                continue
            lim = layer.sway.limits
            ticks = [(w_val, a_val, lim[0], lim[1], lim[2], lim[3]) for w_val, a_val in forcing_table]
            sim_out = simulate(runtime, layer.sway.material, ticks)
            response = sim_out[warmup:]
            if loop:
                # Crossfade corresponding phases of consecutive cycles. Both
                # ends meet at the same simulated tick, including its velocity.
                for j in range(sim_steps + 1):
                    weight = smoothstep(j / sim_steps)
                    previous = sim_out[warmup - sim_steps + j]
                    response[j] = tuple((1-weight)*a + weight*b
                                        for a, b in zip(response[j], previous))
            sway_responses[layer.id] = response

        axis_specs = {a[0]: (a[1], a[2], a[3]) for a in self._axis_specs()}
        frames: list[dict[str, float]] = []
        for i in range(samples):
            t = i / hz
            env = float(env_fn(t))
            frame: dict[str, float] = {name: init for name, (_lo, init, _hi) in axis_specs.items()}
            for name, fn in curves.items():
                lo, _init, hi = axis_specs[name]
                value = float(fn(t))
                if not math.isfinite(value):
                    raise ValueError("Non-finite root curve")
                frame[name] = lo + (value-lo) % (hi-lo) if name in periodic else max(lo, min(hi, value))
            for layer in self.layers:
                if layer.sway is None:
                    continue
                mid_v, tip_v = sway_responses[layer.id][i * step]
                if layer.sway.middle is not None:
                    frame[f"{layer.id}_mid"] = max(-1.0, min(1.0, mid_v * env))
                    frame[f"{layer.id}_tip"] = max(-1.0, min(1.0, tip_v * env))
                else:
                    frame[layer.id] = max(-1.0, min(1.0, tip_v * env))
            frames.append(frame)

        if loop and len(frames) >= 2:
            if any(abs(value - frames[0][key]) > 1e-8 for key, value in frames[-1].items()):
                raise ValueError("Loop root curves and envelope must close")
            frames[-1] = dict(frames[0])
        return frames

    def scene_text(self, model: Model, frames: list[dict[str, float]] | tuple[dict[str, float], ...],
                   hz: int, *, loop: bool = False) -> bytes:
        """Serialize a general-purpose Morph2D scene 1 clip file for C++ SceneClip::load."""
        if not (1 <= hz <= 120) or not (2 <= len(frames) <= 120 * hz + 1):
            raise ValueError("Invalid frame rate or frame count")
        axes = [(*model.parameter, "clamp"), *model.axes]
        valid_names = {a[0] for a in axes}
        for frame in frames:
            unknown = set(frame) - valid_names
            if unknown:
                raise ValueError(f"Unknown axis in frame: {sorted(unknown)}")
        w, h = model.canvas
        lines = [f"scene 1 {w} {h} {hz} {len(frames)} {int(self.pixel_art)} {int(loop)}"]
        for name, lo, default, hi, _mode in axes:
            vals = []
            for frame in frames:
                v = float(frame.get(name, default))
                if not math.isfinite(v) or not lo <= v <= hi:
                    raise ValueError(f"Axis {name!r} value {v} outside [{lo}, {hi}]")
                vals.append(v)
            if loop and vals[0] != vals[-1]:
                raise ValueError(f"Looping clip axis {name!r} endpoints must match ({vals[0]} != {vals[-1]})")
            lines.append(name + " " + " ".join(repr(v) for v in vals))
        data = ("\n".join(lines) + "\n").encode("ascii")
        if len(data) > 8 * 1024 * 1024:
            raise ValueError("Scene clip exceeds 8 MiB limit")
        return data

    def export_scene(self, runtime: Runtime, directory: Path | str, model: Model,
                     frames: list[dict[str, float]] | tuple[dict[str, float], ...],
                     hz: int, *, loop: bool = False) -> Path:
        """Validate and atomically export a standalone morph2d_scene asset directory."""
        target = Path(directory)
        if target.exists():
            raise FileExistsError(f"Refusing to overwrite existing scene directory {target}")
        clip_bytes = self.scene_text(model, frames, hz, loop=loop)
        encoded = model.encode()
        renderer = self.bind(runtime, model)
        renderer.preview_many(encoded, frames[0])
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            stage = Path(tmp) / "scene"
            stage.mkdir()
            (stage / "rig.m2d").write_bytes(encoded)
            (stage / "scene.txt").write_bytes(clip_bytes)
            for layer in self.layers:
                (stage / f"{layer.id}.rgba").write_bytes(layer.rgba)
            stage.replace(target)
        return target

    def _document(self) -> artwork.ArtworkDocument:
        w, h = self.canvas
        ordered = sorted(enumerate(self.layers),
                         key=lambda pair: pair[0] if pair[1].order is None else pair[1].order)
        return artwork.ArtworkDocument(w, h, tuple(
            artwork.ArtworkLayer(layer.label or layer.id, 0, 0, w, h, layer.rgba, layer.opacity)
            for _, layer in ordered
        ))

    def export_ora(self, path: Path | str, *, title: str = "Morph2D") -> Path:
        """Export editable layers in runtime draw order."""
        return artwork.write_ora(path, *self.canvas, self._document().layers, title=title)
