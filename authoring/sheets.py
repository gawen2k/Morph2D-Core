"""Render directions in south-to-east order. Re-read each PNG and compare SDK frames."""

import argparse
import json
import math
from pathlib import Path
import struct
import time
import zlib

from .actors import knight, portrait
from .images import png
from .model import Runtime
from .rigs import inputs


def direction(angle, count=None):
    if count is None:
        return angle % 360
    if count not in (8, 16, 32, 64):
        raise ValueError("Unsupported direction count")
    return (math.floor(angle*count/360+.5)%count)*360/count


def mix(a, b, t):
    return [x+(y-x)*t for x, y in zip(a, b)]


def center(verts, t=.5):
    return mix(mix(verts[0], verts[1], .5), mix(verts[2], verts[3], .5), t)


def cell(rt, data, row, count, col, attack):
    angle = (-row*360/count)%360
    phase = col/8
    args = inputs(rt, phase, angle, angle+45 if attack else angle,
                  math.sin(2*math.pi*phase) if attack else 0)
    info, rgba = rt.preview_many(data, args)
    parts = {p["id"]: p["vertices"] for p in info["parts"]}
    feet = {s: center(parts[s+"leg"], 1) for s in "rl"}
    attachment = max(math.dist(center(parts["sword"],32/36), center(parts["rglove"])),
                     math.dist(center(parts["shield"]), center(parts["lglove"])))
    meta = dict(angle=angle, time=phase, feet=feet, order=list(parts), attachment=attachment,
                aim=args["aim"]%360, attack=args["attack"])
    return meta, rgba


def read_rows(path):
    """Read the filter-zero, non-interlaced RGBA8 files produced by images.png."""
    blob = path.read_bytes()
    if not blob.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("PNG signature")
    offset = 8
    blocks = []
    while offset < len(blob):
        size, tag = struct.unpack_from(">I4s", blob, offset)
        payload = blob[offset+8:offset+8+size]
        if struct.unpack_from(">I", blob, offset+8+size)[0] != zlib.crc32(tag+payload):
            raise ValueError("PNG CRC")
        if tag == b"IHDR":
            width, height = struct.unpack_from(">II", payload)
        if tag == b"IDAT":
            blocks.append(payload)
        offset += 12+size
    pixels = zlib.decompress(b"".join(blocks))
    stride = width*4+1
    if len(pixels) != stride*height or any(pixels[::stride]):
        raise ValueError("Unexpected PNG layout")
    return [pixels[i+1:i+stride] for i in range(0, len(pixels), stride)]


def sheet(rt, model, out, count, attack=True):
    direction(0, count)
    data = model.encode()
    start = time.perf_counter()
    frames, pixels = [], bytearray()
    slip = attachment = 0
    for row in range(count):
        cells = []
        planted = {}
        for col in range(8):
            meta, rgba = cell(rt, data, row, count, col, attack)
            frames.append(meta)
            cells.append(rgba)
            attachment = max(attachment, meta["attachment"])
            angle = math.radians(meta["angle"])
            for i, side in enumerate("rl"):
                phase = (col/8+i*.5)%1
                if phase > .375:
                    continue
                x, y = meta["feet"][side]
                world = [x-24*phase*math.sin(angle), y+12*phase*math.cos(angle)]
                slip = max(slip, math.dist(world, planted.setdefault(side, world)))
        for y in range(96):
            for rgba in cells:
                pixels.extend(rgba[384*y:384*(y+1)])
    if max(slip, attachment) > 1:
        raise ValueError((slip, attachment))
    path = out / (("attack" if attack else "run")+str(count)+".png")
    path.write_bytes(png(768, count*96, pixels))
    rows = read_rows(path)
    for i, frame in enumerate(frames):
        r, c = divmod(i, 8)
        actual = b"".join(row[384*c:384*(c+1)] for row in rows[r*96:r*96+96])
        expected, rgba = cell(rt, data, r, count, c, attack)
        if actual != rgba or frame != expected:
            raise ValueError(f"Sheet mismatch at {r}, {c}")
    summary = dict(count=count, cells=len(frames), slip_px=slip, attachment_px=attachment,
                   bytes=path.stat().st_size, seconds=time.perf_counter()-start)
    path.with_suffix(".json").write_text(json.dumps(dict(summary=summary, frames=frames)))
    return summary


def export(rt, out):
    out.mkdir(parents=True, exist_ok=True)
    actor, speaker = knight(), portrait()
    rt.export(actor, out/"knight.m2d")
    rt.export(speaker, out/"portrait.m2d")
    for count in (8,16,32,64):
        print(sheet(rt, actor, out, count))
    print(sheet(rt, actor, out, 32, False))
    for i in range(16):
        args = inputs(rt, i/8, dialogue=True)
        _, rgba = rt.preview_many(speaker.encode(), args)
        (out/f"talk{i}.png").write_bytes(png(96,96,rgba))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("library", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    export(Runtime(args.library), args.out)
