"""Compare in-memory previews with a separately built, SDK-only player."""

import argparse
import json
from pathlib import Path
import subprocess

from .flag import flag
from .model import ModelError, Runtime


def compare(before, after, diff_path):
    meta, pixels = before
    replay, saved = after
    if len(pixels) != len(saved) or len(meta["parts"]) != len(replay["parts"]):
        raise AssertionError("Different frame size or part count")
    first_part = None
    max_error = 0
    for a, b in zip(meta["parts"], replay["parts"], strict=True):
        if a != b and first_part is None:
            first_part = (a["id"], b["id"])
        for p, q in zip(a["vertices"], b["vertices"], strict=True):
            max_error = max(max_error, abs(p[0] - q[0]), abs(p[1] - q[1]))
    if meta != replay or pixels != saved:
        diff = bytes(abs(x-y) for x, y in zip(pixels, saved, strict=True))
        first_pixel = next((i // 4 for i, d in enumerate(diff) if d), None)
        diff_path.write_bytes(diff)
        raise AssertionError(f"{first_part=} {max_error=} {first_pixel=} max_rgba={max(diff)} {diff_path=}")
    return {"max_vertex_error": max_error, "max_rgba_error": 0, "order": [p["id"] for p in meta["parts"]]}


def verify(runtime, player, output):
    output.mkdir(parents=True, exist_ok=True)
    model = flag()
    data = model.encode()
    fixture = Path(__file__).resolve().parents[1] / "examples" / "flag.m2d"
    if data != fixture.read_bytes().replace(b"\r\n", b"\n"):
        raise AssertionError("Export differs from the v1 reference asset")
    previews = {x: runtime.preview(data, "bend", x) for x in (-1, -.5, 0, .5, 1)}
    asset = output / "flag.m2d"
    runtime.export(model, asset)
    report = []
    for (value, preview), top in zip(previews.items(), (8, 12, 16, 20, 24), strict=True):
        frame = output / f"bend-{value}.rgba"
        proc = subprocess.run([player, asset, "bend", str(value), frame], check=True, capture_output=True)
        after = json.loads(proc.stdout), frame.read_bytes()
        result = compare(preview, after, frame.with_suffix(".diff.rgba"))
        if after[0]["parts"][1]["vertices"] != [[16, 16], [80, top], [80, top+32], [16, 48]]:
            raise AssertionError(f"Wrong coordinates at bend={value}")
        report.append({"bend": value, **result})

    model.parts[1].texture = "lost"
    try:
        runtime.export(model, asset)
    except ModelError as exc:
        if exc.diagnostic["code"] != "missing_reference" or asset.read_bytes() != data:
            raise AssertionError("Failed export changed previous asset") from exc
    else:
        raise AssertionError("Invalid asset accepted")
    bad = output / "invalid.m2d"
    bad.write_bytes(model.encode())
    proc = subprocess.run([player, bad, "bend", "0", output / "invalid.rgba"], capture_output=True)
    if proc.returncode != 1 or json.loads(proc.stdout)["error"]["code"] != "missing_reference":
        raise AssertionError("Player did not reject invalid reference")
    text = json.dumps(report, indent=2)
    (output / "comparison.json").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("library", type=Path)
    parser.add_argument("player", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    verify(Runtime(args.library), args.player.resolve(), args.output)
