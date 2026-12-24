"""Pure-stdlib PSD/OpenRaster artwork I/O and vector-path layer splitting."""

from __future__ import annotations

from dataclasses import dataclass
import io
import math
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from . import images

_SVG_TOKEN = re.compile(r"[MmLlHhVvQqTtCcSsZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_SAFE_ID = re.compile(r"[^a-zA-Z0-9_-]+")
_DEFAULT_TINTS = (
    (110, 86, 195),
    (39, 131, 123),
    (4, 126, 180),
    (182, 96, 29),
    (174, 67, 81),
    (73, 136, 57),
    (155, 77, 150),
    (44, 108, 138),
)


@dataclass(frozen=True)
class ArtworkLayer:
    """One straight-RGBA8 layer positioned inside a document canvas."""
    name: str
    left: int
    top: int
    width: int
    height: int
    rgba: bytes
    opacity: float = 1.0
    visible: bool = True
    blend: str = "norm"
    clipped: bool = False

    def __post_init__(self):
        if self.width < 0 or self.height < 0 or len(self.rgba) != self.width * self.height * 4:
            raise ValueError(f"Invalid layer dimensions for {self.name!r}")
        if not 0.0 <= self.opacity <= 1.0:
            raise ValueError(f"Invalid opacity for {self.name!r}")


@dataclass(frozen=True)
class ArtworkDocument:
    """Multi-layer document in bottom-to-top draw order."""
    width: int
    height: int
    layers: tuple[ArtworkLayer, ...]

    def layer(self, name: str) -> ArtworkLayer:
        for item in self.layers:
            if item.name == name:
                return item
        raise KeyError(name)

    def rasterize_layer(self, layer: ArtworkLayer, *, target_size: tuple[int, int] | None = None,
                        offset: tuple[float, float] = (0.0, 0.0), scale: float = 1.0,
                        apply_opacity: bool = True) -> bytes:
        dst_w, dst_h = target_size or (self.width, self.height)
        if layer.width == 0 or layer.height == 0:
            return bytes(dst_w * dst_h * 4)
        ox, oy = offset
        sw = max(1, int(round(layer.width * scale)))
        sh = max(1, int(round(layer.height * scale)))
        px = int(round(ox + layer.left * scale))
        py = int(round(oy + layer.top * scale))
        return images.place(layer.width, layer.height, layer.rgba, dst_w, dst_h,
                            px, py, scale_w=sw, scale_h=sh,
                            opacity=layer.opacity if apply_opacity else 1.0)

    def composite(self, *, visible_only: bool = True, target_size: tuple[int, int] | None = None,
                  offset: tuple[float, float] = (0.0, 0.0), scale: float = 1.0) -> bytes:
        dst_w, dst_h = target_size or (self.width, self.height)
        backdrop = bytes(dst_w * dst_h * 4)
        group = None
        for layer in self.layers:
            if not layer.clipped and group is not None:
                backdrop = _blend(dst_w, dst_h, backdrop, group, mode)
                group = None
            if visible_only and not layer.visible:
                continue
            pixels = self.rasterize_layer(layer, target_size=(dst_w, dst_h), offset=offset, scale=scale)
            if layer.clipped:
                if group is not None:
                    group = _blend(dst_w, dst_h, group, pixels, layer.blend, clipped=True)
            else:
                group, mode = pixels, layer.blend
        return backdrop if group is None else _blend(dst_w, dst_h, backdrop, group, mode)


def _blend(width, height, back, front, mode, clipped=False):
    if mode not in ("norm", "mul ", "scrn"):
        raise ValueError(f"Unsupported blend mode {mode!r}")
    if mode == "norm" and not clipped:
        return images.compose(width, height, (back, front))
    out = bytearray(back)
    for i in range(0, len(front), 4):
        if not front[i+3] or (clipped and not back[i+3]):
            continue
        a = front[i+3] / 255
        b = 1 if clipped else back[i+3] / 255
        alpha = a + b*(1-a)
        for k in range(i, i+3):
            x, y = back[k], front[k]
            mix = y
            if mode == "mul ":
                mix = x*y/255
            elif mode == "scrn":
                mix = 255 - (255-x)*(255-y)/255
            out[k] = round((x*b*(1-a) + a*((1-b)*y + b*mix))/alpha)
        if not clipped:
            out[i+3] = round(255*alpha)
    return bytes(out)


def _unpack_packbits(encoded: memoryview, expected: int) -> bytes:
    out = bytearray()
    i = 0
    n = len(encoded)
    while i < n and len(out) < expected:
        header = encoded[i]
        i += 1
        if header < 128:
            count = header + 1
            out.extend(encoded[i:i + count])
            i += count
        elif header > 128:
            count = 257 - header
            if i >= n:
                raise ValueError("Truncated PackBits run")
            out.extend(bytes((encoded[i],)) * count)
            i += 1
    if len(out) != expected:
        raise ValueError(f"PackBits row length mismatch ({len(out)} != {expected})")
    return bytes(out)


def _decode_psd_channel(view: memoryview, offset: int, size: int, width: int, height: int) -> bytes:
    if width == 0 or height == 0:
        return b""
    if size < 2 or offset + size > len(view):
        raise ValueError("Truncated PSD channel data")
    compression = struct.unpack_from(">H", view, offset)[0]
    pos = offset + 2
    expected = width * height
    if compression == 0:
        if pos + expected > offset + size:
            raise ValueError("Truncated raw PSD channel")
        return bytes(view[pos:pos + expected])
    if compression == 1:
        if pos + 2 * height > offset + size:
            raise ValueError("Truncated RLE row table")
        row_lengths = struct.unpack_from(f">{height}H", view, pos)
        pos += 2 * height
        rows = []
        for row_len in row_lengths:
            if pos + row_len > offset + size:
                raise ValueError("Truncated RLE scanline")
            rows.append(_unpack_packbits(view[pos:pos + row_len], width))
            pos += row_len
        return b"".join(rows)
    raise ValueError(f"Unsupported PSD compression {compression}")


def _planes_to_rgba(planes: dict[int, bytes], width: int, height: int, color_mode: int) -> bytes:
    if width == 0 or height == 0:
        return b""
    total = width * height
    if color_mode == 1:
        gray = planes.get(0, bytes(total))
        r = g = b = gray
    else:
        r = planes.get(0, bytes(total))
        g = planes.get(1, bytes(total))
        b = planes.get(2, bytes(total))
    a = planes.get(-1, b"\xff" * total)
    out = bytearray(total * 4)
    out[0::4] = r
    out[1::4] = g
    out[2::4] = b
    out[3::4] = a
    return bytes(out)


def load_psd(source: Path | str | bytes) -> ArtworkDocument:
    """Load an 8-bit RGB or Grayscale Adobe PSD (v1) into an ArtworkDocument."""
    raw = source if isinstance(source, (bytes, bytearray)) else Path(source).read_bytes()
    view = memoryview(raw)
    if len(view) < 26 or bytes(view[:4]) != b"8BPS":
        raise ValueError("Invalid PSD signature")
    version, channels, height, width, depth, color_mode = struct.unpack_from(">H6xHIIHH", view, 4)
    if version != 1:
        raise ValueError(f"Unsupported PSD version {version}")
    if depth != 8 or color_mode not in (1, 3):
        raise ValueError(f"Only 8-bit RGB/Grayscale PSD is supported (depth={depth}, mode={color_mode})")
    if width <= 0 or height <= 0 or width > 16384 or height > 16384:
        raise ValueError("Unsupported PSD dimensions")

    pos = 26
    # Skip Color Mode Data and Image Resources sections.
    for _ in range(2):
        if pos + 4 > len(view):
            raise ValueError("Truncated PSD section header")
        sec_len = struct.unpack_from(">I", view, pos)[0]
        pos += 4 + sec_len
    if pos + 4 > len(view):
        raise ValueError("Truncated PSD layer section")
    layer_mask_len = struct.unpack_from(">I", view, pos)[0]
    pos += 4
    layer_mask_end = pos + layer_mask_len
    if layer_mask_end > len(view):
        raise ValueError("Truncated PSD layer and mask data")

    layers: list[ArtworkLayer] = []
    if layer_mask_len >= 4:
        layer_info_len = struct.unpack_from(">I", view, pos)[0]
        pos += 4
        if layer_info_len >= 2:
            raw_count = struct.unpack_from(">h", view, pos)[0]
            pos += 2
            count = abs(raw_count)
            records = []
            for idx in range(count):
                top, left, bottom, right, num_ch = struct.unpack_from(">iiiiH", view, pos)
                pos += 18
                ch_desc = []
                for _ in range(num_ch):
                    ch_id, ch_len = struct.unpack_from(">hI", view, pos)
                    pos += 6
                    ch_desc.append((ch_id, ch_len))
                blend_sig = bytes(view[pos:pos + 4])
                if blend_sig != b"8BIM":
                    raise ValueError("Invalid PSD layer blend signature")
                blend = bytes(view[pos+4:pos+8]).decode("ascii")
                if blend not in ("norm", "mul ", "scrn"):
                    raise ValueError(f"Unsupported PSD blend {blend!r}")
                opacity, clipping, flags, _filler = struct.unpack_from(">BBBB", view, pos + 8)
                pos += 12
                extra_len = struct.unpack_from(">I", view, pos)[0]
                pos += 4
                extra_end = pos + extra_len
                if extra_end > layer_mask_end:
                    raise ValueError("Truncated PSD layer extra data")
                # Mask data + blending ranges.
                mask_len = struct.unpack_from(">I", view, pos)[0]
                mask = None
                if mask_len:
                    if mask_len < 18 or pos + 4 + mask_len > extra_end:
                        raise ValueError("Invalid PSD mask")
                    mt, ml, mb, mr, default, flags_mask = struct.unpack_from(">iiiiBB", view, pos+4)
                    if not flags_mask & 2:
                        if flags_mask & 16:
                            raise ValueError("PSD mask parameters unsupported")
                        if flags_mask & 1:
                            ml, mr, mt, mb = ml+left, mr+left, mt+top, mb+top
                        mask = (ml-left, mt-top, mr-ml, mb-mt, default, flags_mask)
                pos += 4 + mask_len
                ranges_len = struct.unpack_from(">I", view, pos)[0]
                pos += 4 + ranges_len
                # Pascal layer name (padded to 4-byte boundary including length byte).
                name_len = view[pos]
                raw_name = bytes(view[pos + 1:pos + 1 + name_len])
                name = raw_name.decode("latin1", errors="replace") or f"layer_{idx}"
                pos += (1 + name_len + 3) & ~3
                # Scan Additional Layer Information blocks for UTF-16BE Unicode name ('luni').
                while pos + 12 <= extra_end:
                    sig = bytes(view[pos:pos + 4])
                    if sig not in (b"8BIM", b"8B64"):
                        break
                    key = bytes(view[pos + 4:pos + 8])
                    blk_len = struct.unpack_from(">I", view, pos + 8)[0]
                    blk_start = pos + 12
                    if blk_start + blk_len > extra_end:
                        break
                    if key == b"luni" and blk_len >= 4:
                        char_count = struct.unpack_from(">I", view, blk_start)[0]
                        byte_len = char_count * 2
                        if 4 + byte_len <= blk_len:
                            uni = bytes(view[blk_start + 4:blk_start + 4 + byte_len]).decode(
                                "utf-16-be", errors="replace"
                            ).rstrip("\x00")
                            if uni:
                                name = uni
                    pos = blk_start + ((blk_len + 1) & ~1)
                pos = extra_end
                records.append((name, left, top, right - left, bottom - top, opacity / 255.0,
                                not bool(flags & 2), ch_desc, mask, blend, bool(clipping)))

            for name, left, top, lw, lh, opacity, visible, ch_desc, mask, blend, clipped in records:
                if not (0 <= lw <= 16384 and 0 <= lh <= 16384):
                    raise ValueError("Invalid PSD layer bounds")
                planes: dict[int, bytes] = {}
                for ch_id, ch_len in ch_desc:
                    if ch_id == -2 and mask:
                        mw, mh = mask[2:4]
                        if not (0 <= mw <= 16384 and 0 <= mh <= 16384):
                            raise ValueError("Invalid mask bounds")
                        planes[-2] = _decode_psd_channel(view, pos, ch_len, mw, mh)
                    elif ch_id in (-1, 0, 1, 2):
                        planes[ch_id] = _decode_psd_channel(view, pos, ch_len, lw, lh)
                    pos += ch_len
                rgba = _planes_to_rgba(planes, lw, lh, color_mode)
                if mask and -2 in planes:
                    mx, my, mw, mh, default, flags_mask = mask
                    data = bytearray(rgba)
                    for y in range(lh):
                        for x in range(lw):
                            value = default
                            if 0 <= x-mx < mw and 0 <= y-my < mh:
                                value = planes[-2][(y-my)*mw+x-mx]
                            if flags_mask & 4:
                                value = 255-value
                            i = (y*lw+x)*4+3
                            data[i] = (data[i]*value+127)//255
                    rgba = bytes(data)
                layers.append(ArtworkLayer(name, left, top, lw, lh, rgba, opacity, visible, blend, clipped))

    # Flattened PSD without layer records: read merged Image Data section.
    if not layers:
        pos = layer_mask_end
        if pos + 2 > len(view):
            raise ValueError("Missing PSD image data")
        comp = struct.unpack_from(">H", view, pos)[0]
        pos += 2
        planes = {}
        plane_size = width * height
        if comp == 0:
            for c in range(channels):
                if pos + plane_size > len(view):
                    raise ValueError("Truncated merged PSD image data")
                planes[c if c < 3 else -1] = bytes(view[pos:pos + plane_size])
                pos += plane_size
        elif comp == 1:
            counts = struct.unpack_from(f">{channels * height}H", view, pos)
            pos += 2 * channels * height
            for c in range(channels):
                rows = []
                for r in range(height):
                    rlen = counts[c * height + r]
                    rows.append(_unpack_packbits(view[pos:pos + rlen], width))
                    pos += rlen
                planes[c if c < 3 else -1] = b"".join(rows)
        else:
            raise ValueError(f"Unsupported merged PSD compression {comp}")
        rgba = _planes_to_rgba(planes, width, height, color_mode)
        layers.append(ArtworkLayer("Background", 0, 0, width, height, rgba, 1.0, True))

    return ArtworkDocument(width, height, tuple(layers))


def write_ora(path: Path | str, width: int, height: int, layers: list[ArtworkLayer] | tuple[ArtworkLayer, ...],
              *, merged: bytes | None = None, thumbnail_max: int = 256, title: str = "Morph2D") -> Path:
    """Write a Krita/GIMP-compatible OpenRaster (.ora) archive. Layers are bottom-to-top."""
    if min(width, height) <= 0 or not layers:
        raise ValueError("Expected positive dimensions and at least one layer")
    if any(layer.clipped for layer in layers):
        raise ValueError("Flatten PSD clipping groups before ORA export")
    target = Path(path)
    doc = ArtworkDocument(width, height, tuple(layers))
    merged_rgba = doc.composite(visible_only=True) if merged is None else merged
    if len(merged_rgba) != width * height * 4:
        raise ValueError("Merged RGBA size mismatch")

    root_xml = ET.Element("image", {
        "version": "0.0.3",
        "name": title,
        "w": str(width),
        "h": str(height),
        "xres": "300",
        "yres": "300",
    })
    stack_xml = ET.SubElement(root_xml, "stack")
    # OpenRaster stack order is top-to-bottom.
    layer_payloads: list[tuple[str, bytes]] = []
    for idx, layer in enumerate(reversed(layers)):
        safe = _SAFE_ID.sub("_", layer.name).strip("_") or f"layer_{idx}"
        src = f"data/{idx:02d}_{safe}.png"
        ET.SubElement(stack_xml, "layer", {
            "name": layer.name,
            "src": src,
            "x": str(layer.left),
            "y": str(layer.top),
            "opacity": f"{layer.opacity:.6g}",
            "visibility": "visible" if layer.visible else "hidden",
            "composite-op": {"norm": "svg:src-over", "mul ": "svg:multiply", "scrn": "svg:screen"}[layer.blend],
        })
        if layer.width > 0 and layer.height > 0:
            png_bytes = images.png(layer.width, layer.height, layer.rgba)
        else:
            png_bytes = images.png(1, 1, bytes(4))
        layer_payloads.append((src, png_bytes))

    scale = min(1.0, thumbnail_max / max(width, height))
    tw = max(1, int(round(width * scale)))
    th = max(1, int(round(height * scale)))
    thumb_rgba = images.resize(width, height, merged_rgba, tw, th)

    buf = io.BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("mimetype", "image/openraster", compress_type=ZIP_STORED)
        archive.writestr("stack.xml", ET.tostring(root_xml, encoding="utf-8", xml_declaration=True))
        archive.writestr("mergedimage.png", images.png(width, height, merged_rgba), compress_type=ZIP_STORED)
        archive.writestr("Thumbnails/thumbnail.png", images.png(tw, th, thumb_rgba), compress_type=ZIP_STORED)
        for src, png_bytes in layer_payloads:
            archive.writestr(src, png_bytes, compress_type=ZIP_STORED)
    target.write_bytes(buf.getvalue())
    return target


def read_ora(source: Path | str | bytes) -> ArtworkDocument:
    """Read an OpenRaster (.ora) archive into an ArtworkDocument (bottom-to-top order)."""
    raw = source if isinstance(source, (bytes, bytearray)) else Path(source).read_bytes()
    with ZipFile(io.BytesIO(raw), "r") as archive:
        if "mimetype" not in archive.namelist() or archive.read("mimetype").strip() != b"image/openraster":
            raise ValueError("Invalid OpenRaster mimetype")
        root = ET.fromstring(archive.read("stack.xml"))
        width = int(root.attrib["w"])
        height = int(root.attrib["h"])
        stack = root.find("stack")
        if stack is None:
            raise ValueError("Missing stack element in OpenRaster")
        top_to_bottom: list[ArtworkLayer] = []

        def collect(node: ET.Element, ox: int, oy: int, parent_opacity: float, parent_visible: bool):
            for child in node:
                vis = parent_visible and child.attrib.get("visibility", "visible") != "hidden"
                op = parent_opacity * float(child.attrib.get("opacity", "1.0"))
                cx = ox + int(float(child.attrib.get("x", "0")))
                cy = oy + int(float(child.attrib.get("y", "0")))
                if child.tag == "stack":
                    collect(child, cx, cy, op, vis)
                elif child.tag == "layer":
                    src = child.attrib["src"]
                    lw, lh, rgba = images.read_png(archive.read(src))
                    name = child.attrib.get("name", Path(src).stem)
                    blend = {"svg:src-over": "norm", "svg:multiply": "mul ", "svg:screen": "scrn"}.get(
                        child.attrib.get("composite-op", "svg:src-over"))
                    if blend is None:
                        raise ValueError("Unsupported ORA blend mode")
                    top_to_bottom.append(ArtworkLayer(name, cx, cy, lw, lh, rgba, op, vis, blend))

        collect(stack, 0, 0, 1.0, True)
    return ArtworkDocument(width, height, tuple(reversed(top_to_bottom)))


def _flatten_quad(p0, p1, p2, flatness: float, out: list[tuple[float, float]], depth: int = 0):
    mx = (p0[0] + p2[0]) * 0.5
    my = (p0[1] + p2[1]) * 0.5
    if depth >= 10 or math.hypot(p1[0] - mx, p1[1] - my) <= flatness:
        out.append(p2)
        return
    q0 = ((p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5)
    q1 = ((p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5)
    mid = ((q0[0] + q1[0]) * 0.5, (q0[1] + q1[1]) * 0.5)
    _flatten_quad(p0, q0, mid, flatness, out, depth + 1)
    _flatten_quad(mid, q1, p2, flatness, out, depth + 1)


def _flatten_cubic(p0, p1, p2, p3, flatness: float, out: list[tuple[float, float]], depth: int = 0):
    dx = p3[0] - p0[0]
    dy = p3[1] - p0[1]
    denom = math.hypot(dx, dy)
    if denom < 1e-9:
        err = max(math.hypot(p1[0] - p0[0], p1[1] - p0[1]), math.hypot(p2[0] - p0[0], p2[1] - p0[1]))
    else:
        d1 = abs((p1[0] - p0[0]) * dy - (p1[1] - p0[1]) * dx) / denom
        d2 = abs((p2[0] - p0[0]) * dy - (p2[1] - p0[1]) * dx) / denom
        err = max(d1, d2)
    if depth >= 10 or err <= flatness:
        out.append(p3)
        return
    p01 = ((p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5)
    p12 = ((p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5)
    p23 = ((p2[0] + p3[0]) * 0.5, (p2[1] + p3[1]) * 0.5)
    p012 = ((p01[0] + p12[0]) * 0.5, (p01[1] + p12[1]) * 0.5)
    p123 = ((p12[0] + p23[0]) * 0.5, (p12[1] + p23[1]) * 0.5)
    mid = ((p012[0] + p123[0]) * 0.5, (p012[1] + p123[1]) * 0.5)
    _flatten_cubic(p0, p01, p012, mid, flatness, out, depth + 1)
    _flatten_cubic(mid, p123, p23, p3, flatness, out, depth + 1)


def parse_svg_path(d: str, *, flatness: float = 0.35) -> list[list[tuple[float, float]]]:
    """Parse an SVG path string (M/L/H/V/Q/T/C/S/Z) into closed polygon point lists."""
    if _SVG_TOKEN.sub("", d).strip(" ,\t\r\n"):
        raise ValueError("Unsupported SVG path syntax")
    tokens = _SVG_TOKEN.findall(d)
    if not tokens:
        raise ValueError("Empty SVG path")
    polygons: list[list[tuple[float, float]]] = []
    current: list[tuple[float, float]] = []
    cx = cy = sx = sy = 0.0
    last_ctrl = None
    last_cmd = ""
    i = 0
    cmd = ""

    def next_num() -> float:
        nonlocal i
        if i >= len(tokens) or tokens[i].isalpha():
            raise ValueError(f"Expected numeric argument in SVG path near token {i}")
        val = float(tokens[i])
        if not math.isfinite(val):
            raise ValueError("Non-finite SVG coordinate")
        i += 1
        return val

    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
        elif not cmd:
            raise ValueError("SVG path must start with a command")
        if cmd in ("M", "m"):
            if current:
                polygons.append(current)
                current = []
            x, y = next_num(), next_num()
            if cmd == "m":
                x, y = cx + x, cy + y
            cx = sx = x
            cy = sy = y
            current.append((cx, cy))
            cmd = "L" if cmd == "M" else "l"
            last_ctrl = None
            last_cmd = "M"
        elif cmd in ("L", "l"):
            x, y = next_num(), next_num()
            if cmd == "l":
                x, y = cx + x, cy + y
            cx, cy = x, y
            current.append((cx, cy))
            last_ctrl = None
            last_cmd = "L"
        elif cmd in ("H", "h"):
            x = next_num()
            cx = cx + x if cmd == "h" else x
            current.append((cx, cy))
            last_ctrl = None
            last_cmd = "H"
        elif cmd in ("V", "v"):
            y = next_num()
            cy = cy + y if cmd == "v" else y
            current.append((cx, cy))
            last_ctrl = None
            last_cmd = "V"
        elif cmd in ("Q", "q"):
            x1, y1, x2, y2 = next_num(), next_num(), next_num(), next_num()
            if cmd == "q":
                x1, y1, x2, y2 = cx + x1, cy + y1, cx + x2, cy + y2
            _flatten_quad((cx, cy), (x1, y1), (x2, y2), flatness, current)
            last_ctrl = (x1, y1)
            cx, cy = x2, y2
            last_cmd = "Q"
        elif cmd in ("T", "t"):
            x2, y2 = next_num(), next_num()
            if cmd == "t":
                x2, y2 = cx + x2, cy + y2
            if last_cmd in ("Q", "T") and last_ctrl is not None:
                x1, y1 = 2 * cx - last_ctrl[0], 2 * cy - last_ctrl[1]
            else:
                x1, y1 = cx, cy
            _flatten_quad((cx, cy), (x1, y1), (x2, y2), flatness, current)
            last_ctrl = (x1, y1)
            cx, cy = x2, y2
            last_cmd = "T"
        elif cmd in ("C", "c"):
            x1, y1, x2, y2, x3, y3 = (next_num() for _ in range(6))
            if cmd == "c":
                x1, y1, x2, y2, x3, y3 = cx + x1, cy + y1, cx + x2, cy + y2, cx + x3, cy + y3
            _flatten_cubic((cx, cy), (x1, y1), (x2, y2), (x3, y3), flatness, current)
            last_ctrl = (x2, y2)
            cx, cy = x3, y3
            last_cmd = "C"
        elif cmd in ("S", "s"):
            x2, y2, x3, y3 = (next_num() for _ in range(4))
            if cmd == "s":
                x2, y2, x3, y3 = cx + x2, cy + y2, cx + x3, cy + y3
            if last_cmd in ("C", "S") and last_ctrl is not None:
                x1, y1 = 2 * cx - last_ctrl[0], 2 * cy - last_ctrl[1]
            else:
                x1, y1 = cx, cy
            _flatten_cubic((cx, cy), (x1, y1), (x2, y2), (x3, y3), flatness, current)
            last_ctrl = (x2, y2)
            cx, cy = x3, y3
            last_cmd = "S"
        elif cmd in ("Z", "z"):
            if current:
                polygons.append(current)
                current = []
            cx, cy = sx, sy
            last_ctrl = None
            last_cmd = "Z"
            cmd = ""
        else:
            raise ValueError(f"Unsupported SVG path command {cmd!r}")
    if current:
        polygons.append(current)
    return [poly for poly in polygons if len(poly) >= 3]


def _normalize_polygons(shape) -> list[list[tuple[float, float]]]:
    if isinstance(shape, str):
        return parse_svg_path(shape)
    if not shape:
        raise ValueError("Empty polygon shape")
    first = shape[0]
    if len(first) == 2 and isinstance(first[0], (int, float)):
        return [[(float(x), float(y)) for x, y in shape]]
    return [[(float(x), float(y)) for x, y in poly] for poly in shape]


def rasterize_mask(width: int, height: int, shape, *,
                   offset: tuple[float, float] = (0.0, 0.0), scale: float = 1.0) -> bytearray:
    """Scanline even-odd rasterizer returning a width*height alpha mask (0 or 255)."""
    if min(width, height) <= 0 or scale <= 0:
        raise ValueError("Invalid mask dimensions or scale")
    ox, oy = offset
    polygons = _normalize_polygons(shape)
    edges = []
    min_y = height
    max_y = 0
    for poly in polygons:
        pts = [(ox + x * scale, oy + y * scale) for x, y in poly]
        n = len(pts)
        for k in range(n):
            x0, y0 = pts[k]
            x1, y1 = pts[(k + 1) % n]
            if y0 == y1:
                continue
            if y0 > y1:
                x0, y0, x1, y1 = x1, y1, x0, y0
            inv_dy = (x1 - x0) / (y1 - y0)
            edges.append((y0, y1, x0, inv_dy))
            lo = max(0, int(math.floor(y0)))
            hi = min(height, int(math.ceil(y1)))
            if lo < min_y:
                min_y = lo
            if hi > max_y:
                max_y = hi
    mask = bytearray(width * height)
    if not edges or min_y >= max_y:
        return mask
    for y in range(min_y, max_y):
        py = y + 0.5
        xs = []
        for y0, y1, x0, inv_dy in edges:
            if y0 <= py < y1:
                xs.append(x0 + (py - y0) * inv_dy)
        if not xs:
            continue
        xs.sort()
        row = y * width
        for j in range(0, len(xs) - 1, 2):
            start = max(0, int(math.ceil(xs[j] - 0.5)))
            end = min(width, int(math.ceil(xs[j + 1] - 0.5)))
            if end > start:
                mask[row + start:row + end] = b"\xff" * (end - start)
    return mask


@dataclass(frozen=True)
class SplitRegion:
    """Declarative cut region (SVG path string or polygon(s))."""
    id: str
    shape: str | list | tuple
    label: str = ""


@dataclass(frozen=True)
class SplitResult:
    """Partitioned RGBA8 layers plus rest-pose reconstruction check."""
    width: int
    height: int
    base_name: str
    layers: dict[str, bytes]
    bboxes: dict[str, tuple[int, int, int, int] | None]
    rest_diff: dict

    def mask_preview(self, source_rgba: bytes, *, alpha: float = 0.48) -> bytes:
        """Render a tinted overlay of every split region over source_rgba for visual review."""
        if len(source_rgba) != self.width * self.height * 4:
            raise ValueError("Source RGBA size mismatch")
        overlay_layers = [source_rgba]
        region_names = [name for name in self.layers if name != self.base_name]
        for idx, name in enumerate(region_names):
            tr, tg, tb = _DEFAULT_TINTS[idx % len(_DEFAULT_TINTS)]
            layer = self.layers[name]
            tint = bytearray(len(layer))
            for i in range(0, len(layer), 4):
                la = layer[i + 3]
                if la:
                    tint[i] = tr
                    tint[i + 1] = tg
                    tint[i + 2] = tb
                    tint[i + 3] = int(la * alpha + 0.5)
            overlay_layers.append(bytes(tint))
        return images.compose(self.width, self.height, overlay_layers)


def _dilate_vacated(width: int, height: int, base: bytearray, vacated: bytearray, radius: int) -> None:
    """Bleed adjacent surviving base pixels into vacated cut pixels up to `radius` pixels."""
    if radius <= 0:
        return
    filled = bytearray(width * height)
    for idx in range(width * height):
        if base[idx * 4 + 3] > 0:
            filled[idx] = 1
    neighbors = ((-1, 0), (1, 0), (0, -1), (0, 1))
    for _ in range(radius):
        updates = []
        for y in range(height):
            row = y * width
            for x in range(width):
                idx = row + x
                if not vacated[idx] or filled[idx]:
                    continue
                r = g = b = a = count = 0
                for dx, dy in neighbors:
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < width and 0 <= ny < height:
                        nidx = ny * width + nx
                        if filled[nidx]:
                            p = nidx * 4
                            na = base[p + 3]
                            r += base[p] * na
                            g += base[p + 1] * na
                            b += base[p + 2] * na
                            a += na
                            count += 1
                if count and a:
                    updates.append((idx, r // a, g // a, b // a, a // count))
        if not updates:
            break
        for idx, r, g, b, a in updates:
            p = idx * 4
            base[p] = r
            base[p + 1] = g
            base[p + 2] = b
            base[p + 3] = a
            filled[idx] = 1


def split_layer(width: int, height: int, source_rgba: bytes, regions: list[SplitRegion] | tuple[SplitRegion, ...],
                *, base_name: str = "base", offset: tuple[float, float] = (0.0, 0.0),
                scale: float = 1.0, underpaint: int = 0,
                patches: dict[str, bytes] | None = None) -> SplitResult:
    """Partition a single RGBA8 layer into named regional layers + remaining base layer.

    With underpaint=0, every opaque/semi-transparent source pixel has exactly one owner,
    preserving the rest-pose silhouette with zero channel delta.
    """
    expected = width * height * 4
    if min(width, height) <= 0 or len(source_rgba) != expected:
        raise ValueError("Invalid source RGBA dimensions")
    if not 0 <= underpaint <= 32:
        raise ValueError("Underpaint radius must be between 0 and 32")
    seen_ids = {base_name}
    for region in regions:
        if not region.id or region.id in seen_ids:
            raise ValueError(f"Duplicate or empty region id {region.id!r}")
        seen_ids.add(region.id)

    patches = patches or {}
    if set(patches) - {r.id for r in regions} or any(len(v) != expected for v in patches.values()):
        raise ValueError("Expected canvas-sized repair patches keyed by region")
    base = bytearray(source_rgba)
    # Zero RGB on already-transparent pixels for clean sampling.
    for i in range(0, expected, 4):
        if base[i + 3] == 0:
            base[i] = base[i + 1] = base[i + 2] = 0

    vacated = bytearray(width * height)
    extracted: dict[str, bytes] = {}
    for region in regions:
        mask = rasterize_mask(width, height, region.shape, offset=offset, scale=scale)
        part = bytearray(expected)
        for idx, hit in enumerate(mask):
            if not hit:
                continue
            p = idx * 4
            if base[p + 3] == 0:
                continue
            part[p:p + 4] = base[p:p + 4]
            base[p] = base[p + 1] = base[p + 2] = base[p + 3] = 0
            vacated[idx] = int(part[p+3] == 255)
        extracted[region.id] = bytes(part)

    # Apply registered donor pixels only behind fully opaque foreground.
    # Delaying until all cuts are complete prevents a later cut stealing a patch.
    for name, patch in patches.items():
        for i in range(0, expected, 4):
            if extracted[name][i+3] == 255 and patch[i+3]:
                base[i:i+4] = patch[i:i+4]
    if underpaint > 0:
        _dilate_vacated(width, height, base, vacated, underpaint)

    layers = {base_name: bytes(base), **extracted}
    bboxes = {name: images.bounds(width, height, rgba) for name, rgba in layers.items()}
    reconstructed = images.compose(width, height, layers.values())
    rest_diff = images.compare_rgba(source_rgba, reconstructed)
    return SplitResult(width, height, base_name, layers, bboxes, rest_diff)
