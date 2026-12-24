"""Pull one figure's layers and measured stats out of the browser test page.

The page keeps three constants: IM (figure -> layer id -> offset `b` and an image data URL),
META (figure -> layer list, back to front) and STAT (figure -> measured face stats). This
writes each layer as a box-sized PNG plus source.json, the input of `authoring.parallax
describe`. WebP layers are decoded with the system libwebp through ctypes.
"""

import argparse
import base64
import ctypes
import ctypes.util
import json
import re
from pathlib import Path

from . import images

STATS = ("head", "eyes", "ear", "nose", "mouth", "mouths", "dressTop")


def _webp(data: bytes) -> tuple[int, int, bytes]:
    name = ctypes.util.find_library("webp")
    if not name:
        raise RuntimeError("libwebp is needed to decode the page's WebP layers")
    lib = ctypes.CDLL(name)
    lib.WebPDecodeRGBA.restype = ctypes.POINTER(ctypes.c_uint8)
    lib.WebPDecodeRGBA.argtypes = [ctypes.c_char_p, ctypes.c_size_t,
                                   ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]
    lib.WebPFree.argtypes = [ctypes.c_void_p]
    width, height = ctypes.c_int(), ctypes.c_int()
    pixels = lib.WebPDecodeRGBA(data, len(data), ctypes.byref(width), ctypes.byref(height))
    if not pixels:
        raise ValueError("Invalid WebP layer")
    try:
        return width.value, height.value, ctypes.string_at(pixels, width.value * height.value * 4)
    finally:
        lib.WebPFree(pixels)


def extract(page: str, figure: str, folder: Path, canvas: tuple[int, int]) -> dict:
    """Write folder/layers/<id>.png and folder/source.json for one figure of the page."""
    decoder = json.JSONDecoder()

    def constant(name):
        return decoder.raw_decode(page[page.index(name + "=") + len(name) + 1:])[0][figure]

    pictures, order, stats = constant("const IM"), constant(",META"), constant(",STAT")
    (folder / "layers").mkdir(parents=True, exist_ok=True)
    layers = []
    for item in order:
        name, picture = item["id"], pictures[item["id"]]
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name):
            raise ValueError(f"Invalid layer id {name!r}")
        kind, _, payload = picture["s"].partition(";base64,")
        data = base64.b64decode(payload)
        width, height, rgba = _webp(data) if kind == "data:image/webp" else images.read_png(data)
        (folder / "layers" / f"{name}.png").write_bytes(images.png(width, height, rgba))
        layers.append({"id": name, "box": [*picture["b"], width, height], "file": f"layers/{name}.png"})
    source = {"canvas": list(canvas), "layers": layers, "stats": {k: stats[k] for k in STATS}}
    (folder / "source.json").write_text(json.dumps(source, indent=1))
    return source


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page", type=Path)
    parser.add_argument("figure", help="key of the figure inside the page")
    parser.add_argument("output", type=Path)
    parser.add_argument("--canvas", type=int, nargs=2, default=(1086, 1448), metavar=("WIDTH", "HEIGHT"))
    args = parser.parse_args()
    result = extract(args.page.read_text(), args.figure, args.output, tuple(args.canvas))
    print(len(result["layers"]), "layers")
