"""What a pose brings to light, on flat shapes whose counts can be worked out by hand."""

import json
import os
import unittest
from pathlib import Path

from authoring import exposure
from authoring.layered import translation_deformer
from authoring.model import Binding, Model, ModelError, Part, Runtime

SIZE = 200


def _fill(width, height, colour):
    """colour(x, y) gives RGB or RGBA for every pixel, None for nothing."""
    out = bytearray()
    for y in range(height):
        for x in range(width):
            c = colour(x, y)
            out += bytes((0, 0, 0, 0) if c is None else (*c, 255) if len(c) == 3 else c)
    return width, height, bytes(out)


def _cloth(x, y):
    return (200, 60, 60) if (x // 2 + y // 2) % 2 else (90, 20, 20)


def _box(name, x, y, w, h):
    corners = [(x, y, 0, 0), (x + w, y, 1, 0), (x + w, y + h, 1, 1), (x, y + h, 0, 1)]
    return Part(name, name, corners, [(0, 1, 2), (0, 2, 3)], [])


class ExposureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = Runtime(Path(os.environ["MORPH2D_LIBRARY"]))

    def scene(self, *layers, moving="front", delta=(40, 0), fades=None, masks=None):
        """Layers (name, x, y, w, h, colour) from back to front. The axis move shifts one of them."""
        parts = [_box(name, x, y, w, h) for name, x, y, w, h, _ in layers]
        node = translation_deformer("slide", "move", None, (SIZE, SIZE), delta)
        bindings = [Binding(name, "slide" if name == moving else None, (masks or {}).get(name), 1, i)
                    for i, (name, *_) in enumerate(layers)]
        axes = []
        for name in fades or ():
            axes.append((f"show_{name}", 0, 0, 1, "clamp"))
            binding = next(b for b in bindings if b.part == name)
            binding.fade_axis, binding.fades = f"show_{name}", [(0, 0), (1, 1)]
        model = Model((SIZE, SIZE), ("move", -1, 0, 1), {name: [["00000000"]] for name, *_ in layers},
                      parts, axes, [node], bindings)
        return model, [_fill(w, h, colour) for _, _, _, w, h, colour in layers]

    def audit(self, scene, *poses, **options):
        return exposure.audit(self.rt, *scene, [{"move": 0}, *poses], **options)

    def plate(self, name="front", x=30, y=30, w=100, h=90, colour=lambda x, y: (60, 90, 200)):
        return name, x, y, w, h, colour

    def paper(self, colour=lambda x, y: (240, 236, 228)):
        return "paper", 0, 0, SIZE, SIZE, colour

    def test_rim_of_a_covered_layer(self):
        # The plate uncovers x 40..70 of the cloth: two columns on the left, two rows above and below.
        scene = self.scene(self.paper(), ("cloth", 40, 40, 120, 60, _cloth), self.plate())
        found = self.audit(scene, {"move": 1}, limits=exposure.Limits(rim=(0, 1e6)))
        self.assertEqual([layer["id"] for layer in found.layers if layer["backdrop"]], ["paper"])
        self.assertEqual([p["rim"]["total"] for p in found.found], [0, 2 * 60 + 4 * 28])
        self.assertEqual(found.found[1]["rim"]["parts"], {"cloth": 232})
        issue, = found.issues
        self.assertEqual((issue["code"], issue["part"], issue["frame"], issue["level"], issue["actual"]),
                         ("rim", "cloth", 1, "notice", 232))
        self.assertTrue(40 <= issue["position"][0] < 70 and 40 <= issue["position"][1] < 100)
        # Uncovering the middle of a layer is no finding, and neither is an edge over other artwork.
        inner = self.scene(self.paper(), ("cloth", 40, 40, 120, 60, _cloth), self.plate(x=60, y=55, w=30, h=30))
        self.assertFalse(self.audit(inner, {"move": 1}).issues)
        backed = self.scene(self.paper(), ("wall", 20, 20, 160, 160, _cloth), ("cloth", 40, 40, 120, 60, _cloth),
                            self.plate())
        self.assertEqual(self.audit(backed, {"move": 1}).found[1]["rim"]["total"], 0)

    def test_flat_fill_in_a_textured_layer(self):
        def patched(x, y):
            return (150, 40, 40) if x < 40 else _cloth(x, y)
        scene = self.scene(self.paper(), ("cloth", 40, 40, 120, 60, patched), self.plate())
        found = self.audit(scene, {"move": 1})
        flat = found.found[1]["flat"]
        self.assertEqual(found.found[0]["flat"]["total"], 0)
        # Uncovered x 40..70, less the band where the box still sees the edge of the layer.
        self.assertTrue(20 * 45 <= flat["total"] <= 30 * 60, flat)
        self.assertEqual(flat["parts"], {"cloth": flat["total"]})
        self.assertEqual([layer["id"] for layer in found.layers if layer["judged"]], ["paper", "cloth"])
        # The same area is what one expects of a layer that is flat anyway, unless the caller knows better.
        smooth = self.scene(self.paper(), ("cloth", 40, 40, 120, 60, lambda x, y: (150, 40, 40)), self.plate())
        self.assertEqual(self.audit(smooth, {"move": 1}).found[1]["flat"]["total"], 0)
        self.assertGreater(self.audit(smooth, {"move": 1}, grained=["cloth"]).found[1]["flat"]["total"], 900)
        self.assertEqual(self.audit(scene, {"move": 1}, grained=[]).found[1]["flat"]["total"], 0)

    def test_leftover_in_the_backdrop(self):
        def smudged(x, y):
            return (90, 80, 70) if 32 <= x < 38 and 50 <= y < 56 else (240, 236, 228)
        scene = self.scene(self.paper(smudged), self.plate())
        found = self.audit(scene, {"move": 1}, {"move": -1})
        self.assertEqual([p["leftover"]["total"] for p in found.found], [0, 36, 0])
        self.assertTrue(found.issues and found.issues[0]["code"] == "leftover" and found.issues[0]["part"] == "paper")
        self.assertEqual(found.issues[0]["position"], [34, 52])
        # A spot nobody covered is part of the picture, and a patterned backdrop is not judged.
        seen = self.scene(self.paper(smudged), self.plate(x=60))
        self.assertEqual(self.audit(seen, {"move": 1}).found[1]["leftover"]["total"], 0)
        tiled = self.scene(self.paper(_cloth), self.plate())
        self.assertEqual(self.audit(tiled, {"move": 1}).found[1]["leftover"]["total"], 0)

    def test_gap_is_told_from_a_hole_that_was_there(self):
        def ring(x, y):
            return None if 20 <= x < 40 and 20 <= y < 40 else (70, 70, 70)
        scene = self.scene(self.paper(), ("left", 30, 30, 60, 60, ring), ("right", 120, 30, 60, 60, ring),
                           self.plate(x=45, y=45, w=30, h=30), delta=(0, 90))
        found = self.audit(scene, {"move": 1})
        self.assertEqual([(p["holes"], p["enclosed"], p["gap"]["total"]) for p in found.found],
                         [(1, 400, 0), (2, 800, 400)])
        self.assertEqual(found.found[1]["gap"]["parts"], {"left": 80})
        self.assertEqual([(i["code"], i["part"], i["level"]) for i in found.issues],
                         [("rim", "left", "defect"), ("gap", "left", "defect")])
        x, y = found.issues[1]["position"]
        self.assertTrue(50 <= x < 70 and 50 <= y < 70)

    def test_parts_that_leave_the_canvas(self):
        scene = self.scene(self.paper(), self.plate(x=95), delta=(20, 0))
        found = self.audit(scene, {"move": 1}, {"move": .25})
        self.assertEqual([(i["code"], i["frame"], i["actual"], i["side"], i["level"]) for i in found.issues],
                         [("outside", 1, 15, "right", "defect")])
        self.assertEqual(found.found[1]["reach"]["front"], [115, 30, 215, 120])
        # A layer that the canvas cuts off at rest may go on doing so.
        cropped = self.scene(self.paper(), self.plate(x=120), delta=(20, 0))
        self.assertFalse(self.audit(cropped, {"move": 1}).issues)

    def test_pictures_that_fade_in_were_not_hidden(self):
        scene = self.scene(self.paper(), ("lid", 40, 40, 60, 60, _cloth), self.plate(), fades=["lid"])
        found = self.audit(scene, {"move": 1, "show_lid": 1})
        self.assertEqual(found.found[1]["rim"]["total"], 0)
        self.assertEqual(found.poses[0], {"move": 0, "show_lid": 0})
        encoded = exposure.audit(self.rt, scene[0].encode(), scene[1], [{}, {"move": 1, "show_lid": 1}])
        self.assertEqual(encoded.report(), found.report())

    def test_masked_part_shows_only_inside_its_mask(self):
        scene = self.scene(self.paper(), ("white", 40, 40, 30, 30, lambda x, y: (250, 250, 250)),
                           ("iris", 30, 30, 60, 60, _cloth), self.plate("lid", 0, 180, 5, 5), moving="iris",
                           masks={"iris": "white"}, delta=(4, 0))
        found = self.audit(scene, {"move": 1}, box=(0, 0, 200, 170))
        shown = {item["part"]: item for item in found.found[1]["box"]}
        self.assertEqual(shown["iris"]["area"], [40, 40, 70, 70])
        self.assertEqual((shown["iris"]["pixels"], "white" in shown), (900, False))

    def test_box_marks_and_overlay(self):
        scene = self.scene(self.paper(), ("cloth", 40, 40, 120, 60, _cloth), self.plate())
        found = self.audit(scene, {"move": 1}, box=(40, 40, 30, 60))
        cloth, = found.found[1]["box"]
        self.assertEqual(cloth, {"part": "cloth", "pixels": 1800, "hidden": 1800, "rim": 232, "area": [40, 40, 70, 100]})
        self.assertEqual(found.marks[1].count(1), 232)
        _, pixels = self.rt.preview_layered(scene[0].encode(), {"move": 1}, scene[1])
        painted = found.overlay(1, pixels)
        self.assertEqual(sum(painted[i:i + 3] == bytes(exposure.COLOURS["rim"]) for i in range(0, len(painted), 4)), 232)
        self.assertEqual(found.overlay(0, pixels), pixels)
        self.assertEqual(found.worst(), [1])
        with self.assertRaises(ValueError):
            found.overlay(1, pixels[4:])

    def test_reports_survive_json_and_compare(self):
        def patched(x, y):
            return (150, 40, 40) if x < 40 else _cloth(x, y)
        scenes = [self.scene(self.paper(), ("cloth", 40, 40, 120, 60, c), self.plate()) for c in (_cloth, patched)]
        good, bad = (json.loads(json.dumps(self.audit(s, {"move": 1}).report())) for s in scenes)
        worse, = exposure.compare(good, bad)
        self.assertEqual((worse["code"], worse["frame"], worse["before"]), ("flat", 1, 0))
        self.assertFalse(exposure.compare(bad, good))
        self.assertFalse(exposure.compare(good, dict(bad, poses=[dict(p, parameters={"move": 9}) for p in bad["poses"]])))

    def test_end_poses(self):
        model, _ = self.scene(self.paper(), self.plate(), fades=["front"])
        poses = exposure.end_poses(model, "move", "show_front")
        self.assertEqual(poses[0], {"move": 0, "show_front": 0})
        self.assertEqual(len(poses), 1 + 3 + 2)  # show_front rests at one of its ends
        self.assertEqual(len(exposure.end_poses(model, "move")), 3)
        for names in ((), ("other",)):
            with self.assertRaises(ValueError):
                exposure.end_poses(model, *names)

    def test_refusals(self):
        scene = self.scene(self.paper(), self.plate())
        for options in ({"backdrop": ["wall"]}, {"grained": ["wall"]}):
            with self.assertRaises(ValueError):
                self.audit(scene, **options)
        with self.assertRaises(ValueError):
            exposure.audit(self.rt, *scene, [])
        with self.assertRaises(ValueError):
            exposure.audit(self.rt, *scene, [{"move": 0}, {"other": 1}])
        with self.assertRaises(ValueError):
            exposure.audit(self.rt, scene[0], [(2, 2, bytes(4))] * 2, [{"move": 0}])
        with self.assertRaises(RuntimeError):
            exposure.audit(self.rt, scene[0], scene[1][:1], [{"move": 0}])
        with self.assertRaises(ModelError):
            exposure.audit(self.rt, b"broken", scene[1], [{"move": 0}])
        with self.assertRaises(ValueError):
            exposure.Limits(rim=(2, 1))
        # Without a backdrop the figure stands on nothing.
        bare = self.scene(("cloth", 40, 40, 120, 60, _cloth), self.plate())
        self.assertEqual(self.audit(bare, {"move": 1}).found[1]["rim"]["total"], 232)

    def test_resample(self):
        width, height, rgba = _fill(12, 9, lambda x, y: (x * 20, y * 25, 90, 255 if x < 8 else 0))
        moved = self.rt.resample(width, height, rgba, 1, 3, 2, 20, 15)
        for y in range(15):
            for x in range(20):
                u, v, at = x - 3, y - 2, 4 * (y * 20 + x)
                inside = 0 <= u < 8 and 0 <= v < 9
                self.assertEqual(moved[at:at + 4], rgba[4 * (v * 12 + u):4 * (v * 12 + u) + 4] if inside else bytes(4))
        # No dark fringe where the picture ends, and the area shrinks with the square of the scale.
        half = self.rt.resample(*_fill(40, 40, lambda x, y: (200, 100, 50)), .5, 2.5, 2.25, 26, 26)
        self.assertEqual({half[i:i + 3] for i in range(0, len(half), 4) if half[i + 3]}, {bytes((200, 100, 50))})
        self.assertEqual(half[4 * (12 * 26 + 12) + 3], 255)
        self.assertAlmostEqual(sum(half[3::4]) / 255, 400, delta=4)
        for scale, out in ((0, 4), (float("nan"), 4), (1, 0)):
            with self.assertRaises(ValueError):
                self.rt.resample(12, 9, rgba, scale, 0, 0, out, out)


if __name__ == "__main__":
    unittest.main()
