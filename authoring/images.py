"""Lossless RGBA8 output for SDK captures and sprite sheets."""

import base64
import struct
import zlib


def png(width, height, pixels):
    if min(width, height) <= 0 or len(pixels) != width*height*4:
        raise ValueError("Invalid RGBA dimensions")
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag+data))
    stride = width*4
    rows = b"".join(b"\0"+pixels[i:i+stride] for i in range(0, len(pixels), stride))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def uri(model, rgba):
    return "data:image/png;base64," + base64.b64encode(png(*model.canvas, rgba)).decode()


def compare(model, before, after, region=None, zoom=2):
    w, h = model.canvas
    x, y, width, height = region or (0, 0, w, h)
    if not (0 <= x < x+width <= w and 0 <= y < y+height <= h and 0 < zoom <= 32):
        raise ValueError("Invalid camera")
    if before.view != after.view:
        raise ValueError("Pose mismatch")
    diff = bytearray(len(after.rgba))
    for i in range(0, len(diff), 4):
        if before.rgba[i:i+4] != after.rgba[i:i+4]:
            diff[i:i+4] = bytes((255, 65, 88, 255))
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
