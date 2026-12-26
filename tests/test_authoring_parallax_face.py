"""Eyes, brows, mouth corners, mouth shapes, breath and hair sway of a converted parallax portrait."""

import json
import math
import os
import tempfile
import unittest
from pathlib import Path

from authoring import images, parallax, parallax_face
from authoring.model import Runtime

CANVAS = (360, 480)
STATS = {
    "head": [100, 60, 260, 300],
    "eyes": [{"cx": 145, "cy": 170, "r": 10}, {"cx": 215, "cy": 170, "r": 10}],
    "ear": [92, 160, 110, 210], "nose": [182, 215], "dressTop": 380,
    "mouth": [160, 245, 205, 262],
    "mouths": {"M": [158, 244, 206, 264], "A": [162, 238, 202, 285], "E": [156, 242, 208, 270], "O": [172, 244, 192, 272]},
}
# id and box, back to front
LAYERS = [
    ("paper", (0, 0, 360, 480)), ("back", (60, 30, 240, 360)), ("neck", (130, 280, 100, 160)),
    ("dress", (20, 370, 320, 110)), ("face", (100, 60, 160, 240)),
    ("mA", (140, 225, 84, 70)), ("mE", (140, 225, 84, 70)), ("mO", (140, 225, 84, 70)),
    ("lipLower", (150, 254, 64, 14)), ("lipUpper", (150, 242, 64, 14)),
    ("whiteL", (131, 160, 28, 18)), ("irisL", (138, 160, 14, 18)), ("lashL", (127, 156, 36, 12)),
    ("closedL", (125, 154, 40, 30)), ("joyL", (125, 154, 40, 30)),
    ("whiteR", (201, 160, 28, 18)), ("irisR", (208, 160, 14, 18)), ("lashR", (197, 156, 36, 12)),
    ("closedR", (195, 154, 40, 30)), ("joyR", (195, 154, 40, 30)),
    ("browL", (126, 140, 38, 10)), ("browR", (196, 140, 38, 10)),
    ("lockL", (70, 90, 50, 250)),
]


def _source(folder: Path, layers=LAYERS) -> dict:
    (folder / "layers").mkdir(exist_ok=True)
    listed = []
    for number, (name, (x, y, w, h)) in enumerate(layers):
        solid = name in ("paper", "neck", "dress")
        pixels = b"".join(
            bytes((40 + 9 * number, 220 - 8 * number, 90 + 5 * number,
                   255 if solid or math.hypot((2 * i + 1) / w - 1, (2 * j + 1) / h - 1) <= 1 else 0))
            for j in range(h) for i in range(w))
        (folder / "layers" / f"{name}.png").write_bytes(images.png(w, h, pixels))
        listed.append({"id": name, "box": [x, y, w, h], "file": f"layers/{name}.png"})
    return {"canvas": list(CANVAS), "layers": listed, "stats": STATS}


class ParallaxFaceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = Runtime(Path(os.environ["MORPH2D_LIBRARY"]))
        cls.temp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.temp.name)
        cls.source = _source(cls.folder)
        cls.rig = parallax.Rig(parallax.describe(cls.source, cls.folder, mesh=12))
        cls.made = parallax.convert(cls.rig, grid=16)
        cls.data = cls.made.model.encode()

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def look(self, **pose):
        info, _ = self.rt.preview_many(self.data, dict(self.made.parameters(), **pose))
        return info, parallax.geometry_error(self.made, info, pose)

    def test_layers_get_their_roles(self):
        layers = {layer["id"]: layer for layer in self.rig.layers}
        self.assertEqual([layers[name].get("role") for name in ("whiteL", "irisR", "lashL", "closedL", "joyR", "face")],
                         ["white", "iris", "lash", "closed", "joy", None])
        self.assertEqual((layers["whiteL"]["eye"], layers["browR"]["brow"]), ("L", "R"))
        order = [layer["id"] for layer in self.rig.layers]
        self.assertEqual(order[order.index("joyR") + 1:][:2], ["blushL", "blushR"])
        self.assertTrue(0 < layers["back"]["swing"] <= layers["lockL"]["swing"] == 1)
        self.assertNotIn("swing", layers["dress"])
        # The outer corner of an eye and of a brow is the one away from the nose.
        eyes, brows = self.rig.data["face"]["eyes"], self.rig.data["face"]["brows"]
        for item in (eyes, brows):
            self.assertTrue(item["L"]["outer"] < item["L"]["inner"] < item["R"]["inner"] < item["R"]["outer"])

    def test_every_step_follows_the_reference(self):
        lim = self.rig.limits
        turned = {"yaw": lim["yaw"], "pitch": -lim["pitch"], "tilt": lim["tilt"]}
        poses = [
            {"blink_l": .4, "blink_r": .7}, {"blink_l": .3, "lid": .85, "slant": .2},
            {"gaze_x": 1, "gaze_y": 1}, {"gaze_x": -.5, "gaze_y": -1},
            {"brow_in": -1, "brow_out": .5, "brow_mid": -.4, "brow_knit": .8},
            {"smile": 1}, {"smile": -1, "mouth_b": 8, "mouth_l": -4, "mouth_r": 4},
            {"sway_x": 1, "sway_y": -.5, "wind_sin": .7, "wind_cos": -.7, "breath": 1},
            {"gaze_x": 3, "gaze_y": 2}, {"gaze_x": -2.5, "gaze_y": -2}, {"gaze_y": 2, "blink_l": .35, "blink_r": .7},
        ]
        for pose in poses:
            for name, limit in (({}, .7), (turned, 1.7)):
                _, error = self.look(**{**name, **pose})
                self.assertLess(error["max"], limit, (pose, name, error["layers"]))
        # The steps move what they are named after.
        rest = {part["id"]: part["vertices"] for part in self.look()[0]["parts"]}
        for pose, layer, least in ((poses[0], "whiteL", 4), (poses[2], "irisR", 3), (poses[4], "browL", 4),
                                   (poses[5], "lipUpper", 2), (poses[7], "lockL", 2), ({"breath": 1}, "dress", .2)):
            moved = {part["id"]: part["vertices"] for part in self.look(**pose)[0]["parts"]}
            self.assertGreater(max(math.dist(a, b) for a, b in zip(rest[layer], moved[layer])), least, (pose, layer))
            self.assertEqual(rest["paper"], moved["paper"])

    def test_a_blush_lies_on_the_cheek_however_small_the_eyes_are(self):
        def blush(r):
            with tempfile.TemporaryDirectory() as name:
                source = _source(Path(name))
                source["stats"] = dict(STATS, eyes=[dict(eye, r=r) for eye in STATS["eyes"]])
                item = next(item for item in parallax.describe(source, Path(name))["layers"] if item["id"] == "blushL")
            return item["box"][1] + item["box"][3] / 2, item["box"][2], item["paint"]["opacity"]
        eye, mouth = STATS["eyes"][0]["cy"], (STATS["mouth"][1] + STATS["mouth"][3]) / 2
        middle, wide, strong = blush(6)
        self.assertAlmostEqual((middle - eye) / (mouth - eye), .3, delta=.02)
        self.assertGreater(wide, 1.5 * 4.6 * 6)
        self.assertLess(strong, .3)
        middle, wide, strong = blush(16)  # by the size of the eye where that is large
        self.assertAlmostEqual(middle - eye, 1.95 * 16, delta=1)
        self.assertEqual((wide, strong), (74, .42))

    def test_eyes_look_as_far_as_their_opening_lets_them(self):
        layers = [(name, (box[0] - 8, box[1], 44, box[3]) if name[:5] == "white" else box) for name, box in LAYERS]
        with tempfile.TemporaryDirectory() as name:
            rig = parallax.Rig(parallax.describe(_source(Path(name), layers), Path(name), mesh=12))
        face = rig.face
        for side, layer in (("L", "irisL"), ("R", "irisR")):
            eye = face.eyes[side]
            across, up, down = eye["gaze"]
            left, right, above, below = eye["far"]
            for gx, gy in ((.4, .3), (-1, 1), (1, -1)):  # a glance is no part of this
                x, y = face.gaze(eye, 0, 0, {"gaze_x": gx, "gaze_y": gy})
                self.assertAlmostEqual(x, gx * across)
                self.assertAlmostEqual(y, gy * (down if gy > 0 else up))
            ends = [face.gaze(eye, 0, 0, pose) for pose in ({"gaze_x": -3}, {"gaze_x": 3}, {"gaze_y": -2}, {"gaze_y": 2})]
            for got, want in zip(ends, ((left, 0), (right, 0), (0, above), (0, below))):
                self.assertAlmostEqual(math.dist(got, want), 0, delta=.01)
            self.assertLess(left, -1.3 * across)
            self.assertGreater(right, 1.3 * across)
            # The iris stays at the opening of the eye and a look into a corner on the ellipse.
            box, iris = rig.layer("white" + side)["box"], rig.layer(layer)["box"]
            self.assertLess(iris[0] + left, box[0] + 5)
            self.assertGreater(iris[0] + iris[2] / 2 + left, box[0])
            self.assertLess(iris[0] + iris[2] / 2 + right, box[0] + box[2])
            for gx in (-3, 3):
                for gy in (-2, 2):
                    x, y = face.gaze(eye, 0, 0, {"gaze_x": gx, "gaze_y": gy})
                    self.assertLess((x / (left if gx < 0 else right)) ** 2 + (y / (above if gy < 0 else below)) ** 2, 1.001)

    def test_the_iris_stops_where_the_lashes_would_hide_the_pupil(self):
        width, height, r = 60, 24, 12
        white = width, height, bytes(channel for y in range(height) for x in range(width)
                                     for channel in (255, 255, 255, 255 * (abs(y - 11.5) <= .4 * min(x, width - 1 - x))))

        def far(covered):
            lash = width, height, bytes(channel for y in range(height) for x in range(width)
                                        for channel in (0, 0, 0, 255 * (x >= width - covered)))
            box = {"whiteL": [100, 100, width, height], "lashL": [100, 100, width, height]}
            stats = dict(STATS, eyes=[dict(cx=130, cy=112, r=r)] * 2)
            read = {"whiteL": white, "lashL": lash}.get
            face, _, _ = parallax_face.describe(stats, box, CANVAS, near=0, hang={}, neck=(110, 200), a=100, read=read)
            return face["eyes"]["L"]["far"]
        bare, winged = far(0), far(12)
        self.assertEqual(bare[0], winged[0])
        self.assertAlmostEqual(winged[1], 30 - 12 - .2 * r, delta=.01)
        self.assertGreater(bare[1], winged[1] + 3)

    def test_the_lids_go_with_a_far_look(self):
        lash, edge = self.rig.layer("lashL"), self.rig.face.eyes["L"]["top"] + 4

        def at(y=edge, **pose):
            return self.rig.place(lash, 145, y, pose)[1]
        height = self.rig.face.eyes["L"]["lid"] - self.rig.face.eyes["L"]["top"]
        self.assertEqual((at(gaze_y=-1), at(gaze_y=-.5)), (at(), at()))        # a glance up leaves the lid
        self.assertTrue(.5 < at() - at(gaze_y=-2) < .2 * height)               # not the wide eyes of a fright
        self.assertGreater(at(gaze_y=2), at(gaze_y=1) + .1 * height)
        for gaze in (-2, 2):                                                   # a closed eye is closed wherever it looks
            self.assertAlmostEqual(at(gaze_y=gaze, blink_l=1), at(gaze_y=max(0, min(1, gaze)), blink_l=1), delta=.01)
        lid = self.rig.face.eyes["L"]["lid"]
        self.assertTrue(0 < at(lid, gaze_y=2) - at(lid) < .1 * height)         # the lower lid gives way a little

    def test_a_thick_lash_line_comes_down_in_one_piece(self):
        def eye(lash, **more):
            layers = [(name, lash if name == "lashL" else box) for name, box in LAYERS]
            with tempfile.TemporaryDirectory() as name:
                source = _source(Path(name), layers)
                first, second = STATS["eyes"]
                source["stats"] = dict(STATS, eyes=[dict(first, **more), second])
                rig = parallax.Rig(parallax.describe(source, Path(name), mesh=12))
            return rig, rig.data["face"]["eyes"]["L"]
        # Only the solid line counts, not a hair that sticks out of it.
        width, height = 40, 30
        pixels = bytearray(4 * width * height)
        for y in range(height):
            for x in range(width):
                pixels[4 * (y * width + x) + 3] = 255 if 12 <= y < 20 or x == 20 else 0
        self.assertEqual(parallax_face._stroke_top(((width, height, bytes(pixels)), 100, 50), [100, 70, 40, 20]), 62)
        rig, thick = eye((127, 140, 36, 26), tall=1.3)
        self.assertLess(thick["top"], 140)
        self.assertAlmostEqual(thick["lid"], 170 + .72 * 13, delta=.01)
        # The top of the line and the edge of the opening stay as far apart as the lid is open.
        moved = [rig.face.lid("L", thick, 145, y, {"blink_l": .5})[1] for y in (142, 151, 160)]
        self.assertAlmostEqual(moved[1] - moved[0], moved[2] - moved[1], delta=.01)

    def test_the_lash_line_folds_onto_the_line_of_the_shut_eye(self):
        ink, skin = (40, 30, 30, 255), (240, 205, 190, 255)

        def drawn(box, colour):
            x0, y0, w, h = box
            return images.png(w, h, b"".join(bytes(colour(x0 + i + .5, y0 + j + .5)) for j in range(h) for i in range(w)))

        def arc(x, middle, bend):
            return middle + bend * ((x - 145) / 20) ** 2
        pictures = {  # an open eye between two arcs, a shut one that hangs down and a laughing one that stands up
            "white": ((123, 150, 44, 40), lambda x, y: (240, 240, 245, 255) if arc(x, 158, 14) < y < arc(x, 184, -10) else (0,) * 4),
            "lash": ((121, 146, 48, 48), lambda x, y: ink if arc(x, 154, 14) < y < arc(x, 159, 14) else (0,) * 4),
            "closed": ((115, 140, 60, 60), lambda x, y: ink if abs(y - arc(x, 180, -8)) < 2 and abs(x - 145) < 23 else skin),
            "joy": ((115, 140, 60, 60), lambda x, y: ink if abs(y - arc(x, 166, 9)) < 2 and abs(x - 145) < 23 else skin)}
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            source = _source(folder, [(one, pictures[one[:-1]][0]) if one[-1] == "L" and one[:-1] in pictures else (one, box)
                                      for one, box in LAYERS])
            for one, (box, colour) in pictures.items():
                (folder / f"layers/{one}L.png").write_bytes(drawn(box, colour))
            rig = parallax.Rig(parallax.describe(source, folder, mesh=12))
            made = parallax.convert(rig, grid=16)
        eye = rig.data["face"]["eyes"]["L"]
        self.assertIn("fold", eye)
        self.assertNotIn("fold", rig.data["face"]["eyes"]["R"])  # ellipses have no lash line: that eye is pressed flat
        lash, white = rig.layer("lashL"), rig.layer("whiteL")
        for x in (130, 145, 160):
            for joy, goal in ((0, arc(x, 180, -8)), (1, arc(x, 166, 9))):
                pose = {"blink_l": 1, "joy": joy}
                self.assertAlmostEqual(rig.place(lash, x, arc(x, 156.5, 14), pose)[1], goal, delta=1.6)
                # The opening ends under the line, from its upper to its lower lid.
                upper, lower = (rig.place(white, x, y, pose)[1] for y in (arc(x, 159, 14), arc(x, 184, -10)))
                self.assertLess(abs(upper - goal), 3)
                self.assertLess(abs(lower - upper), 1.5)
            self.assertAlmostEqual(rig.place(lash, x, 230, {"blink_l": 1})[1], 230, delta=.01)  # the cheek stays
            # Halfway there is one line on its way down, in the order it was drawn in.
            rows = [rig.place(lash, x, y, {"blink_l": .5})[1] for y in range(146, 194)]
            self.assertEqual(rows, sorted(rows))
        data = made.model.encode()
        for pose in ({"blink_l": .45}, {"blink_l": .9, "joy": 1}, {"blink_l": .6, "lid": .7, "slant": .2, "gaze_y": 1}):
            info, _ = self.rt.preview_many(data, dict(made.parameters(), **pose))
            self.assertLess(parallax.geometry_error(made, info, pose)["max"], 1.6, pose)

        def shown(value):
            return {p["id"]: p["opacity"] for p in self.rt.preview_many(data, dict(made.parameters(), blink_l=value))[0]["parts"]}
        self.assertEqual((shown(.7)["closedL"], shown(.7)["lashL"]), (0, 1))
        self.assertEqual((shown(1)["closedL"], shown(1)["lashL"]), (1, 0))
        broken = json.loads(json.dumps(rig.data))
        broken["face"]["eyes"]["L"]["fold"]["closed"].pop()
        with self.assertRaisesRegex(ValueError, "fold"):
            parallax.Rig(broken)

    def test_upper_teeth_keep_their_size_while_the_mouth_closes(self):
        with tempfile.TemporaryDirectory() as name:
            layers = list(LAYERS)
            layers.insert(1 + [one for one, _ in layers].index("mA"), ("tA", (168, 243, 28, 10)))
            source = _source(Path(name), layers)
            rig = parallax.Rig(parallax.describe(source, Path(name), mesh=12))
            made = parallax.convert(rig, grid=16)
        teeth, mouth = rig.layer("tA"), rig.layer("mA")
        self.assertEqual((teeth["show"], teeth["teeth"][0]), ("a", 243))

        def height(layer, lower):
            top, end = (rig.place(layer, 182, y, {"mouth_b": lower})[1] for y in (243, 253))
            return end - top
        full = STATS["mouths"]["A"][3] - STATS["mouths"]["M"][3]
        self.assertAlmostEqual(height(teeth, full * .4), height(teeth, full), delta=.8)
        self.assertLess(height(mouth, full * .4), .8 * height(teeth, full * .4))
        for lower in (0, 6, full):
            # They hang from the lip and never reach the lower one.
            self.assertAlmostEqual(rig.place(teeth, 182, 243, {"mouth_b": lower})[1], rig.place(mouth, 182, 243, {"mouth_b": lower})[1], 5)
            self.assertLess(rig.place(teeth, 182, 253, {"mouth_b": lower})[1], rig.place(mouth, 182, 280, {"mouth_b": lower})[1])
            pose = {"mouth_b": lower, "smile": .5}
            info, _ = self.rt.preview_many(made.model.encode(), dict(made.parameters(), **pose))
            self.assertLess(parallax.geometry_error(made, info, pose)["max"], .7, pose)

    def test_hair_tied_up_behind_the_head_hangs_from_its_knot(self):
        def back(box):
            with tempfile.TemporaryDirectory() as name:
                source = _source(Path(name), [(one, box if one == "back" else where) for one, where in LAYERS])
                return parallax.Rig(parallax.describe(source, Path(name), mesh=12))
        loose, tied = back((60, 30, 240, 360)), back((5, 30, 240, 330))
        self.assertNotIn("tail", loose.data["back"])
        self.assertIn("tail", tied.data["back"])
        plain = parallax.Rig(dict(tied.data, back={k: v for k, v in tied.data["back"].items() if k != "tail"}))
        hair, pose = tied.layer("back"), {"tilt": -16}

        def shift(rig, x, y):
            return math.dist((x, y), rig.place(hair, x, y, pose))
        self.assertLess(shift(tied, 12, 195), .6 * shift(plain, 12, 195))
        self.assertAlmostEqual(shift(tied, 150, 195), shift(plain, 150, 195), 6)  # behind the head it is the head's

    def test_rounded_lips_keep_their_shape_in_a_smile(self):
        def heights(layer, pose):
            return [y for _, y, *_ in {part["id"]: part["vertices"] for part in self.look(**pose)[0]["parts"]}[layer]]
        for layer, show, moves in (("mO", {"lips": 0, "show_o": 1}, False), ("mE", {"lips": 0, "show_e": 1}, True)):
            most = max(abs(a - b) for a, b in zip(heights(layer, show), heights(layer, dict(show, smile=1.5))))
            self.assertEqual(most > 1, moves, (layer, most))

    def test_a_blink_trades_the_open_eye_for_the_shut_one(self):
        def seen(**pose):
            return {part["id"]: part["opacity"] * (part["texture"] != "blank") for part in self.look(**pose)[0]["parts"]}
        names = ("whiteL", "closedL", "joyL", "whiteR", "closedR", "joyR", "blushL")
        for pose, expected in (({}, (1, 0, 0, 1, 0, 0, 0)), ({"blink_l": 1}, (0, 1, 0, 1, 0, 0, 0)),
                               ({"blink_l": 1, "blink_r": 1, "joy": 1, "blush": 1}, (0, 0, 1, 0, 0, 1, 1)),
                               ({"joy": 1, "blush": .5}, (1, 0, 0, 1, 0, 0, .5))):
            shown = seen(**pose)
            for name, value in zip(names, expected):
                self.assertAlmostEqual(shown[name], value, 5, (pose, name))
        # On the way there is always one of the two in full, or both: the skin under them never shows.
        for step in range(21):
            shown = seen(blink_l=step / 20)
            self.assertGreaterEqual(1 - (1 - shown["whiteL"]) * (1 - shown["closedL"]), .74, step)

    def test_blush_is_painted_and_stays_on_the_face(self):
        textures = self.made.load(self.folder)
        rest = self.rt.preview_layered(self.data, self.made.parameters(), textures)[1]
        warm = self.rt.preview_layered(self.data, dict(self.made.parameters(), blush=1), textures)[1]
        x, y, w, h = self.rig.layer("blushL")["box"]
        changed = [(i // 4 % CANVAS[0], i // 4 // CANVAS[0]) for i in range(0, len(rest), 4) if rest[i:i + 3] != warm[i:i + 3]]
        self.assertGreater(len(changed), 100)
        fx, fy, fw, fh = self.rig.layer("face")["box"]
        for px, py in changed:
            self.assertLessEqual(math.hypot((2 * (px - fx) + 1) / fw - 1, (2 * (py - fy) + 1) / fh - 1), 1.02)
        paint = self.rig.layer("blushL")["paint"]
        middle = parallax_face.glow(w, h, paint)[4 * (h // 2 * w + w // 2) + 3]
        self.assertAlmostEqual(middle, 255 * paint["opacity"], delta=3)

    def test_mouth_shapes_use_the_pictures_there_are(self):
        shapes = self.rig.data["mouth"]["shapes"]
        self.assertEqual({name: shape["show"] for name, shape in shapes.items()},
                         {"M": None, "A": "a", "EO": "a", "E": "e", "I": "e", "EU": "e", "S": "e", "O": "o", "U": "o"})
        ranges = {axis[0]: axis[1:4:2] for axis in self.made.model.axes}
        for name in shapes:
            for amount in (0, .5, 1):
                values = self.made.shape(name, amount)
                for axis, value in values.items():
                    low, high = ranges[axis]
                    self.assertTrue(low <= value <= high, (name, axis))
                _, error = self.look(**{key: value for key, value in values.items() if key in parallax_face.MOUTH})
                self.assertLess(error["max"], .7, (name, amount, error["layers"]))
        # A stays the widest open, rounded lips are narrow from the start.
        full = {name: self.made.shape(name) for name in shapes}
        self.assertEqual(max(full, key=lambda name: full[name]["mouth_b"]), "A")
        self.assertGreater(self.made.shape("U", 0)["mouth_l"], 5)
        self.assertEqual(self.made.shape("A", 0)["mouth_l"], 0)
        with self.assertRaisesRegex(ValueError, "shape"):
            parallax.Rig(dict(self.rig.data, mouth=dict(self.rig.data["mouth"], shapes={"A": {"show": "x"}})))

    def test_only_the_axes_a_figure_can_use(self):
        few = _source(self.folder, [item for item in LAYERS if item[0][:3] not in ("joy", "bro", "loc")
                                    and item[0] != "back" and not item[0].endswith("R")])
        rig = parallax.Rig(parallax.describe(few, self.folder, mesh=4))
        axes = parallax.convert(rig, grid=4).summary["axes"]
        self.assertFalse({"joy", "blink_r", "brow_in", "sway_x", "wind_sin"} & set(axes))
        self.assertLessEqual({"blink_l", "gaze_x", "smile", "breath", "blush"}, set(axes))
        for layer in ({"eye": "L"}, {"role": "lash"}, {"eye": "L", "role": "lid"}, {"eye": "R", "role": "lash"}, {"brow": "L"}):
            broken = [{**{k: v for k, v in item.items() if k not in ("eye", "role")}, **layer} if item["id"] == "whiteL"
                      else item for item in rig.layers]
            with self.assertRaisesRegex(ValueError, "whiteL"):
                parallax.Rig(dict(rig.data, layers=broken))

    def test_version_2_leaves_the_face_out(self):
        plain = parallax.convert(self.rig, plain=True, grid=16)
        self.assertEqual(plain.summary["axes"], ["yaw", "pitch", "tilt", "mouth", "say_a", "say_e", "say_o"])
        drawn = {part.id for part in plain.model.parts}
        self.assertFalse({"closedL", "joyR", "blushL"} & drawn)
        info, _ = self.rt.preview_many(plain.model.encode(), plain.parameters(viseme="a"))
        self.assertLess(parallax.geometry_error(plain, info, {"say": {"a": 1}})["max"], 1)

    def test_a_mirrored_face_moves_like_the_mirror_image(self):
        def flip(box):
            return [CANVAS[0] - box[2], box[1], CANVAS[0] - box[0], box[3]]
        twin = {"L": "R", "R": "L"}

        def swap(name):
            return name[:-1] + twin[name[-1]] if name[-1] in twin else name
        with tempfile.TemporaryDirectory() as name:
            source = _source(Path(name), [(swap(layer), (CANVAS[0] - x - w, y, w, h)) for layer, (x, y, w, h) in LAYERS])
            source["stats"] = dict(STATS, head=flip(STATS["head"]), ear=flip(STATS["ear"]), mouth=flip(STATS["mouth"]),
                                   eyes=[dict(eye, cx=CANVAS[0] - eye["cx"]) for eye in reversed(STATS["eyes"])],
                                   nose=[CANVAS[0] - STATS["nose"][0], STATS["nose"][1]],
                                   mouths={key: flip(box) for key, box in STATS["mouths"].items()})
            other = parallax.Rig(parallax.describe(source, Path(name), mesh=12))
        pose = {"blink_l": .3, "blink_r": .6, "lid": .9, "slant": .2, "gaze_x": .6, "gaze_y": .8, "brow_in": -1,
                "brow_out": .5, "brow_mid": .3, "brow_knit": .4, "smile": .8, "sway_x": .7, "sway_y": .3, "breath": 1,
                "mouth_l": -3, "mouth_r": 5, "mouth_b": 6, "yaw": 9, "tilt": -6, "pitch": 4}
        back = dict(pose, blink_l=.6, blink_r=.3, gaze_x=-.6, sway_x=-.7, mouth_l=-5, mouth_r=3, yaw=-9, tilt=6)
        for side, other_side in twin.items():
            far = self.rig.face.eyes[side]["far"]
            for a, b in zip(far, other.face.eyes[other_side]["far"][1::-1] + far[2:]):
                self.assertAlmostEqual(abs(a), abs(b), delta=.6)
        for layer in self.rig.layers:
            other_layer = other.layer(swap(layer["id"]))
            x, y, w, h = layer["box"]
            for px, py in ((x + w * i / 5, y + h * j / 5) for i in range(6) for j in range(6)):
                a, b = self.rig.place(layer, px, py, pose), other.place(other_layer, CANVAS[0] - px, py, back)
                # The painted blush is drawn narrower on the right cheek of either picture. The face outline is
                # read at whole pixels, so its mirror image lies up to a pixel off.
                if "paint" not in layer:
                    self.assertLess(math.dist(a, (CANVAS[0] - b[0], b[1])), .05, layer["id"])

    def test_mesh_follows_the_size_of_a_layer(self):
        made = {layer["id"]: layer.get("mesh") for layer in parallax.describe(self.source, self.folder)["layers"]}
        self.assertEqual((made["paper"], made["back"], made["irisL"]), (None, 48, 4))
        self.assertTrue(4 < made["lashL"] < made["neck"] < 48)
        fixed = parallax.describe(self.source, self.folder, mesh=7)
        self.assertEqual((fixed["mesh"], [layer for layer in fixed["layers"] if "mesh" in layer]), (7, []))
        json.dumps(fixed)


if __name__ == "__main__":
    unittest.main()
