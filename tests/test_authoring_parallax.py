"""Parallax portrait rig conversion on small procedurally drawn layers."""

import base64
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from authoring import images, parallax, parallax_page
from authoring.model import Runtime

CANVAS = (360, 480)
STATS = {
    "head": [100, 60, 260, 300],
    "eyes": [{"cx": 145, "cy": 170, "r": 10}, {"cx": 215, "cy": 170, "r": 10}],
    "ear": [92, 160, 110, 210], "nose": [182, 215], "dressTop": 380,
    "mouth": [160, 245, 205, 262],
    "mouths": {"M": [158, 244, 206, 264], "A": [162, 238, 202, 285], "O": [172, 244, 192, 272]},
}
# id, box, colour, shape
LAYERS = [
    ("paper", (0, 0, 360, 480), (240, 236, 228), "full"),
    ("back", (60, 30, 240, 360), (70, 50, 40), "oval"),
    ("neck", (130, 280, 100, 160), (228, 190, 170), "full"),
    ("dress", (20, 370, 320, 110), (60, 80, 140), "full"),
    ("face", (100, 60, 160, 240), (238, 204, 184), "oval"),
    ("nose", (172, 190, 22, 36), (220, 176, 160), "oval"),
    ("mA", (140, 225, 84, 70), (120, 40, 50), "oval"),
    ("mO", (140, 225, 84, 70), (90, 30, 40), "oval"),
    ("lipLower", (160, 254, 44, 12), (200, 110, 110), "oval"),
    ("lipUpper", (160, 244, 44, 12), (190, 90, 100), "oval"),
    ("whiteL", (133, 163, 26, 14), (250, 250, 250), "oval"),
    ("irisL", (140, 160, 14, 18), (70, 100, 60), "full"),
    ("lashL", (130, 158, 32, 6), (30, 20, 20), "full"),
    ("lockL", (70, 90, 50, 250), (90, 60, 45), "stripes"),
    ("fly", (80, 40, 200, 200), (100, 70, 50), "stripes"),
]


def _draw(width, height, colour, shape):
    """A flat shape with a darker checker so that a shift shows in the pixels."""
    out = bytearray(width * height * 4)
    for y in range(height):
        for x in range(width):
            u, v = (x + 0.5) / width * 2 - 1, (y + 0.5) / height * 2 - 1
            inside = (shape == "full" or (shape == "oval" and u * u + v * v <= 1)
                      or (shape == "stripes" and x % 10 < 3))
            if inside:
                shade = 0.85 if (x // 6 + y // 6) % 2 else 1.0
                out[4 * (y * width + x):4 * (y * width + x) + 4] = bytes(
                    [int(colour[0] * shade), int(colour[1] * shade), int(colour[2] * shade), 255])
    return bytes(out)


def _source(folder: Path) -> Path:
    (folder / "layers").mkdir()
    layers = []
    for name, box, colour, shape in LAYERS:
        (folder / "layers" / f"{name}.png").write_bytes(images.png(box[2], box[3], _draw(box[2], box[3], colour, shape)))
        layers.append({"id": name, "box": list(box), "file": f"layers/{name}.png"})
    path = folder / "source.json"
    path.write_text(json.dumps({"canvas": list(CANVAS), "layers": layers, "stats": STATS}))
    return path


def _mirrored(source: dict, folder: Path, target: Path) -> dict:
    """The same picture seen in a mirror. Layer ids keep naming the side of the picture."""
    wide, twin = source["canvas"][0], {"L": "R", "R": "L"}

    def swap(name):
        return name[:-1] + twin[name[-1]] if name[-1] in twin else name

    def flip(box):
        return [wide - box[2], box[1], wide - box[0], box[3]]
    (target / "layers").mkdir()
    layers, st = [], source["stats"]
    for layer in source["layers"]:
        x, y, w, h = layer["box"]
        width, height, rgba = images.read_png((folder / layer["file"]).read_bytes())
        pixels = b"".join(rgba[4 * (r * width + c):4 * (r * width + c) + 4]
                          for r in range(height) for c in reversed(range(width)))
        file = f"layers/{swap(layer['id'])}.png"
        (target / file).write_bytes(images.png(width, height, pixels))
        layers.append({"id": swap(layer["id"]), "box": [wide - x - w, y, w, h], "file": file})
    stats = dict(st, head=flip(st["head"]), ear=flip(st["ear"]), mouth=flip(st["mouth"]),
                 eyes=[dict(eye, cx=wide - eye["cx"]) for eye in reversed(st["eyes"])],
                 nose=[wide - st["nose"][0], st["nose"][1]], mouths={k: flip(b) for k, b in st["mouths"].items()})
    return dict(source, layers=layers, stats=stats)


class ParallaxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = Runtime(Path(os.environ["MORPH2D_LIBRARY"]))
        cls.temp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.temp.name)
        source = _source(cls.folder)
        cls.description = parallax.describe(json.loads(source.read_text()), cls.folder, mesh=12)
        (cls.folder / "rig.json").write_text(json.dumps(cls.description))
        cls.rig = parallax.Rig(cls.description)
        cls.full = parallax.convert(cls.rig, grid=16)
        cls.plain = parallax.convert(cls.rig, plain=True, grid=16)
        cls.textures = cls.full.load(cls.folder)
        cls.plain_textures = cls.plain.load(cls.folder)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def error(self, converted, yaw=0.0, pitch=0.0, tilt=0.0, viseme=None):
        info, _ = self.rt.preview_many(converted.model.encode(), converted.parameters(yaw, pitch, tilt, viseme))
        pose = {"yaw": yaw, "pitch": pitch, "tilt": tilt, "say": {viseme: 1.0} if viseme else None}
        return parallax.geometry_error(converted, info, pose), info

    def test_description_names_roles(self):
        kinds = {layer["id"]: layer["kind"] for layer in self.description["layers"]}
        self.assertEqual((kinds["paper"], kinds["dress"], kinds["neck"], kinds["back"], kinds["lockL"], kinds["fly"],
                          kinds["face"]), ("still", "body", "neck", "back", "side", "loose", "head"))
        self.assertEqual([v["id"] for v in self.description["mouth"]["visemes"]], ["a", "o"])
        self.assertEqual(self.rig.layer("irisL")["mask"], {"layer": "whiteL"})
        self.assertEqual(len(self.description["skin"]["outline"]["rows"]), 10)
        with self.assertRaises(ValueError):
            parallax.Rig(dict(self.description, version=2))
        clash = [dict(layer, id="whiteL_mask") if layer["id"] == "lashL" else layer
                 for layer in self.description["layers"]]
        with self.assertRaises(ValueError):
            parallax.convert(parallax.Rig(dict(self.description, layers=clash)), grid=16)

    def test_only_hair_that_lies_on_the_dress_is_held_by_it(self):
        def pinned(back):
            source = json.loads((self.folder / "source.json").read_text())
            box = next(layer for layer in source["layers"] if layer["id"] == "back")["box"]
            with tempfile.TemporaryDirectory() as name:
                _source(Path(name))
                (Path(name) / "layers" / "back.png").write_bytes(images.png(*box[2:], back(*box[2:])))
                made = parallax.describe(source, Path(name), mesh=12)
            return next(layer for layer in made["layers"] if layer["id"] == "back").get("pin")

        def bob(width, height):
            """Hair of the same box that ends above the dress but for one strand of three columns."""
            pixels = bytearray(_draw(width, height, (70, 50, 40), "full"))
            for y in range(height - 40, height):
                pixels[4 * (y * width + 3):4 * (y + 1) * width] = bytes(4 * (width - 3))
            return bytes(pixels)
        self.assertEqual(pinned(lambda width, height: _draw(width, height, (70, 50, 40), "oval")), [170, 340])
        self.assertIsNone(pinned(bob))

    def test_a_mirrored_picture_turns_like_the_mirror_image(self):
        # With a strand on the far side and one below it, which the shared drawing lacks.
        source = json.loads((self.folder / "source.json").read_text())
        spare = {layer["id"]: layer["file"] for layer in source["layers"]}
        for name, box, like in (("under", (225, 120, 50, 250), "lockL"), ("lockR", (245, 80, 50, 250), "lockL")):
            source["layers"].append({"id": name, "box": list(box), "file": spare[like]})
        with tempfile.TemporaryDirectory() as name:
            made = _mirrored(source, self.folder, Path(name))
            seen = parallax.describe(source, self.folder, mesh=12)
            other = parallax.describe(made, Path(name), mesh=12)
            seen, other = parallax.Rig(seen), parallax.Rig(other)
            self.assertAlmostEqual(seen.data["head"]["pivot"][0] + other.data["head"]["pivot"][0], CANVAS[0])
            self.assertEqual(seen.layer("lockL")["hang"], other.layer("lockR")["hang"])
            self.assertEqual(seen.layer("lockR")["hang"], other.layer("lockL")["hang"])
            self.assertEqual(seen.layer("under")["hang"], other.layer("under")["hang"])
            lim = seen.limits
            for yaw, pitch, tilt in ((0, 0, 1), (1, 0, 0), (1, 1, 1), (-1, 1, 1), (1, -1, -1)):
                pose = {"yaw": yaw * lim["yaw"], "pitch": pitch * lim["pitch"], "tilt": tilt * lim["tilt"]}
                back = dict(pose, yaw=-pose["yaw"], tilt=-pose["tilt"])
                for layer, twin in zip(seen.layers, other.layers):
                    x, y, w, h = layer["box"]
                    for px, py in ((x + w * i / 6, y + h * j / 6) for i in range(7) for j in range(7)):
                        a, b = seen.place(layer, px, py, pose), other.place(twin, CANVAS[0] - px, py, back)
                        self.assertLess(math.dist(a, (CANVAS[0] - b[0], b[1])), 1e-6, (layer["id"], pose))
            # The stages between the poses follow the mirrored rules as closely as they follow the others.
            worst = []
            for rig in (seen, other):
                hair = [layer for layer in rig.layers if layer["kind"] == "side"]
                converted = parallax.convert(parallax.Rig(dict(rig.data, layers=hair)), grid=16)
                worst.append([self.error(converted, lim["yaw"] * s, lim["pitch"], lim["tilt"] * s)[0]["max"]
                              for s in ((1, -1) if rig is seen else (-1, 1))])
            for a, b in zip(*worst):
                self.assertAlmostEqual(a, b, delta=.02, msg=worst)

    def test_hidden_mask_source_still_clips_and_turns(self):
        pose = (self.rig.limits["yaw"], 0.0, self.rig.limits["tilt"])
        iris = {(70, 100, 60), (59, 85, 51)}

        def seen(converted, textures, *values):
            info, pixels = self.rt.preview_layered(converted.model.encode(), converted.parameters(*values), textures)
            return {p["id"] for p in info["parts"]}, sum(tuple(pixels[i:i + 3]) in iris for i in range(0, len(pixels), 4))
        for cut in (None, 0.5):
            for plain in (False, True):
                counts = []
                for hidden in (False, True):
                    layers = [dict(layer) for layer in self.description["layers"]]
                    for layer in layers:
                        if layer["id"] == "whiteL":
                            layer["hidden"] = hidden
                        if layer["id"] == "irisL":
                            layer["mask"] = {"layer": "whiteL"} if cut is None else {"layer": "whiteL", "cut": cut}
                    rig = parallax.Rig(dict(self.description, layers=layers))
                    converted = parallax.convert(rig, grid=8, plain=plain)
                    parts, count = seen(converted, converted.load(self.folder), *pose)
                    self.assertEqual("whiteL" in parts, not hidden)
                    counts.append(count)
                self.assertGreater(counts[0], 50, (cut, plain))
                self.assertEqual(counts[0], counts[1], (cut, plain))

    def test_values_the_runtime_would_refuse_stop_the_conversion(self):
        for mesh in (0, -3, 182, 12.5, True):
            with self.assertRaises(ValueError):
                parallax.Rig(dict(self.description, mesh=mesh))
        layers = [dict(layer, mesh=200) if layer["id"] == "face" else layer for layer in self.description["layers"]]
        with self.assertRaises(ValueError):
            parallax.Rig(dict(self.description, layers=layers))
        # 61 tilt keys for 5 pitch keys pass the runtime's 256 samples in one deformer.
        wide = parallax.Rig(dict(self.description, limits={"yaw": 15, "pitch": 10, "tilt": 30}))
        with self.assertRaisesRegex(ValueError, "256"):
            parallax.convert(wide, grid=16, tilt_step=1)
        with self.assertRaisesRegex(ValueError, "tilt_step"):  # refused before any of the keys are worked out
            parallax.convert(wide, grid=16, tilt_step=1e-12)
        # Layers that follow the tilt fully have no such stage, so the step does not matter to them.
        stiff = [layer for layer in self.description["layers"] if layer["kind"] in ("still", "body", "head")]
        stiff = parallax.Rig(dict(self.description, layers=stiff))
        fine, coarse = (parallax.convert(stiff, grid=8, tilt_step=step).summary["most_samples"] for step in (.05, 4))
        self.assertEqual(fine, coarse)
        parallax.convert(wide, grid=16, tilt_step=1, plain=True)

    def source(self, change=lambda layer: layer["box"], shift=0):
        """The drawn layers with their boxes changed; the figure and its measurements shifted sideways."""
        source = json.loads((self.folder / "source.json").read_text())
        for layer in source["layers"]:
            if layer["id"] != "paper":
                layer["box"] = change(layer)
                layer["box"][0] += shift
        source["stats"] = parallax._moved_stats(source["stats"], 1, shift, 0)
        return source

    def test_check_looks_at_hair_and_backdrop(self):
        found = parallax.check(self.rt, self.full, self.textures)
        self.assertEqual(len(found.poses), 15)
        self.assertEqual(found.poses[0], {"yaw": 0, "pitch": 0, "tilt": 0})
        self.assertFalse([issue for issue in found.issues if issue["frame"] == 0])
        self.assertEqual([layer["id"] for layer in found.layers if layer["backdrop"]], ["paper"])
        self.assertLessEqual({layer["id"] for layer in found.layers if layer["judged"]},
                             {"paper", "back", "lockL", "fly"})
        # The room fit measures on outlines is the one the rendered model has.
        room, _ = parallax._reach(self.rig, parallax._outlines(self.source(), self.folder))
        moving = {layer["id"] for layer in self.rig.visible() if layer["kind"] not in ("still", "body")}
        reach = [box for pose in found.found for name, box in pose["reach"].items() if name in moving]
        for side, seen in enumerate((min(b[0] for b in reach), min(b[1] for b in reach),
                                     CANVAS[0] - max(b[2] for b in reach))):
            self.assertAlmostEqual(room[side][0], seen, delta=2.5, msg=parallax.SIDES[side])

    def test_fit_keeps_the_end_poses_inside(self):
        source = self.source()
        result = parallax.fit(source, self.folder, margin=60)
        self.assertLess(result["scale"], 1)
        self.assertLess(result["before"]["left"]["room"], 60)
        self.assertTrue(all(result["after"][side]["room"] >= 59.5 for side in ("left", "top", "right")), result)
        # The dress ends at the lower edge of the canvas. It must not float above it, and needs no room there.
        self.assertEqual(result["cut"], ["bottom"])
        self.assertAlmostEqual(result["shift"][1], CANVAS[1] * (1 - result["scale"]), places=2)
        with tempfile.TemporaryDirectory() as name:
            made = parallax.refit(self.rt, source, self.folder, Path(name), result["scale"], result["shift"])
            self.assertEqual(json.loads((Path(name) / "source.json").read_text()), made)
            self.assertEqual((Path(name) / "layers/paper.png").read_bytes(),
                             (self.folder / "layers/paper.png").read_bytes())
            dress = next(layer for layer in made["layers"] if layer["id"] == "dress")
            self.assertEqual(dress["box"][1] + dress["box"][3], CANVAS[1])
            parallax.Rig(parallax.describe(made, Path(name)))
            again = parallax.fit(made, Path(name), margin=58.5)
            self.assertEqual((again["scale"], again["shift"]), (1, [0, 0]))

    def test_fit_only_moves_a_figure_that_is_small_enough(self):
        source = self.source(shift=15)
        result = parallax.fit(source, self.folder, margin=5)
        self.assertEqual(result["scale"], 1)
        self.assertTrue(result["shift"][0] < 0 and result["shift"][0] % 1 == 0, result)
        with tempfile.TemporaryDirectory() as name:
            made = parallax.refit(self.rt, source, self.folder, Path(name), 1, result["shift"])
            face, box = ([layer for layer in s["layers"] if layer["id"] == "face"][0]["box"] for s in (source, made))
            ink = [(images.bounds(*picture), picture) for picture in (
                images.read_png((folder / "layers/face.png").read_bytes()) for folder in (self.folder, Path(name)))]
            (x0, y0, w, h), (_, _, old) = ink[0]
            (x1, y1, *size), (wide, _, new) = ink[1]
            self.assertEqual((size, box[0] + x1), ([w, h], face[0] + x0 + result["shift"][0]))
            for row in range(h):
                a, b = 4 * ((y0 + row) * face[2] + x0), 4 * ((y1 + row) * wide + x1)
                self.assertEqual(old[a:a + 4 * w], new[b:b + 4 * w])

    def test_fit_refuses_artwork_cut_off_on_both_sides(self):
        source = self.source(lambda layer: [0, 370, 320, 110] if layer["id"] == "dress" else layer["box"])
        wide = [layer for layer in source["layers"] if layer["id"] == "dress"]
        source["layers"].insert(1, dict(wide[0], id="dress2", box=[40, 370, 320, 110]))
        with self.assertRaisesRegex(ValueError, "left and right"):
            parallax.fit(source, self.folder, margin=60)
        self.assertEqual(parallax.fit(source, self.folder, margin=0)["scale"], 1)

    def test_measurements_that_fit_does_not_know_stop_it(self):
        source = self.source()
        source["stats"]["hat"] = [1, 2]
        with self.assertRaisesRegex(ValueError, "hat"):
            parallax.fit(source, self.folder)

    def test_rest_pose_is_the_plain_composite(self):
        data = self.full.model.encode()
        info, pixels = self.rt.preview_layered(data, self.full.parameters(), self.textures)
        self.assertEqual(parallax.geometry_error(self.full, info, {})["max"], 0)
        plain = self.rt.preview_layered(self.plain.model.encode(), self.plain.parameters(), self.plain_textures)[1]
        self.assertEqual(pixels, plain)
        slot = {name: self.textures[i] for i, (name, _, _) in enumerate(self.full.textures)}
        stack = []
        for name, box, _, _ in LAYERS:
            if name in ("mA", "mO"):
                continue
            w, h, rgba = slot[name]
            if name == "irisL":
                rgba = bytearray(rgba)
                for y in range(h):
                    for x in range(w):
                        wx, wy = box[0] + x - 133, box[1] + y - 163
                        seen = 0 <= wx < 26 and 0 <= wy < 14 and slot["whiteL"][2][4 * (wy * 26 + wx) + 3]
                        rgba[4 * (y * w + x) + 3] = 255 if seen else 0
                rgba = bytes(rgba)
            stack.append(images.place(w, h, rgba, *CANVAS, box[0], box[1]))
        expected = images.compose(*CANVAS, stack)
        self.assertEqual(images.compare_rgba(pixels, expected)["changed_pixels"], 0)

    def test_single_axes_follow_the_reference(self):
        lim = self.rig.limits
        for pose in ({"yaw": lim["yaw"]}, {"yaw": -lim["yaw"] / 2}, {"pitch": -lim["pitch"]},
                     {"tilt": lim["tilt"]}, {"tilt": -lim["tilt"] / 2}):
            for converted in (self.full, self.plain):
                error, _ = self.error(converted, **pose)
                self.assertLess(error["max"], 1.0, (pose, error["layers"]))

    def test_combined_poses_need_keys_on_two_axes(self):
        lim = self.rig.limits
        self.assertEqual((self.full.model.encode()[:9], self.plain.model.encode()[:9]), (b"morph2d 3", b"morph2d 2"))
        self.assertEqual((self.full.summary["version"], self.plain.summary["version"]), (3, 2))
        self.assertEqual(self.full.summary["axes"],
                         ["yaw", "pitch", "tilt", "lips", "show_a", "show_o", "mouth_l", "mouth_t", "mouth_r", "mouth_b",
                          "breath", "sway_x", "sway_y", "wind_sin", "wind_cos", "blink_l", "lid", "slant", "gaze_x",
                          "gaze_y", "smile", "blush"])
        self.assertEqual(self.plain.summary["axes"], ["yaw", "pitch", "tilt", "mouth", "say_a", "say_o"])
        for pose in ({"yaw": lim["yaw"], "pitch": lim["pitch"], "tilt": -lim["tilt"]},
                     {"yaw": -lim["yaw"], "pitch": -lim["pitch"], "tilt": lim["tilt"]},
                     {"yaw": lim["yaw"], "pitch": -lim["pitch"], "tilt": lim["tilt"]}):
            full, _ = self.error(self.full, **pose)
            plain, _ = self.error(self.plain, **pose)
            self.assertLess(full["max"], 1.5, (pose, full["layers"]))
            self.assertGreater(plain["max"], 2 * full["max"], pose)
        for pose in ({"yaw": lim["yaw"] / 2, "pitch": lim["pitch"] / 2, "tilt": lim["tilt"] / 2},
                     {"yaw": lim["yaw"], "pitch": lim["pitch"]}, {"yaw": lim["yaw"], "tilt": lim["tilt"]},
                     {"pitch": -lim["pitch"], "tilt": lim["tilt"]}):
            full, _ = self.error(self.full, **pose)
            self.assertLess(full["max"], 1.0, (pose, full["layers"]))
        # A layer that follows the whole tilt needs no stage between its turn and the rotation.
        stages = {group["group"]: group["stages"] for group in self.full.summary["groups"]}
        self.assertEqual(stages["head1"], ["head1_turn", "tilt"])
        self.assertEqual(stages["back2"],
                         ["back2_sway", "back2_wind", "back2_turn", "back2_sideways", "back2_untilt", "tilt"])
        turn = next(d for d in self.full.model.deformers if d.id == "back2_turn")
        self.assertEqual((turn.axis, turn.second, len(turn.samples)), ("yaw", "pitch", 25))

    def test_strand_pinned_over_a_short_height_follows_the_tilt(self):
        # The strand lets go of the head within 30 px near its end. One grid over the whole strand has
        # rows too far apart for that. The other strand hangs in two ways, and its pin is long.
        strand = {"id": "strand", "file": "layers/lockL.png", "kind": "side", "box": [215, 70, 45, 330],
                  "hang": [150, 900], "pin": [330, 360]}
        layers = [dict(layer, hang=[120, 230], pin=[200, 360]) if layer["id"] == "lockL" else layer
                  for layer in self.description["layers"]]
        rig = parallax.Rig(dict(self.description, layers=layers + [strand], mesh=24))
        converted, lim = parallax.convert(rig, grid=16), rig.limits
        stages = {tuple(group["layers"]): group["stages"] for group in converted.summary["groups"]}
        self.assertEqual([stage.split("_")[-1] for stage in stages["strand",]][:2], ["turn", "pin"])
        self.assertNotIn("pin", [stage.split("_")[-1] for stage in stages["lockL",]])
        # Rows of the tilt stage sit on the two heights where the wide strand starts to hang.
        _, rows, _, top, _, height = next(d for d in converted.model.deformers if d.id == stages["lockL",][-2]).grid
        for line in (120, self.description["back"]["top"]):
            row = (line - top) / height * (rows - 1)
            self.assertAlmostEqual(row, round(row), 2)
        for tilt in (-lim["tilt"], -lim["tilt"] / 2, lim["tilt"]):
            layers = self.error(converted, tilt=tilt)[0]["layers"]
            self.assertLess(max(layers["strand"], layers["lockL"]), 0.7, (tilt, layers))
        # Without any hanging the pin is all that is left of the tilt stages.
        stiff = dict(self.description, layers=[dict(strand)], back=dict(self.description["back"], hold=[0, 0]))
        stiff = parallax.convert(parallax.Rig(dict(stiff, mesh=24)), grid=16)
        self.assertEqual([stage.split("_")[-1] for stage in stiff.summary["groups"][0]["stages"]], ["turn", "pin", "tilt"])
        self.assertLess(self.error(stiff, tilt=lim["tilt"])[0]["max"], 0.7)
        for yaw in (-lim["yaw"], lim["yaw"]):
            for pitch in (-lim["pitch"], lim["pitch"]):
                for tilt in (-lim["tilt"], lim["tilt"]):
                    layers = self.error(converted, yaw, pitch, tilt)[0]["layers"]
                    self.assertLess(max(layers["strand"], layers["lockL"]), 1.0, (yaw, pitch, tilt, layers))

    def test_viseme_shows_picture_and_moves_jaw_and_skin(self):
        error, info = self.error(self.full, viseme="a")
        shown = {part["id"]: part["opacity"] for part in info["parts"]}
        self.assertEqual((shown["mA"], shown["mO"], shown["lipUpper"], shown["lipLower"], shown["face"]),
                         (1, 0, 0, 0, 1))
        self.assertLess(error["max"], 1.0, error["layers"])
        _, rest = self.error(self.full)
        face = lambda frame: next(p["vertices"] for p in frame["parts"] if p["id"] == "face")  # noqa: E731
        moved = max(abs(a[1] - b[1]) for a, b in zip(face(info), face(rest)))
        self.assertGreater(moved, 3)
        _, other = self.error(self.full, viseme="o")
        self.assertEqual({p["id"]: p["opacity"] for p in other["parts"]}["mO"], 1)
        data = self.full.model.encode()
        rest_pixels = self.rt.preview_layered(data, self.full.parameters(), self.textures)[1]
        open_pixels = self.rt.preview_layered(data, self.full.parameters(viseme="a"), self.textures)[1]
        stats, _ = images.difference(*CANVAS, rest_pixels, open_pixels)
        self.assertGreater(stats["over"][30], 0.1)
        self.assertIn((stats["worst"]["x"], stats["worst"]["y"]), ((128, 192), (192, 192), (128, 256), (192, 256)))
        # The version 2 model switches the same pictures and renders the settled mouth alike.
        plain_error, plain = self.error(self.plain, viseme="a")
        shown = {part["id"]: part["texture"] for part in plain["parts"]}
        self.assertEqual((shown["mA"], shown["mO"], shown["lipUpper"], shown["lipLower"]),
                         ("mA", "blank", "blank", "blank"))
        self.assertLess(plain_error["max"], 1.0, plain_error["layers"])
        plain_pixels = self.rt.preview_layered(self.plain.model.encode(), self.plain.parameters(viseme="a"),
                                               self.plain_textures)[1]
        self.assertLess(images.difference(*CANVAS, plain_pixels, open_pixels)[0]["mean"], 0.2)
        # Only the version 3 model can hold two mouth pictures part way.
        half = dict(self.full.parameters(viseme="a"), lips=0.5, show_a=0.5)
        info, half_pixels = self.rt.preview_layered(data, half, self.textures)
        shown = {part["id"]: part["opacity"] for part in info["parts"]}
        self.assertEqual((shown["mA"], shown["lipUpper"], shown["mO"]), (0.5, 0.5, 0))
        self.assertNotIn(half_pixels, (rest_pixels, open_pixels))

    def test_jaw_drops_straight_down_in_a_turned_head(self):
        # Depth changes fast under the chin, so the turn must not read it at the lowered point.
        lim, box = self.rig.limits, self.rig.layer("face")["box"]
        groups = {name: group for group in self.full.summary["groups"] for name in group["layers"]}
        self.assertEqual([s.split("_", 1)[1] for s in groups["face"]["stages"][:-1]],
                         ["jawside", "jaw", "turn"])
        # The eyes end above the jaw, so their chain has none of its stages.
        self.assertEqual([s.split("_", 1)[1] for s in groups["whiteL"]["stages"][:-1]], ["turn"])
        by_id = {node.id: node for node in self.full.model.deformers}
        side, drop = (by_id[s] for s in groups["face"]["stages"][:2])
        self.assertEqual(((drop.axis, drop.second), (side.axis, side.second)), (("mouth_b", "pitch"), ("mouth_b", "yaw")))
        self.assertGreater(drop.grid[3], box[1])  # no rows are spent above the jaw
        for pose in ({"yaw": lim["yaw"]}, {"yaw": -lim["yaw"]}, {"pitch": lim["pitch"]}, {"pitch": -lim["pitch"]},
                     {"yaw": -lim["yaw"], "pitch": lim["pitch"], "tilt": -lim["tilt"]}):
            open_error, _ = self.error(self.full, viseme="a", **pose)
            self.assertLess(open_error["layers"]["face"], 0.7, (pose, open_error["layers"]))

    def test_limits_drop_optional_stages_then_fail(self):
        limit, count = parallax.MAX_DEFORMERS, self.full.summary["deformers"]
        used = sum(item["used"] for item in self.full.summary["splits"])
        self.assertEqual(used, 3)
        self.assertEqual(self.full.summary["limits"], {"deformers": 256, "parts": parallax.MAX_PARTS,
                                                       "axes": parallax.MAX_AXES, "bytes": 32 * 1024 * 1024})
        self.assertEqual((self.plain.summary["limits"]["deformers"], self.plain.summary["limits"]["bytes"]),
                         (64, 8 * 1024 * 1024))
        self.assertEqual(self.plain.summary["splits"], [])
        try:
            parallax.MAX_DEFORMERS = count - 1
            squeezed = parallax.convert(self.rig, grid=16)
            self.assertEqual(squeezed.summary["deformers"], count - 1)
            self.assertEqual(sum(item["used"] for item in squeezed.summary["splits"]), used - 1)
            self.assertGreater(squeezed.summary["tolerance"], 0.3)
            parallax.MAX_DEFORMERS = count - used - 1
            with self.assertRaises(ValueError):
                parallax.convert(self.rig, grid=16)
            parallax.MAX_DEFORMERS = self.plain.summary["deformers"] - 1
            with self.assertRaises(ValueError):
                parallax.convert(self.rig, plain=True, grid=16)
        finally:
            parallax.MAX_DEFORMERS = limit

    def test_difference_reports_mean_share_and_worst_block(self):
        a = bytes([10, 10, 10, 255]) * (8 * 8)
        b = bytearray(a)
        for y in range(4, 8):
            for x in range(4):
                b[4 * (y * 8 + x)] = 50
        stats, peak = images.difference(8, 8, a, bytes(b), block=4)
        self.assertAlmostEqual(stats["mean"], 16 * 40 / (3 * 64))
        self.assertEqual(stats["over"], {8: 25.0, 30: 25.0})
        self.assertEqual((stats["worst"]["x"], stats["worst"]["y"]), (0, 4))
        self.assertEqual((peak[0], peak[4 * 8]), (0, 40))
        with self.assertRaises(ValueError):
            images.difference(8, 8, a, a[:-4])

    def test_page_export_writes_layers_and_stats(self):
        chosen = LAYERS[:3]
        url = lambda box, colour, shape: "data:image/png;base64," + base64.b64encode(  # noqa: E731
            images.png(box[2], box[3], _draw(box[2], box[3], colour, shape))).decode()
        pictures = {name: {"b": list(box[:2]), "s": url(box, colour, shape)} for name, box, colour, shape in chosen}
        order = [{"id": name} for name, *_ in chosen]
        page = ("<script>const IM=" + json.dumps({"one": pictures, "two": {}}) + ",META=" +
                json.dumps({"one": order, "two": []}) + ",STAT=" + json.dumps({"one": dict(STATS, spare=1), "two": {}}) +
                ";</script>")
        source = parallax_page.extract(page, "one", self.folder / "page", CANVAS)
        self.assertEqual(source, json.loads((self.folder / "page" / "source.json").read_text()))
        self.assertEqual(source["stats"], STATS)
        self.assertEqual([(layer["id"], tuple(layer["box"])) for layer in source["layers"]],
                         [(name, box) for name, box, *_ in chosen])
        name, box, colour, shape = chosen[1]
        self.assertEqual(images.read_png((self.folder / "page" / "layers" / f"{name}.png").read_bytes()),
                         (box[2], box[3], _draw(box[2], box[3], colour, shape)))
        outside = page.replace('"paper"', '"../paper"')
        with self.assertRaises(ValueError):
            parallax_page.extract(outside, "one", self.folder / "page", CANVAS)
        self.assertFalse((self.folder / "page" / "paper.png").exists())

    def test_command_line_writes_model_and_report(self):
        out = self.folder / "cli"
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
        run = lambda *args: subprocess.run([sys.executable, "-m", "authoring.parallax", *map(str, args)],  # noqa: E731
                                           check=True, env=env, capture_output=True)
        run("describe", self.folder / "source.json", self.folder / "again.json", "--mesh", 12)
        self.assertEqual(json.loads((self.folder / "again.json").read_text()), self.description)
        run("convert", os.environ["MORPH2D_LIBRARY"], self.folder / "rig.json", out, "--pose", "turn:15,10,-16",
            "--pose", "say:0,0,0,o")
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["bytes"], (out / "rig.m2d").stat().st_size)
        self.assertLess(summary["poses"]["turn"]["max"], 1.5)
        self.assertEqual((summary["version"], (out / "rig.m2d").read_bytes()[:9]), (3, b"morph2d 3"))
        width, height, _ = images.read_png((out / "say.png").read_bytes())
        self.assertEqual((width, height), CANVAS)
        with self.assertRaises(subprocess.CalledProcessError):
            run("convert", os.environ["MORPH2D_LIBRARY"], self.folder / "rig.json", out)
        old = self.folder / "plain"
        run("convert", os.environ["MORPH2D_LIBRARY"], self.folder / "rig.json", old, "--plain", "--pose", "turn:15,10,-16")
        summary = json.loads((old / "summary.json").read_text())
        self.assertEqual((summary["version"], (old / "rig.m2d").read_bytes()[:9]), (2, b"morph2d 2"))
        self.assertGreater(summary["poses"]["turn"]["max"], 2)
        # The check exits with 1 exactly when it reports a defect, and still writes everything.
        checked = self.folder / "checked"
        args = [sys.executable, "-m", "authoring.parallax", "convert", os.environ["MORPH2D_LIBRARY"],
                str(self.folder / "rig.json"), str(checked), "--plain", "--check"]
        done = subprocess.run(args, env=env, capture_output=True)
        report = json.loads((checked / "exposure.json").read_text())
        self.assertEqual(done.returncode, int(any(i["level"] == "defect" for i in report["issues"])), done.stderr)
        self.assertEqual(len(done.stdout.splitlines()) - 1, len(report["issues"]))
        self.assertEqual(len(report["poses"]), 15)
        kinds = {i["code"] for i in report["issues"]} - {"outside"}
        self.assertTrue(kinds)
        self.assertTrue(1 <= len(list(checked.glob("exposure_*.png"))) <= len(kinds))
        fitted = self.folder / "fitted"
        said = json.loads(run("fit", os.environ["MORPH2D_LIBRARY"], self.folder / "source.json", fitted,
                              "--margin", 20).stdout)
        self.assertLess(said["scale"], 1)
        self.assertTrue((fitted / "source.json").exists() and (fitted / "layers/face.png").exists())
        with self.assertRaises(subprocess.CalledProcessError):
            run("fit", os.environ["MORPH2D_LIBRARY"], self.folder / "source.json", fitted)
        measured = json.loads(run("fit", os.environ["MORPH2D_LIBRARY"], fitted / "source.json", self.folder / "none",
                                  "--margin", 18, "--measure").stdout)
        self.assertEqual((measured["scale"], (self.folder / "none").exists()), (1, False))
        exact = self.folder / "exact"
        run("convert", os.environ["MORPH2D_LIBRARY"], self.folder / "rig.json", exact, "--exact",
            "--pose", "turn:15,10,-16", "--pose", "say:0,0,0,o")
        self.assertLess(json.loads((exact / "summary.json").read_text())["poses"]["turn"]["max"], 0.01)
        said = run("compare", out / "say.png", "--cell", "0,0", exact / "say.png", exact / "say_diff.png")
        self.assertLess(json.loads(said.stdout)["mean"], 0.5)
        turned = run("compare", out / "say.png", "--cell", "0,0", exact / "turn.png", exact / "turn_diff.png",
                     "--ignore", f"{CANVAS[0]},{CANVAS[1]}")
        self.assertEqual(json.loads(turned.stdout)["mean"], 0)
        for corner in ("1,0", "0,1"):
            with self.assertRaises(subprocess.CalledProcessError) as error:
                run("compare", out / "say.png", "--cell", corner, exact / "say.png", exact / "outside.png")
            self.assertIn(b"outside", error.exception.stderr)
        self.assertFalse((exact / "outside.png").exists())
        width, height, _ = images.read_png((exact / "say_diff.png").read_bytes())
        self.assertEqual((width, height), (3 * CANVAS[0], CANVAS[1]))


if __name__ == "__main__":
    unittest.main()
