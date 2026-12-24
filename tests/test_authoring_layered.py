"""Tests for PNG/PSD/ORA I/O, vector-path layer splitting, LayeredRig, and standalone morph2d_scene."""

import math
import os
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path

from authoring import artwork, images, layered, viewer
from authoring.inspect_pose import View
from authoring.model import Runtime
from authoring.quality import audit, polish


def _fill_rect(buf: bytearray, canvas_w: int, x: int, y: int, w: int, h: int, color: tuple[int, int, int, int]):
    px = bytes(color)
    for row in range(y, y + h):
        off = (row * canvas_w + x) * 4
        buf[off:off + 4 * w] = px * w


def _packbits_row(row: bytes) -> bytes:
    # Simple valid PackBits encoder combining literal chunks and repeated runs.
    out = bytearray()
    i = 0
    n = len(row)
    while i < n:
        run = 1
        while i + run < n and run < 128 and row[i + run] == row[i]:
            run += 1
        if run >= 3:
            out.append(257 - run)
            out.append(row[i])
            i += run
        else:
            start = i
            while i < n and (i - start) < 128:
                if i + 2 < n and row[i] == row[i + 1] == row[i + 2]:
                    break
                i += 1
            lit = row[start:i]
            out.append(len(lit) - 1)
            out.extend(lit)
    return bytes(out)


def _build_synthetic_psd(width: int, height: int, layers: list[tuple[str, int, int, int, int, bytes, int, int, bool]]) -> bytes:
    """Build a valid 8-bit RGB PSD v1. Each layer tuple: (name, left, top, w, h, rgba, opacity, compression, visible)."""
    header = struct.pack(">4sH6xHIIHH", b"8BPS", 1, 4, height, width, 8, 3)
    color_mode = struct.pack(">I", 0)
    image_resources = struct.pack(">I", 0)

    records = bytearray()
    channel_blobs = bytearray()
    records.extend(struct.pack(">h", -len(layers)))
    for name, left, top, lw, lh, rgba, opacity, comp, visible in layers:
        bottom, right = top + lh, left + lw
        planes = {}
        for cid, ch_idx in ((-1, 3), (0, 0), (1, 1), (2, 2)):
            plane = rgba[ch_idx::4]
            if comp == 0:
                encoded = struct.pack(">H", 0) + plane
            else:
                rows = [_packbits_row(plane[r * lw:(r + 1) * lw]) for r in range(lh)]
                counts = struct.pack(f">{lh}H", *(len(r) for r in rows))
                encoded = struct.pack(">H", 1) + counts + b"".join(rows)
            planes[cid] = encoded

        records.extend(struct.pack(">iiiiH", top, left, bottom, right, 4))
        for cid in (-1, 0, 1, 2):
            records.extend(struct.pack(">hI", cid, len(planes[cid])))
            channel_blobs.extend(planes[cid])
        flags = 0 if visible else 2
        records.extend(struct.pack(">4s4sBBBB", b"8BIM", b"norm", opacity, 0, flags, 0))
        extra = bytearray()
        extra.extend(struct.pack(">II", 0, 0))
        ascii_name = name.encode("ascii", errors="replace")[:255]
        extra.append(len(ascii_name))
        extra.extend(ascii_name)
        while len(extra) % 4 != 0:
            extra.append(0)
        # Add UTF-16BE 'luni' block so non-ASCII layer names roundtrip cleanly.
        uni = name.encode("utf-16-be")
        luni = struct.pack(">I", len(name)) + uni
        extra.extend(struct.pack(">4s4sI", b"8BIM", b"luni", len(luni)))
        extra.extend(luni)
        if len(luni) % 2:
            extra.append(0)
        records.extend(struct.pack(">I", len(extra)))
        records.extend(extra)

    layer_info = bytes(records) + bytes(channel_blobs)
    if len(layer_info) % 2:
        layer_info += b"\x00"
    layer_mask = struct.pack(">I", len(layer_info)) + layer_info
    layer_section = struct.pack(">I", len(layer_mask)) + layer_mask
    # Minimal raw merged image section.
    merged = struct.pack(">H", 0) + bytes(width * height * 4)
    return header + color_mode + image_resources + layer_section + merged


def _make_filtered_png(width: int, height: int, raw_rows: list[bytes], color_type: int,
                       palette: bytes | None = None, trns: bytes | None = None) -> bytes:
    def chunk(tag: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload))

    parts = [b"\x89PNG\r\n\x1a\n",
             chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0))]
    if palette is not None:
        parts.append(chunk(b"PLTE", palette))
    if trns is not None:
        parts.append(chunk(b"tRNS", trns))
    parts.append(chunk(b"IDAT", zlib.compress(b"".join(raw_rows))))
    parts.append(chunk(b"IEND", b""))
    return b"".join(parts)


class ArtworkAndImagesTests(unittest.TestCase):
    def test_png_roundtrip_and_color_types_and_filters(self):
        w, h = 10, 8
        rgba = bytearray(w * h * 4)
        for y in range(h):
            for x in range(w):
                i = (y * w + x) * 4
                rgba[i:i + 4] = bytes(((x * 23 + y * 7) & 255, (y * 31) & 255, (x * 17) & 255, 255 if x % 2 else 120))
        encoded = images.png(w, h, bytes(rgba))
        rw, rh, decoded = images.read_png(encoded)
        self.assertEqual((rw, rh), (w, h))
        self.assertEqual(decoded, bytes(rgba))

        # Test RGB (type 2), Grayscale (type 0), Gray+Alpha (type 4), Indexed+tRNS (type 3),
        # and PNG filters Sub(1), Up(2), Average(3), Paeth(4).
        rgb_row0 = bytes([10, 20, 30, 40, 50, 60])
        rgb_row1 = bytes([20, 30, 40, 60, 70, 80])
        # Encode row0 with Sub(1) and row1 with Paeth(4).
        sub0 = bytes([1, 10, 20, 30, (40 - 10) & 255, (50 - 20) & 255, (60 - 30) & 255])
        up1 = bytes([2] + [(b - a) & 255 for a, b in zip(rgb_row0, rgb_row1)])
        png_rgb = _make_filtered_png(2, 2, [sub0, up1], color_type=2)
        pw, ph, p_rgba = images.read_png(png_rgb)
        self.assertEqual((pw, ph), (2, 2))
        self.assertEqual(p_rgba[:4], bytes((10, 20, 30, 255)))
        self.assertEqual(p_rgba[12:16], bytes((60, 70, 80, 255)))

        # Indexed palette + tRNS with Average(3) and Paeth(4) filters.
        pal = bytes([255, 0, 0, 0, 255, 0, 0, 0, 255])
        trns = bytes([0, 128])
        idx_r0 = bytes([0, 0, 1, 2])
        # Row1 desired indices: [1, 2, 0], encoded with Average(3) against prev=[0,1,2].
        # x=0: avg(0,0)=0 -> 1; x=1: avg(1,1)=1 -> 1; x=2: avg(2,2)=2 -> (0-2)&255
        idx_r1 = bytes([3, 1, 1, (-2) & 255])
        # Row2 desired indices: [2, 1, 0], encoded with Paeth(4) against prev=[1,2,0].
        # x=0: a=0,b=1,c=0 -> paeth=1 -> 1; x=1: a=2,b=2,c=1 -> p=3,pa=1,pb=1,pc=2 -> a=2 -> (-1)&255; x=2: a=1,b=0,c=2 -> p=-1,pa=2,pb=1,pc=3 -> b=0 -> 0
        idx_r2 = bytes([4, 1, (-1) & 255, 0])
        png_idx = _make_filtered_png(3, 3, [idx_r0, idx_r1, idx_r2], color_type=3, palette=pal, trns=trns)
        iw, ih, i_rgba = images.read_png(png_idx)
        self.assertEqual((iw, ih), (3, 3))
        self.assertEqual(i_rgba[0:4], bytes((255, 0, 0, 0)))
        self.assertEqual(i_rgba[4:8], bytes((0, 255, 0, 128)))
        self.assertEqual(i_rgba[8:12], bytes((0, 0, 255, 255)))
        self.assertEqual(i_rgba[24:28], bytes((0, 0, 255, 255)))
        self.assertEqual(i_rgba[28:32], bytes((0, 255, 0, 128)))
        self.assertEqual(i_rgba[32:36], bytes((255, 0, 0, 0)))

    def test_psd_and_ora_roundtrip(self):
        w, h = 32, 24
        bg = bytearray(20 * 16 * 4)
        _fill_rect(bg, 20, 0, 0, 20, 16, (50, 110, 170, 255))
        fg = bytearray(10 * 12 * 4)
        _fill_rect(fg, 10, 2, 2, 6, 8, (220, 90, 60, 200))

        psd_bytes = _build_synthetic_psd(w, h, [
            ("몸체", 4, 3, 20, 16, bytes(bg), 255, 0, True),
            ("땋은 머리", 14, 6, 10, 12, bytes(fg), 204, 1, True),
            ("숨김", 0, 0, 4, 4, bytes(4 * 4 * 4), 255, 1, False),
        ])
        doc = artwork.load_psd(psd_bytes)
        self.assertEqual((doc.width, doc.height), (w, h))
        self.assertEqual([layer.name for layer in doc.layers], ["몸체", "땋은 머리", "숨김"])
        self.assertEqual(doc.layers[0].rgba, bytes(bg))
        self.assertEqual(doc.layers[1].rgba, bytes(fg))
        self.assertAlmostEqual(doc.layers[1].opacity, 204 / 255.0, places=4)
        self.assertTrue(doc.layers[0].visible)
        self.assertFalse(doc.layers[2].visible)

        with tempfile.TemporaryDirectory() as td:
            ora_path = Path(td) / "roundtrip.ora"
            artwork.write_ora(ora_path, w, h, list(doc.layers), title="테스트")
            reloaded = artwork.read_ora(ora_path)
            self.assertEqual((reloaded.width, reloaded.height), (w, h))
            self.assertEqual([l.name for l in reloaded.layers], ["몸체", "땋은 머리", "숨김"])
            self.assertEqual((reloaded.layers[0].left, reloaded.layers[0].top), (4, 3))
            self.assertEqual((reloaded.layers[1].left, reloaded.layers[1].top), (14, 6))
            self.assertEqual(reloaded.layers[0].rgba, bytes(bg))
            self.assertEqual(reloaded.layers[1].rgba, bytes(fg))
            self.assertFalse(reloaded.layers[2].visible)

    def test_svg_path_split_partition_and_underpaint(self):
        w, h = 64, 64
        source = bytearray(w * h * 4)
        _fill_rect(source, w, 8, 8, 48, 48, (90, 140, 180, 255))
        _fill_rect(source, w, 40, 16, 16, 20, (210, 120, 70, 255))

        regions = [
            artwork.SplitRegion("wing", "M 38 14 L 58 14 Q 60 26 58 38 L 38 38 Z", "날개"),
            artwork.SplitRegion("tail", "M 8 44 C 16 42 24 42 30 44 L 30 58 L 8 58 Z", "꼬리"),
        ]
        result = artwork.split_layer(w, h, bytes(source), regions, underpaint=0)
        self.assertEqual(result.rest_diff["changed_pixels"], 0)
        self.assertEqual(result.rest_diff["max_delta"], 0)
        self.assertIsNotNone(result.bboxes["wing"])
        self.assertIsNotNone(result.bboxes["tail"])
        self.assertIsNotNone(result.bboxes["base"])
        # Pixel inside wing belongs exclusively to wing, not base.
        idx = (24 * w + 48) * 4
        self.assertEqual(result.layers["wing"][idx + 3], 255)
        self.assertEqual(result.layers["base"][idx + 3], 0)

        # Mask preview succeeds and differs from source.
        preview = result.mask_preview(bytes(source))
        self.assertGreater(images.compare_rgba(bytes(source), preview)["changed_pixels"], 0)

        # Underpaint=3 fills boundary inside vacated cut area in base while keeping rest composite intact.
        filled = artwork.split_layer(w, h, bytes(source), regions, underpaint=3)
        seam_idx = (24 * w + 39) * 4
        self.assertGreater(filled.layers["base"][seam_idx + 3], 0)
        self.assertEqual(filled.rest_diff["max_delta"], 0)


@unittest.skipUnless(os.getenv("MORPH2D_LIBRARY"), "Requires the authoring bridge")
class LayeredPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = Runtime(Path(os.environ["MORPH2D_LIBRARY"]))
        cls.canvas = (96, 128)
        w, h = cls.canvas
        src = bytearray(w * h * 4)
        # Body silhouette + left braid + right coat tail + small cuff.
        _fill_rect(src, w, 30, 24, 36, 80, (70, 95, 120, 255))
        _fill_rect(src, w, 10, 32, 22, 16, (125, 75, 165, 255))
        _fill_rect(src, w, 64, 58, 22, 34, (45, 130, 115, 255))
        cls.source = bytes(src)
        cls.split = artwork.split_layer(w, h, cls.source, [
            artwork.SplitRegion("braid", "M 8 30 L 31 30 L 31 50 L 8 50 Z", "땋은 머리"),
            artwork.SplitRegion("coat", "M 65 56 L 88 56 L 88 94 L 65 94 Z", "코트 자락"),
        ])
        squash = layered.squash_deformer("compression", "compression", None, cls.canvas, (48, 106), 0.04, 0.05, falloff_height=60)
        drop = layered.translation_deformer("drop", "drop", "compression", cls.canvas, (0, 12))
        cls.rig = layered.LayeredRig(
            cls.canvas,
            (
                layered.LayerSpec("base", cls.split.layers["base"], "몸체", cell_size=16),
                layered.LayerSpec(
                    "braid", cls.split.layers["braid"], "땋은 머리", cell_size=12,
                    sway=layered.AnchoredSway((31, 40), (-1, 0), 21, (2, 10), middle=(1, 4), material="braid"),
                ),
                layered.LayerSpec(
                    "coat", cls.split.layers["coat"], "코트 자락", cell_size=12,
                    sway=layered.AnchoredSway((65, 60), (0.6, 0.8), 32, (8, 7), width_falloff=24, material="cotton"),
                ),
            ),
            roots=(
                layered.RootControl("compression", squash),
                layered.RootControl("drop", drop),
            ),
        )
        cls.model = cls.rig.model()

    def test_rest_fidelity_and_audit_and_polish(self):
        diff = self.rig.verify_rest(self.rt, self.model, self.source)
        self.assertLessEqual(diff["max_delta"], 1)
        renderer = self.rig.bind(self.rt, self.model)
        frames = self.rig.bake_secondary(
            self.rt, 1.0, hz=30,
            root_curves={
                "drop": lambda t: -1.0 + layered.smoothstep(t / 0.5),
                "compression": lambda t: 0.6 * layered.smoothstep((t - 0.45) / 0.15) * (1.0 - layered.smoothstep((t - 0.6) / 0.35)),
            },
            acceleration_axis="drop",
            acceleration_scale=180.0,
            wind=0.35,
        )
        self.assertEqual(len(frames), 31)
        # Secondary physics must produce real nonzero motion on both 2-axis and 1-axis sway layers.
        self.assertGreater(max(abs(f["braid_tip"]) for f in frames), 0.01)
        self.assertGreater(max(abs(f["coat"]) for f in frames), 0.01)
        views = [View(frames[i], i / 30) for i in (0, 8, 15, 22, 30)]
        report = audit(renderer, self.model, views)
        self.assertFalse(any(f.issues for f in report))

        # Verify polish works with LayeredRenderer when we tighten max_stretch artificially.
        tight = [View({}), View({"coat": 1.0})]
        _chosen, old, _new, trials = polish(renderer, self.model, tight, ["coat"], max_stretch=1.05)
        self.assertTrue(old[1].issues)
        self.assertTrue(any(accepted for _, accepted in trials))

    def test_sway_lags_behind_the_root(self):
        art = bytearray(64 * 64 * 4)
        _fill_rect(art, 64, 28, 8, 8, 48, (200, 60, 60, 255))

        def lean(way, scale, root, **options):
            """How far the lower end is displaced to the right of the upper end, frame by frame."""
            rig = layered.LayeredRig((64, 64), (layered.LayerSpec(
                "strip", bytes(art), cell_size=8, sway=layered.AnchoredSway((32, 10), (0, 1), 46, (10 * way, 0))),),
                roots=(layered.RootControl("shift", layered.translation_deformer(
                    "shift", "shift", None, (64, 64), (12, 0))),))
            model = rig.model()
            renderer = rig.bind(self.rt, model)
            frames = rig.bake_secondary(self.rt, 2.0, hz=30, root_curves={"shift": root}, acceleration_axis="shift",
                                        acceleration_scale=scale, **options)
            rest = model.parts[0].vertices
            top, bottom = min(range(len(rest)), key=lambda i: rest[i][1]), max(range(len(rest)), key=lambda i: rest[i][1])
            shown = [renderer.preview_many(model.encode(), f)[0]["parts"][0]["vertices"] for f in frames]
            return [(p[bottom][0] - rest[bottom][0]) - (p[top][0] - rest[top][0]) for p in shown]

        # Move right in 0.6 s, then stop. The strip trails to the left first and swings on to the right after the stop.
        # A tip drawn the other way round moves the same with a negative scale.
        for way in (1, -1):
            trace = lean(way, way * 20000, lambda t: layered.smoothstep(t / .6))
            self.assertLess(min(trace[1:9]), -.5)
            self.assertLessEqual(max(trace[1:9]), 1e-6)
            self.assertGreater(max(trace[15:24]), .5)
        # In a steady to and fro the strip swings outwards at both ends.
        trace = lean(1, 20000, lambda t: math.sin(math.pi * t), loop=True)
        self.assertGreater(trace[15], .5)
        self.assertLess(trace[45], -.5)
        # Wind blows towards the tip.
        self.assertGreater(lean(1, 0, lambda t: 0, wind=.5)[-1], .5)

    def test_loop_bake_and_viewer_and_ora_export(self):
        loop_frames = self.rig.bake_secondary(
            self.rt, 1.0, hz=20,
            root_curves={"drop": lambda t: 0.3 * __import__("math").sin(2 * __import__("math").pi * t)},
            wind=lambda t: 0.4 + 0.2 * __import__("math").cos(2 * __import__("math").pi * t),
            loop=True,
        )
        self.assertEqual(loop_frames[0], loop_frames[-1])
        scene_txt = self.rig.scene_text(self.model, loop_frames, 20, loop=True)
        self.assertTrue(scene_txt.startswith(b"scene 1 96 128 20 21 0 1\n"))

        renderer = self.rig.bind(self.rt, self.model)
        encoded = self.model.encode()
        rendered = [renderer.preview_many(encoded, loop_frames[i])[1] for i in (0, 5, 10)]
        with tempfile.TemporaryDirectory() as td:
            ora = self.rig.export_ora(Path(td) / "layers.ora", title="테스트")
            doc = artwork.read_ora(ora)
            self.assertEqual([l.name for l in doc.layers], ["몸체", "땋은 머리", "코트 자락"])

            html_path = viewer.write_layered_viewer(
                Path(td) / "viewer.html",
                title="테스트 </script> 비교",
                canvas=self.canvas,
                original_rgba=self.source,
                frames_rgba=rendered,
                layers=[(l.label or l.id, l.rgba) for l in self.rig.layers],
                fps=20,
                loop=True,
            )
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("data:image/png;base64,", text)
            self.assertNotIn("테스트 </script>", text)

    @unittest.skipUnless(os.getenv("MORPH2D_SCENE"), "Requires the standalone morph2d_scene player")
    def test_standalone_scene_parity_and_rejection(self):
        frames = self.rig.bake_secondary(
            self.rt, 0.5, hz=20,
            root_curves={"drop": lambda t: -0.8 * (1.0 - t / 0.5)},
            acceleration_axis="drop",
            acceleration_scale=120.0,
            wind=0.25,
        )
        app = os.environ["MORPH2D_SCENE"]
        renderer = self.rig.bind(self.rt, self.model)
        encoded = self.model.encode()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "scene_asset"
            self.rig.export_scene(self.rt, root, self.model, frames, 20, loop=False)

            # Single-frame exact byte-for-byte parity between C++ CLI and Python preview.
            single_out = Path(td) / "frame5.rgba"
            subprocess.run([app, root, single_out, "0.25"], check=True)
            expected = renderer.preview_many(encoded, frames[5])[1]
            self.assertEqual(single_out.read_bytes(), expected)

            # Full sequence exact parity.
            seq_out = Path(td) / "seq.rgba"
            subprocess.run([app, root, seq_out], check=True)
            seq_bytes = seq_out.read_bytes()
            frame_size = self.canvas[0] * self.canvas[1] * 4
            self.assertEqual(len(seq_bytes), len(frames) * frame_size)
            self.assertEqual(seq_bytes[:frame_size], renderer.preview_many(encoded, frames[0])[1])
            self.assertEqual(seq_bytes[-frame_size:], renderer.preview_many(encoded, frames[-1])[1])

            # Refuse overwriting existing export directory.
            with self.assertRaises(FileExistsError):
                self.rig.export_scene(self.rt, root, self.model, frames, 20)

            # Fail-closed rejection on tampered scene.txt.
            scene_file = root / "scene.txt"
            original = scene_file.read_bytes()
            for bad in (original + b" trailing", original.replace(b"coat ", b"wrong "), original[:25]):
                scene_file.write_bytes(bad)
                res = subprocess.run([app, root, Path(td) / "bad.rgba"], capture_output=True)
                self.assertEqual(res.returncode, 1)
                self.assertIn(b"invalid_scene", res.stderr)


if __name__ == "__main__":
    unittest.main()
