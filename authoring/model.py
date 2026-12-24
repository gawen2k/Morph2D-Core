"""Model authoring API. All model validation, evaluation and drawing run in C++."""

import ctypes as ct
import json
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

Number = int | float
Point = tuple[Number, Number]
# Versions 1 and 2 stop here; version 3 allows 256 deformers and 32 MiB.
LEGACY_DEFORMERS = 64
LEGACY_BYTES = 8 * 1024 * 1024
MAX_DEFORMERS = 256
MAX_BYTES = 32 * 1024 * 1024


@dataclass(frozen=True)
class Usage:
    joint: str
    start: Number
    end: Number
    motions: list[str]


@dataclass
class Part:
    id: str
    texture: str
    vertices: list[tuple[Number, Number, Number, Number]]
    triangles: list[tuple[int, int, int]]
    keys: list[tuple[Number, list[Point]]]
    # Canvas-space metadata belongs to the authoring source only.
    pivot: Point | None = None
    usages: list[Usage] = field(default_factory=list)


@dataclass
class Sample:
    value: Number
    degrees: Number
    pivot: Point
    offsets: list[Point] = field(default_factory=list)
    # Key on the deformer's second axis. Samples run row by row: every first-axis key for one second key.
    second: Number | None = None


@dataclass
class Deformer:
    id: str
    parent: str | None
    axis: str
    samples: list[Sample]
    # Columns, rows, left, top, width, height in the undeformed canvas.
    grid: tuple[int, int, Number, Number, Number, Number] | None = None
    second: str | None = None


@dataclass
class Binding:
    part: str
    deformer: str | None = None
    mask: str | None = None
    opacity: Number = 1
    order: int | None = None
    axis: str | None = None
    switches: list[tuple[Number, str, int]] = field(default_factory=list)
    # Opacity keys (value, opacity) on their own axis multiply the constant opacity.
    fade_axis: str | None = None
    fades: list[tuple[Number, Number]] = field(default_factory=list)


@dataclass
class Model:
    canvas: tuple[int, int]
    parameter: tuple[str, Number, Number, Number]
    textures: dict[str, list[list[str]]]
    parts: list[Part]
    axes: list[tuple[str, Number, Number, Number, str]] = field(default_factory=list)
    deformers: list[Deformer] = field(default_factory=list)
    bindings: list[Binding] = field(default_factory=list)

    def encode(self) -> bytes:
        """Write the lowest version that can hold the model, so earlier files stay byte-identical."""
        if (len(self.deformers) > LEGACY_DEFORMERS or any(node.second is not None for node in self.deformers)
                or any(b.fade_axis is not None or b.fades for b in self.bindings)):
            return self._encode(3)
        data = self._encode(2 if self.axes or self.deformers or self.bindings else 1)
        return self._encode(3) if len(data) > LEGACY_BYTES else data

    def _encode(self, version: int) -> bytes:
        def identifier(name):
            if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name):
                raise ValueError(f"Invalid identifier {name!r}")
            return name

        def numbers(values, count):
            if len(values) != count or any(type(v) not in (int, float) for v in values):
                raise ValueError(f"Expected {count} numbers")
            return " ".join(map(str, values))

        name, *limits = self.parameter
        lines = ["morph2d 1", f"canvas {numbers(self.canvas, 2)}",
                 f"parameter {identifier(name)} {numbers(limits, 3)}", f"textures {len(self.textures)}"]
        for name, rows in self.textures.items():
            if not rows or not rows[0] or any(len(row) != len(rows[0]) for row in rows):
                raise ValueError(f"Expected rectangular texture {name}")
            lines.append(f"texture {identifier(name)} {len(rows[0])} {len(rows)}")
            for row in rows:
                if not all(re.fullmatch("[0-9a-fA-F]{8}", color) for color in row):
                    raise ValueError(f"Expected RRGGBBAA in {name}")
                lines.append(" ".join(row))
        lines.append(f"parts {len(self.parts)}")
        for part in self.parts:
            lines.append(f"part {identifier(part.id)} {identifier(part.texture)}")
            lines.append(f"vertices {len(part.vertices)}")
            lines.extend(numbers(v, 4) for v in part.vertices)
            lines.append(f"triangles {len(part.triangles)}")
            lines.extend(numbers(t, 3) for t in part.triangles)
            lines.append(f"keys {len(part.keys)}")
            for key, offsets in part.keys:
                if len(offsets) != len(part.vertices):
                    raise ValueError(f"Expected one offset per vertex in {part.id}")
                lines.append("key " + numbers([key], 1) + "  " +
                             "  ".join(numbers(point, 2) for point in offsets))
        if version > 1:
            lines[0] = f"morph2d {version}"
            lines.append(f"axes {len(self.axes)}")
            for axis, lo, default, hi, mode in self.axes:
                if mode not in ("clamp", "wrap"):
                    raise ValueError(f"Unknown axis mode {mode}")
                lines.append(f"axis {identifier(axis)} {numbers((lo, default, hi), 3)} {mode}")
            lines.append(f"deformers {len(self.deformers)}")
            for node in self.deformers:
                parent = "." if node.parent is None else identifier(node.parent)
                grid = "0 0" if node.grid is None else numbers(node.grid, 6)
                count = 0 if node.grid is None else node.grid[0] * node.grid[1]
                if node.grid is not None and (node.grid[0] < 2 or node.grid[1] < 2):
                    raise ValueError("Expected at least 2 by 2 control points")
                axis, counts = identifier(node.axis), str(len(node.samples))
                if any((node.second is None) != (sample.second is None) for sample in node.samples):
                    raise ValueError(f"Expected a second key on every sample of {node.id} or on none")
                if version > 2:
                    axis += " ." if node.second is None else f" {identifier(node.second)}"
                if node.second is not None:
                    rows = 1 + sum(a.second != b.second for a, b in zip(node.samples, node.samples[1:]))
                    if not node.samples or len(node.samples) % rows:
                        raise ValueError(f"Expected the same first-axis keys in every row of {node.id}")
                    counts = f"{len(node.samples) // rows} {rows}"
                lines.append(f"deformer {identifier(node.id)} {parent} {axis} {grid} {counts}")
                for sample in node.samples:
                    if len(sample.offsets) != count:
                        raise ValueError(f"Expected {count} grid offsets in {node.id}")
                    keys = (sample.value,) if sample.second is None else (sample.value, sample.second)
                    fields = [numbers((*keys, sample.degrees), len(keys) + 1), numbers(sample.pivot, 2)]
                    fields.extend(numbers(point, 2) for point in sample.offsets)
                    lines.append("sample " + " ".join(fields))
            lines.append(f"bindings {len(self.bindings)}")
            order = {p.id: i for i, p in enumerate(self.parts)}
            for b in self.bindings:
                node = "." if b.deformer is None else identifier(b.deformer)
                mask = "." if b.mask is None else identifier(b.mask)
                axis = self.parameter[0] if b.axis is None else b.axis
                props = numbers((b.opacity, order.get(b.part, 0) if b.order is None else b.order), 2)
                if (b.fade_axis is None) != (not b.fades):
                    raise ValueError(f"Expected a fade axis together with fade keys in {b.part}")
                fade = "" if version < 3 else f" {identifier(b.fade_axis)} {len(b.fades)}" if b.fades else " . 0"
                lines.append(f"bind {identifier(b.part)} {node} {mask} {props} "
                             f"{identifier(axis)} {len(b.switches)}{fade}")
                for value, texture, layer in b.switches:
                    lines.append(f"switch {numbers([value], 1)} {identifier(texture)} {numbers([layer], 1)}")
                lines.extend(f"fade {numbers(key, 2)}" for key in b.fades)
        return ("\n".join(lines) + "\n").encode("ascii")


class ModelError(ValueError):
    def __init__(self, diagnostic):
        self.diagnostic = diagnostic
        super().__init__(diagnostic)


class _LayeredBuffer(ct.Structure):
    _fields_ = [("data", ct.c_char_p), ("size", ct.c_size_t),
                ("width", ct.c_int), ("height", ct.c_int)]


class Runtime:
    _receive = ct.CFUNCTYPE(None, ct.c_char_p, ct.c_void_p, ct.c_size_t)

    def __init__(self, library: Path):
        self._lib = ct.CDLL(str(library.resolve()))
        self._preview = self._lib.morph2d_preview_many
        self._preview.argtypes = [ct.c_char_p, ct.c_size_t, ct.POINTER(ct.c_char_p),
                                   ct.POINTER(ct.c_double), ct.c_size_t, self._receive]
        self._preview.restype = ct.c_int

    def preview(self, data: bytes, parameter: str, value: Number) -> tuple[dict, bytes]:
        return self.preview_many(data, {parameter: value})

    def preview_many(self, data: bytes, parameters: dict[str, Number]) -> tuple[dict, bytes]:
        return self._run_preview(self._preview, data, parameters)

    def preview_layered(self, data: bytes, parameters: dict[str, Number],
                        textures: list[tuple[int, int, bytes]] | tuple[tuple[int, int, bytes], ...],
                        *, pixel_art: bool = False) -> tuple[dict, bytes]:
        """Preview any model with caller-supplied straight RGBA8 external textures."""
        if not textures:
            raise ValueError("Expected at least one external texture")
        for width, height, rgba in textures:
            if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
                raise ValueError("Invalid external texture dimensions")
            if not isinstance(rgba, bytes) or len(rgba) != width * height * 4:
                raise ValueError("Expected tightly packed RGBA8 bytes matching dimensions")
        buffers = (_LayeredBuffer * len(textures))(
            *(_LayeredBuffer(rgba, len(rgba), width, height) for width, height, rgba in textures)
        )
        paint = self._lib.morph2d_layered
        paint.argtypes = [*self._preview.argtypes, ct.c_bool,
                          ct.POINTER(_LayeredBuffer), ct.c_size_t]
        paint.restype = ct.c_int
        return self._run_preview(paint, data, parameters, bool(pixel_art), buffers, len(textures))

    def resample(self, width: int, height: int, rgba: bytes, scale: float, left: float, top: float,
                 out_width: int, out_height: int) -> bytes:
        """Draw a straight RGBA8 picture at a scale (Lanczos, premultiplied) onto an empty one.

        left and top say where the corner of the scaled picture falls; they need not be whole pixels.
        """
        if not isinstance(rgba, bytes) or len(rgba) != width * height * 4 or min(out_width, out_height) < 1:
            raise ValueError("Invalid picture dimensions")
        run = self._lib.morph2d_resample
        run.argtypes = [ct.POINTER(_LayeredBuffer), ct.c_double, ct.c_double, ct.c_double, ct.c_int, ct.c_int,
                        ct.c_char_p]
        run.restype = ct.c_int
        out = ct.create_string_buffer(out_width * out_height * 4)
        if run(_LayeredBuffer(rgba, len(rgba), width, height), scale, left, top, out_width, out_height, out):
            raise ValueError("Invalid scale, position or dimensions")
        return out.raw

    def unfilter(self, raw: bytes, stride: int, bpp: int) -> bytes:
        """Undo the row filters of inflated PNG data, for images.read_png."""
        rows = len(raw) // (1 + stride)
        run = self._lib.morph2d_unfilter
        run.argtypes = [ct.c_char_p, ct.c_size_t, ct.c_int, ct.c_int, ct.c_char_p]
        run.restype = ct.c_int
        out = ct.create_string_buffer(rows * stride)
        if run(raw, len(raw), stride, bpp, out):
            raise ValueError("Unsupported PNG filter")
        return out.raw

    def _run_preview(self, function, data, parameters, *extra):
        result = []

        @self._receive
        def receive(header, pixels, size):
            result.append((header, ct.string_at(pixels, size) if size else b""))

        if any("\0" in key for key in parameters):
            raise ValueError("Embedded NUL in parameter")
        count = len(parameters)
        names = (ct.c_char_p * count)(*(key.encode("ascii") for key in parameters))
        values = (ct.c_double * count)(*parameters.values())
        if function(data, len(data), names, values, count, receive, *extra) or not result:
            raise RuntimeError("Native preview failed")
        header, pixels = result[0]
        info = json.loads(header)
        if "error" in info:
            raise ModelError(info["error"])
        return info, pixels

    def export(self, model: Model, path: Path) -> None:
        data = model.encode()
        name, _, default, _ = model.parameter
        self.preview(data, name, default)
        with tempfile.TemporaryDirectory(dir=path.parent) as directory:
            temp = Path(directory) / "validated.m2d"
            temp.write_bytes(data)
            temp.replace(path)

    def track(self, model, axis, keys, times, rate=0, loop=False):
        """Sample one smooth SDK track at nondecreasing times, optionally with a spring."""
        data = model.encode()
        sample = self._lib.morph2d_sample_track
        pointer = ct.POINTER(ct.c_double)
        sample.argtypes = [ct.c_char_p, ct.c_size_t, ct.c_char_p, pointer, ct.c_size_t,
                           ct.c_double, ct.c_bool, pointer, pointer, ct.c_size_t, self._receive]
        sample.restype = ct.c_int
        keys = [(time, value) for time, value in keys]
        times = list(times)
        if "\0" in axis:
            raise ValueError("Embedded NUL in parameter")
        pairs = (ct.c_double * (2*len(keys)))(*(v for pair in keys for v in pair))
        array = ct.c_double * len(times)
        result = array()
        errors = []
        receive = self._receive(lambda code, _, size: errors.append(code.decode()))
        if sample(data, len(data), axis.encode("ascii"), pairs, len(keys), rate, loop,
                  array(*times), result, len(times), receive):
            raise ModelError(dict(code=errors[0] if errors else "bridge_error", target=axis))
        return list(result)
