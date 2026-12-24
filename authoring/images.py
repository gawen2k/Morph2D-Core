"""Lossless RGBA8 PNG codec and pixel utilities for SDK captures and layered pipelines."""

import base64
import struct
import zlib

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def png(width, height, pixels):
    if min(width, height) <= 0 or len(pixels) != width * height * 4:
        raise ValueError("Invalid RGBA dimensions")

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    stride = width * 4
    rows = b"".join(b"\0" + pixels[i:i + stride] for i in range(0, len(pixels), stride))
    return (_PNG_SIGNATURE
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows))
            + chunk(b"IEND", b""))


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _unfilter(raw: bytes, stride: int, bpp: int) -> bytes:
    height = len(raw) // (1 + stride)
    unfiltered = bytearray(height * stride)
    prev = bytes(stride)
    for y in range(height):
        src_off = y * (1 + stride)
        ftype = raw[src_off]
        row_in = raw[src_off + 1:src_off + 1 + stride]
        cur = bytearray(stride)
        if ftype == 0:
            cur[:] = row_in
        elif ftype == 1:
            for i in range(stride):
                a = cur[i - bpp] if i >= bpp else 0
                cur[i] = (row_in[i] + a) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                cur[i] = (row_in[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                a = cur[i - bpp] if i >= bpp else 0
                cur[i] = (row_in[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                a = cur[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                cur[i] = (row_in[i] + _paeth(a, b, c)) & 0xFF
        else:
            raise ValueError(f"Unsupported PNG filter {ftype}")
        unfiltered[y * stride:(y + 1) * stride] = cur
        prev = cur
    return bytes(unfiltered)


def read_png(data: bytes, unfilter=None) -> tuple[int, int, bytes]:
    """Decode an 8-bit non-interlaced PNG into (width, height, straight RGBA8 bytes).

    unfilter undoes the row filters of the inflated data, as Runtime.unfilter does. The one written here needs
    about 2 s for a photo-like picture of 1.5 million pixels.
    """
    if not isinstance(data, (bytes, bytearray, memoryview)) or bytes(data[:8]) != _PNG_SIGNATURE:
        raise ValueError("Invalid PNG signature")
    view = memoryview(data)
    pos = 8
    width = height = 0
    bit_depth = color_type = -1
    palette = None
    trns = None
    idat_parts = []
    seen_ihdr = False
    seen_iend = False
    while pos + 12 <= len(view):
        length = struct.unpack_from(">I", view, pos)[0]
        tag = bytes(view[pos + 4:pos + 8])
        payload_start = pos + 8
        payload_end = payload_start + length
        if payload_end + 4 > len(view):
            raise ValueError("Truncated PNG chunk")
        payload = view[payload_start:payload_end]
        pos = payload_end + 4
        if tag == b"IHDR":
            if seen_ihdr or length != 13:
                raise ValueError("Invalid IHDR chunk")
            width, height, bit_depth, color_type, comp, filt, interlace = struct.unpack(">IIBBBBB", payload)
            if width <= 0 or height <= 0 or width > 8192 or height > 8192:
                raise ValueError("Unsupported PNG dimensions")
            if bit_depth != 8 or comp != 0 or filt != 0 or interlace != 0:
                raise ValueError("Only 8-bit non-interlaced PNG is supported")
            if color_type not in (0, 2, 3, 4, 6):
                raise ValueError(f"Unsupported PNG color type {color_type}")
            seen_ihdr = True
        elif tag == b"PLTE":
            if length == 0 or length % 3 != 0:
                raise ValueError("Invalid PLTE chunk")
            palette = bytes(payload)
        elif tag == b"tRNS":
            trns = bytes(payload)
        elif tag == b"IDAT":
            if not seen_ihdr:
                raise ValueError("IDAT before IHDR")
            idat_parts.append(bytes(payload))
        elif tag == b"IEND":
            seen_iend = True
            break
    if not seen_ihdr or not seen_iend or not idat_parts:
        raise ValueError("Incomplete PNG stream")
    bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type]
    stride = width * bpp
    raw = zlib.decompress(b"".join(idat_parts))
    if len(raw) != height * (1 + stride):
        raise ValueError("Unexpected PNG image data length")

    unfiltered = (unfilter or _unfilter)(raw, stride, bpp)
    if color_type == 6:
        return width, height, unfiltered
    out = bytearray(width * height * 4)
    if color_type == 2:
        t_key = struct.unpack(">HHH", trns) if trns and len(trns) == 6 else None
        if t_key is None:
            out[0::4], out[1::4], out[2::4] = unfiltered[0::3], unfiltered[1::3], unfiltered[2::3]
            out[3::4] = b"\xff" * (width * height)
            return width, height, bytes(out)
        for i in range(width * height):
            r, g, b = unfiltered[3 * i:3 * i + 3]
            a = 0 if (r, g, b) == t_key else 255
            out[4 * i:4 * i + 4] = bytes((r, g, b, a))
    elif color_type == 0:
        t_gray = struct.unpack(">H", trns)[0] if trns and len(trns) == 2 else None
        for i, g in enumerate(unfiltered):
            a = 0 if (t_gray is not None and g == t_gray) else 255
            out[4 * i:4 * i + 4] = bytes((g, g, g, a))
    elif color_type == 4:
        for i in range(width * height):
            g, a = unfiltered[2 * i], unfiltered[2 * i + 1]
            out[4 * i:4 * i + 4] = bytes((g, g, g, a))
    elif color_type == 3:
        if palette is None:
            raise ValueError("Indexed PNG missing PLTE")
        entries = len(palette) // 3
        rgba_lut = [
            bytes((palette[3 * k], palette[3 * k + 1], palette[3 * k + 2],
                   trns[k] if trns is not None and k < len(trns) else 255))
            for k in range(entries)
        ]
        for i, idx in enumerate(unfiltered):
            if idx >= entries:
                raise ValueError("Palette index out of range")
            out[4 * i:4 * i + 4] = rgba_lut[idx]
    return width, height, bytes(out)


def bounds(width: int, height: int, rgba: bytes, *, threshold: int = 0) -> tuple[int, int, int, int] | None:
    """Return (x, y, w, h) bounding box of pixels with alpha > threshold, or None if empty."""
    if min(width, height) <= 0 or len(rgba) != width * height * 4:
        raise ValueError("Invalid RGBA dimensions")
    x0, y0, x1, y1 = width, height, 0, 0
    row_bytes = width * 4
    for y in range(height):
        alphas = rgba[y * row_bytes + 3:(y + 1) * row_bytes:4]
        if max(alphas) <= threshold:
            continue
        if y < y0:
            y0 = y
        y1 = y + 1
        left = next(i for i, a in enumerate(alphas) if a > threshold)
        right = width - next(i for i, a in enumerate(reversed(alphas)) if a > threshold)
        if left < x0:
            x0 = left
        if right > x1:
            x1 = right
    if x1 <= x0 or y1 <= y0:
        return None
    return x0, y0, x1 - x0, y1 - y0


def outline(width: int, height: int, rgba: bytes, *, threshold: int = 40, step: int = 6) -> list[tuple[int, int]]:
    """Outermost pixels with alpha > threshold on every step-th row and column."""
    if min(width, height, step) <= 0 or len(rgba) != width * height * 4:
        raise ValueError("Invalid RGBA dimensions")
    ink = rgba[3::4].translate(bytes(v > threshold for v in range(256)))
    points = set()
    for line, across in ((height, True), (width, False)):
        for i in {*range(0, line, step), line - 1}:
            row = ink[i * width:(i + 1) * width] if across else ink[i::width]
            first, last = row.find(1), row.rfind(1)
            if first >= 0:
                points |= {(first, i), (last, i)} if across else {(i, first), (i, last)}
    return sorted(points)


def compose(width: int, height: int, layers) -> bytes:
    """Composite straight RGBA8 layers bottom-to-top using Porter-Duff source-over."""
    expected = width * height * 4
    if min(width, height) <= 0:
        raise ValueError("Invalid canvas dimensions")
    out = bytearray(expected)
    for layer in layers:
        if len(layer) != expected:
            raise ValueError("Layer RGBA size mismatch")
        for i in range(0, expected, 4):
            sa = layer[i + 3]
            if sa == 0:
                continue
            da = out[i + 3]
            if sa == 255 or da == 0:
                out[i:i + 4] = layer[i:i + 4]
                continue
            from_src = sa * 255
            from_dst = da * (255 - sa)
            alpha = from_src + from_dst
            half = alpha // 2
            out[i] = (layer[i] * from_src + out[i] * from_dst + half) // alpha
            out[i + 1] = (layer[i + 1] * from_src + out[i + 1] * from_dst + half) // alpha
            out[i + 2] = (layer[i + 2] * from_src + out[i + 2] * from_dst + half) // alpha
            out[i + 3] = (alpha + 127) // 255
    return bytes(out)


def compare_rgba(a: bytes, b: bytes) -> dict:
    """Compare two equal-length straight RGBA8 buffers, ignoring mutually transparent pixels."""
    if len(a) != len(b) or len(a) % 4 != 0:
        raise ValueError("RGBA buffer length mismatch")
    total = len(a) // 4
    changed = 0
    max_delta = 0
    sum_delta = 0
    for i in range(0, len(a), 4):
        if a[i + 3] == 0 and b[i + 3] == 0:
            continue
        if a[i:i + 4] != b[i:i + 4]:
            changed += 1
            for k in range(4):
                d = abs(a[i + k] - b[i + k])
                if d > max_delta:
                    max_delta = d
                sum_delta += d
    return {
        "total_pixels": total,
        "changed_pixels": changed,
        "max_delta": max_delta,
        "mean_delta": (sum_delta / (4 * total)) if total else 0.0,
    }


def difference(width: int, height: int, a: bytes, b: bytes, *, block: int = 64,
               limits: tuple[int, ...] = (8, 30)) -> tuple[dict, bytes]:
    """Compare the RGB of two equal-size RGBA8 buffers, alpha ignored.

    Returns the mean absolute difference (0..255), the percentage of pixels whose largest
    channel difference exceeds each limit, the block with the highest mean difference, and
    one byte per pixel holding that largest channel difference.
    """
    if min(width, height, block) <= 0 or len(a) != width * height * 4 or len(b) != len(a):
        raise ValueError("Invalid RGBA dimensions")
    channels = [bytes(map(abs, map(int.__sub__, a[k::4], b[k::4]))) for k in range(3)]
    peak = bytes(map(max, *channels))
    total = width * height
    over = {limit: 100 * (total - sum(peak.count(v) for v in range(min(limit, 255) + 1))) / total
            for limit in limits}
    worst = (-1.0, 0, 0)
    for top in range(0, height, block):
        rows = range(top, min(top + block, height))
        for left in range(0, width, block):
            span = min(block, width - left)
            score = sum(sum(c[y * width + left:y * width + left + span]) for c in channels for y in rows)
            worst = max(worst, (score / (3 * span * len(rows)), left, top))
    return {"mean": sum(map(sum, channels)) / (3 * total), "over": over,
            "worst": {"x": worst[1], "y": worst[2], "size": block, "mean": worst[0]}}, peak


def resize(width: int, height: int, rgba: bytes, dst_width: int, dst_height: int) -> bytes:
    """Resize straight RGBA8 in premultiplied space (area average for downscale, bilinear otherwise)."""
    if min(width, height, dst_width, dst_height) <= 0 or len(rgba) != width * height * 4:
        raise ValueError("Invalid resize dimensions")
    if width == dst_width and height == dst_height:
        return bytes(rgba)
    out = bytearray(dst_width * dst_height * 4)
    sx = width / dst_width
    sy = height / dst_height
    use_box = sx > 1.5 or sy > 1.5
    if use_box:
        x_spans = []
        for dx in range(dst_width):
            fx0 = dx * sx
            fx1 = (dx + 1) * sx
            ix0 = int(fx0)
            ix1 = min(width - 1, int(fx1 - 1e-9))
            spans = []
            for ix in range(ix0, ix1 + 1):
                w = min(fx1, ix + 1.0) - max(fx0, float(ix))
                if w > 0.0:
                    spans.append((ix, w))
            x_spans.append(spans)
        for dy in range(dst_height):
            fy0 = dy * sy
            fy1 = (dy + 1) * sy
            iy0 = int(fy0)
            iy1 = min(height - 1, int(fy1 - 1e-9))
            y_spans = []
            for iy in range(iy0, iy1 + 1):
                w = min(fy1, iy + 1.0) - max(fy0, float(iy))
                if w > 0.0:
                    y_spans.append((iy * width * 4, w))
            row_out = dy * dst_width * 4
            for dx, xs in enumerate(x_spans):
                ar = ag = ab = aa = total_w = 0.0
                for row_src, wy in y_spans:
                    for ix, wx in xs:
                        w = wx * wy
                        total_w += w
                        p = row_src + ix * 4
                        a = rgba[p + 3]
                        if a:
                            wa = w * a
                            ar += rgba[p] * wa
                            ag += rgba[p + 1] * wa
                            ab += rgba[p + 2] * wa
                            aa += wa
                if aa > 0.5 * total_w:
                    o = row_out + dx * 4
                    out[o] = min(255, int(ar / aa + 0.5))
                    out[o + 1] = min(255, int(ag / aa + 0.5))
                    out[o + 2] = min(255, int(ab / aa + 0.5))
                    out[o + 3] = min(255, int(aa / total_w + 0.5))
        return bytes(out)

    x_samples = []
    for dx in range(dst_width):
        fx = max(0.0, min(width - 1.0, (dx + 0.5) * sx - 0.5))
        i0 = int(fx)
        i1 = min(width - 1, i0 + 1)
        tx = fx - i0
        x_samples.append((i0 * 4, i1 * 4, 1.0 - tx, tx))
    for dy in range(dst_height):
        fy = max(0.0, min(height - 1.0, (dy + 0.5) * sy - 0.5))
        j0 = int(fy)
        j1 = min(height - 1, j0 + 1)
        ty = fy - j0
        wy0, wy1 = 1.0 - ty, ty
        r0 = j0 * width * 4
        r1 = j1 * width * 4
        row_out = dy * dst_width * 4
        for dx, (o0, o1, wx0, wx1) in enumerate(x_samples):
            p00, p01 = r0 + o0, r0 + o1
            p10, p11 = r1 + o0, r1 + o1
            a00, a01, a10, a11 = rgba[p00 + 3], rgba[p01 + 3], rgba[p10 + 3], rgba[p11 + 3]
            w00 = wx0 * wy0 * a00
            w01 = wx1 * wy0 * a01
            w10 = wx0 * wy1 * a10
            w11 = wx1 * wy1 * a11
            aa = w00 + w01 + w10 + w11
            if aa < 0.5:
                continue
            o = row_out + dx * 4
            out[o] = min(255, int((rgba[p00] * w00 + rgba[p01] * w01 + rgba[p10] * w10 + rgba[p11] * w11) / aa + 0.5))
            out[o + 1] = min(255, int((rgba[p00 + 1] * w00 + rgba[p01 + 1] * w01 + rgba[p10 + 1] * w10 + rgba[p11 + 1] * w11) / aa + 0.5))
            out[o + 2] = min(255, int((rgba[p00 + 2] * w00 + rgba[p01 + 2] * w01 + rgba[p10 + 2] * w10 + rgba[p11 + 2] * w11) / aa + 0.5))
            out[o + 3] = min(255, int(aa + 0.5))
    return bytes(out)


def place(src_w: int, src_h: int, src_rgba: bytes, dst_w: int, dst_h: int,
          x: int, y: int, *, scale_w: int | None = None, scale_h: int | None = None,
          opacity: float = 1.0) -> bytes:
    """Resize (optionally) and place an RGBA8 image onto a transparent destination canvas."""
    if min(dst_w, dst_h) <= 0 or not 0.0 <= opacity <= 1.0:
        raise ValueError("Invalid destination canvas or opacity")
    tw = src_w if scale_w is None else scale_w
    th = src_h if scale_h is None else scale_h
    pixels = resize(src_w, src_h, src_rgba, tw, th) if (tw != src_w or th != src_h) else src_rgba
    out = bytearray(dst_w * dst_h * 4)
    sx0 = max(0, -x)
    sy0 = max(0, -y)
    sx1 = min(tw, dst_w - x)
    sy1 = min(th, dst_h - y)
    if sx1 <= sx0 or sy1 <= sy0:
        return bytes(out)
    span = (sx1 - sx0) * 4
    if opacity == 1.0:
        for row in range(sy0, sy1):
            src_off = (row * tw + sx0) * 4
            dst_off = ((row + y) * dst_w + (sx0 + x)) * 4
            out[dst_off:dst_off + span] = pixels[src_off:src_off + span]
    else:
        for row in range(sy0, sy1):
            src_off = (row * tw + sx0) * 4
            dst_off = ((row + y) * dst_w + (sx0 + x)) * 4
            for k in range(0, span, 4):
                a = int(pixels[src_off + k + 3] * opacity + 0.5)
                if a:
                    out[dst_off + k] = pixels[src_off + k]
                    out[dst_off + k + 1] = pixels[src_off + k + 1]
                    out[dst_off + k + 2] = pixels[src_off + k + 2]
                    out[dst_off + k + 3] = a
    return bytes(out)


def uri(model, rgba):
    return "data:image/png;base64," + base64.b64encode(png(*model.canvas, rgba)).decode()


def compare(model, before, after, region=None, zoom=2):
    w, h = model.canvas
    x, y, width, height = region or (0, 0, w, h)
    if not (0 <= x < x + width <= w and 0 <= y < y + height <= h and 0 < zoom <= 32):
        raise ValueError("Invalid camera")
    if before.view != after.view:
        raise ValueError("Pose mismatch")
    diff = bytearray(len(after.rgba))
    for i in range(0, len(diff), 4):
        if before.rgba[i:i + 4] != after.rgba[i:i + 4]:
            diff[i:i + 4] = bytes((255, 65, 88, 255))

    def panel(frame, pixels):
        lines = []
        if frame:
            for part in frame.info["parts"]:
                source = next(p for p in model.parts if p.id == part["id"])
                for tri in source.triangles:
                    pts = " ".join("%g,%g" % tuple(part["vertices"][j]) for j in tri)
                    lines.append(f'<polygon points="{pts}"/>')
        return (f'<svg width="{width*zoom}" height="{height*zoom}" viewBox="{x} {y} {width} {height}">'
                f'<image width="{w}" height="{h}" href="{uri(model, pixels)}"/>'
                f'<g stroke="#132d3a" fill="none" stroke-width=".35">{"".join(lines)}</g></svg>')

    return panel(before, before.rgba) + panel(after, after.rgba) + panel(None, bytes(diff))
