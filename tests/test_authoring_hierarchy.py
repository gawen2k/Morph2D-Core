import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from authoring.hierarchy import hierarchy
from authoring.model import ModelError, Runtime
from authoring.project import Project


@unittest.skipUnless(os.getenv("MORPH2D_LIBRARY") and os.getenv("MORPH2D_PLAYER"),
                     "Run CTest with MORPH2D_AUTHORING and Python3_EXECUTABLE")
class HierarchyTests(unittest.TestCase):
    def setUp(self):
        self.runtime = Runtime(Path(os.environ["MORPH2D_LIBRARY"]))
        self.model = hierarchy()
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_export_and_replay(self):
        project = Project.create(self.root / "rig.m2project", self.runtime, self.model)
        asset = self.root / "rig.m2d"
        self.assertEqual(project.summary()["axes"], self.model.axes)
        project.export(1, asset)
        fixture = Path(__file__).resolve().parents[1] / "examples" / "hierarchy.m2d"
        self.assertEqual(asset.read_text(), fixture.read_text())
        pixels = self.root / "render.rgba"
        for tilt in (-30, 0, 30):
            for bend in (-1, 0, 1):
                with self.subTest(tilt=tilt, bend=bend):
                    values = {"tilt": tilt, "bend": bend}
                    preview = project.preview(1, values)
                    info = subprocess.check_output([os.environ["MORPH2D_PLAYER"], asset,
                                                    "bend", str(bend), "tilt", str(tilt), pixels])
                    self.assertEqual(preview, (json.loads(info), pixels.read_bytes()))
                    self.assertEqual(preview[0]["parameters"], values)
                    pole, cloth = (part["vertices"] for part in preview[0]["parts"])
                    for x, y in pole + cloth:
                        self.assertTrue(0 <= x < 160 and 0 <= y < 144)
                    self.assertEqual(pole[4], cloth[0])
                    self.assertEqual(pole[7], cloth[5])
                    angle = math.radians(tilt)
                    for i, (x, y) in enumerate(cloth):
                        dx = 16 * (i % 5)
                        dy = -56 + 32 * (i // 5) + bend * (0, -5, 3, 10, 14)[i % 5]
                        self.assertAlmostEqual(x, 56 + dx*math.cos(angle) - dy*math.sin(angle))
                        self.assertAlmostEqual(y, 100 + dx*math.sin(angle) + dy*math.cos(angle))

    def test_default_interpolation_and_warnings(self):
        data = self.model.encode()
        info, _ = self.runtime.preview(data, "bend", 0.5)
        self.assertEqual(info["parts"][1]["vertices"][4], [120, 51])
        info, _ = self.runtime.preview_many(data, {"bend": 3, "tilt": -45})
        self.assertEqual(info["parameters"], {"bend": 1, "tilt": -30})
        self.assertEqual([w["target"] for w in info["warnings"]], ["bend", "tilt"])
        with self.assertRaises(ModelError) as error:
            self.runtime.preview_many(data, {"tilt": 15, "missing": 0})
        self.assertEqual(error.exception.diagnostic["code"], "unknown_parameter")

    def test_draw_switch_and_mask(self):
        model = self.model
        cloth = model.bindings[1]
        cloth.axis = "tilt"
        cloth.switches = [(10, "metal", -1)]
        cloth.opacity = .5
        info, _ = self.runtime.preview_many(model.encode(), {"tilt": 10})
        self.assertEqual(info["parts"][0]["id"], "cloth")
        self.assertEqual(info["parts"][0]["texture"], "metal")
        cloth.mask = "pole"
        info, pixels = self.runtime.preview_many(model.encode(), {})
        self.assertEqual([p["id"] for p in info["parts"]], ["cloth"])
        self.assertEqual(pixels[(48*160+57)*4+3], 128)
        self.assertEqual(pixels[(48*160+58)*4+3], 0)

    def test_bad_grid_and_cycle(self):
        wave, turn = self.model.deformers
        turn.parent = wave.id
        with self.assertRaises(ModelError) as error:
            self.runtime.preview_many(self.model.encode(), {})
        self.assertEqual(error.exception.diagnostic["code"], "parent_cycle")
        wave.samples[0].offsets.pop()
        with self.assertRaises(ValueError):
            self.model.encode()
