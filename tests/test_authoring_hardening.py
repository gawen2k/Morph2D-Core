import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

from authoring import artwork as art, layered as rig
from authoring.model import Runtime
from test_authoring_layered import _build_synthetic_psd


class ArtworkTests(unittest.TestCase):
    def test_arc_rejected_and_patch_preserves_front(self):
        with self.assertRaises(ValueError):
            art.parse_svg_path("M0 0 L10 0 A5 5 0 0 1 10 10 5 5 0 0 1 0 10 Z")
        pixels = bytes([20, 30, 50, 255, 80, 90, 40, 120])
        donor = bytes([100, 150, 80, 255])*2
        cut = art.split_layer(2, 1, pixels, [art.SplitRegion("p", "M0 0H2V1H0Z")],
                              underpaint=2, patches={"p": donor})
        self.assertEqual(cut.layers["base"], donor[:4]+bytes(4))
        self.assertEqual(cut.rest_diff["max_delta"], 0)

    def test_psd_mask_offset(self):
        # Two pixels with a one-pixel mask at x=1 and a black exterior.
        data = bytearray(_build_synthetic_psd(2, 1, [
            ("a", 0, 0, 2, 1, bytes([255])*8, 255, 0, True)]))
        blend = data.index(b"8BIMnorm")
        end = 42 + struct.unpack_from(">I", data, 38)[0]
        mask = struct.pack(">iiiiBBxx", 0, 1, 1, 2, 0, 0)
        data[end:end] = bytes([0, 0, 127, 0])
        for pos, increment in [(34, 30), (38, 30), (blend+12, 20)]:
            struct.pack_into(">I", data, pos, struct.unpack_from(">I", data, pos)[0]+increment)
        data[blend+16:blend+20] = struct.pack(">I", 20)+mask
        data[60:62] = struct.pack(">H", 5)
        data[blend:blend] = struct.pack(">hI", -2, 3)
        self.assertEqual(art.load_psd(data).layers[0].rgba[3::4], bytes([0, 127]))

    def test_psd_clipping_and_blends(self):
        psd = _build_synthetic_psd(1, 1, [
            ("base", 0, 0, 1, 1, bytes([128]*4), 255, 0, True),
            ("top", 0, 0, 1, 1, bytes([128, 128, 128, 255]), 255, 1, True)])
        pos = psd.rindex(b"8BIMnorm")+4
        for mode, value in [(b"mul ", 64), (b"scrn", 192)]:
            doc = art.load_psd(psd[:pos]+mode+bytes([255, 1])+psd[pos+6:])
            self.assertEqual(doc.composite(), bytes([value]*3+[128]))


@unittest.skipUnless(os.getenv("MORPH2D_LIBRARY"), "Requires bridge")
class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.rt = Runtime(Path(os.environ["MORPH2D_LIBRARY"]))
        self.red = bytes([255, 0, 0, 255])*144

    def test_draw_order_and_opacity(self):
        r = rig.LayeredRig((12, 12), (rig.LayerSpec("red", self.red, order=2, opacity=.5),
                                     rig.LayerSpec("blue", bytes([0, 0, 255, 255])*144)))
        self.assertEqual(r.verify_rest(self.rt, r.model())["max_delta"], 0)
        with tempfile.TemporaryDirectory() as td:
            doc = art.read_ora(r.export_ora(Path(td)/"a.ora"))
            self.assertEqual(doc.composite()[:4], bytes([128, 0, 127, 255]))

    def test_contour_and_wrap(self):
        pixels = bytearray(64*64*4)
        pixels[:4] = pixels[-4:] = self.red[:4]
        root = rig.RootControl("spin", rig.rotation_deformer("turn", "spin", None, (32, 32), 180),
                               mode="wrap")
        r = rig.LayeredRig((64, 64), (rig.LayerSpec("ink", bytes(pixels), contour=True),), (root,))
        model = r.model()
        self.assertLess(len(model.parts[0].triangles), 72)
        self.assertEqual(r.verify_rest(self.rt, model)["max_delta"], 0)
        render = r.bind(self.rt, model)
        self.assertEqual(render.preview_many(model.encode(), {"spin": 2.25}),
                         render.preview_many(model.encode(), {"spin": .25}))

    def test_full_duration_and_short_loop(self):
        sway = rig.AnchoredSway((0, 0), (0, 1), 12, (2, 0))
        r = rig.LayeredRig((12, 12), (rig.LayerSpec("cloth", self.red, sway=sway),))
        for duration, loop in [(120, False), (60, True), (120, True), (.1, True)]:
            frames = r.bake_secondary(self.rt, duration, hz=120, loop=loop, wind=.3)
            self.assertEqual(len(frames), int(duration*120)+1)
            if loop:
                self.assertEqual(frames[0], frames[-1])
                self.assertAlmostEqual(frames[-2]["cloth"], frames[0]["cloth"], places=5)

    @unittest.skipUnless(os.getenv("MORPH2D_SCENE"), "Requires CLI")
    def test_exact_maximum(self):
        hi = 1.123456789
        root = rig.RootControl("x", rig.translation_deformer("x", "x", None, (12, 12), (1, 0)), maximum=hi)
        r = rig.LayeredRig((12, 12), (rig.LayerSpec("ink", self.red),), (root,))
        with tempfile.TemporaryDirectory() as td:
            scene = r.export_scene(self.rt, Path(td)/"scene", r.model(), [{}, {"x": hi}], 30)
            subprocess.run([os.environ["MORPH2D_SCENE"], scene, Path(td)/"out"], check=True)
