"""Checks of a drawn portrait before it is assembled."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from authoring import artcheck, images
from authoring.model import Runtime
from test_authoring_assemble import EYES, GREEN, H, HAIR, INK, KEY, LIPS, PAPER, SKIN, W, Canvas, draw_pieces, ellipse, outline


def bent(paint, lift):
    """A mouth of one line whose corners lie lift px above its middle."""
    x, y = LIPS
    pixels = bytearray(paint[2])
    for column in range(x - 60, x + 61):
        for row in range(y - 24, y + 24):
            i = 4 * (row * W + column)
            here = abs(row - (y - lift * ((column - x) / 50) ** 2)) < 1.5 and abs(column - x) <= 50
            pixels[i:i + 3] = bytes(INK if here else SKIN)
    return W, H, bytes(pixels)


class ArtcheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = Runtime(Path(os.environ["MORPH2D_LIBRARY"]))
        cls.pieces = draw_pieces()
        cls.found = artcheck.read_map(cls.pieces["segb"])

    def levels(self, checks):
        return {item["check"]: item["level"] for item in checks}

    def test_places_come_from_the_colour_map(self):
        for eye, (x, y) in zip(self.found["eyes"], EYES):
            self.assertLess(abs(eye[0] - x), 2)
        self.assertEqual(len(self.found["ears"]), 1)
        self.assertLess(abs(self.found["mouth"][0] - (LIPS[0] - 46)), 4)
        self.assertFalse(self.found["fixed"])
        with self.assertRaisesRegex(ValueError, "iris"):
            artcheck.read_map(self.pieces["body"])

    def test_mouth_corners_are_measured_in_percent_of_the_width(self):
        for lift in (-6, 0, 3, 12):
            self.assertAlmostEqual(artcheck.corners(bent(self.pieces["body"], lift), self.found["mouth"]), .9 * lift, delta=.8)
        self.assertIsNone(artcheck.corners((W, H, bytes((*SKIN, 255)) * (W * H)), self.found["mouth"]))
        smiling = self.levels(artcheck.check_picture(bent(self.pieces["body"], 12), self.found))
        self.assertEqual((smiling["corners"], smiling["tilt"], smiling["ears"]), ("redraw", "ok", "ok"))
        self.assertEqual(self.levels(artcheck.check_picture(bent(self.pieces["body"], 2), self.found))["corners"], "ok")

    def test_the_pose_is_taken_along_the_line_of_the_eyes(self):
        found = {"eyes": [[100, 100], [200, 100]], "ears": [[60, 130]], "nose": [170, 150], "mouth": [140, 170, 180, 190]}
        self.assertEqual({k: round(v, 3) for k, v in artcheck.pose(found).items()}, {"tilt": 0, "turn": .2, "nod": .375})
        # The same head leaned over by 45 degrees.
        def turned(p):
            return [(p[0] - p[1]) * .5 ** .5, (p[0] + p[1]) * .5 ** .5]
        x, y = turned([160, 180])
        leaned = {"eyes": [turned(p) for p in found["eyes"]], "ears": [turned([60, 130])], "nose": turned([170, 150]), "mouth": [x, y, x, y]}
        self.assertEqual({k: round(v, 3) for k, v in artcheck.pose(leaned).items()}, {"tilt": 45, "turn": .2, "nod": .375})

    def test_hair_pieces_hang_together_and_run_out(self):
        point = outline([(100, 200, 300), (400, 200, 300), (560, 248, 252)])
        crumb = ellipse(500, 300, 12, 12)
        for shapes, pieces, cut in (((point,), "ok", 0), ((point, crumb), "look", 0),
                                    ((outline([(100, 200, 300), (400, 200, 300)]),), "ok", 100)):
            paint = Canvas(GREEN, 0)
            for shape in shapes:
                paint.draw(shape, HAIR)
            (whole, end), box = artcheck.check_hair("lockL", paint.picture())
            self.assertEqual(whole["level"], pieces)
            self.assertAlmostEqual(end["value"], cut, delta=4)
            self.assertEqual(end["level"], "look" if cut else "ok")
            self.assertEqual(box[:3], [200, 100, 300])

    def test_room_matters_most_when_the_clothes_fill_the_canvas(self):
        for fixed, level in ((False, "look"), (True, "redraw")):
            made = self.levels(artcheck.check_room([20, 90, 500, 700], (W, H), fixed))
            self.assertEqual(made, {"room left": level, "room right": "ok", "room top": "ok"})
        paint = Canvas(PAPER).draw(ellipse(300, 300, 100, 120), HAIR)
        for value, goal in zip(artcheck.figure_box(paint.picture(), 360), (200, 180, 400, 360)):
            self.assertAlmostEqual(value, goal, delta=2)

    def test_the_command_reads_a_folder_or_one_picture(self):
        def run(*args):
            text = io.StringIO()
            with mock.patch.object(sys, "argv", ["artcheck", os.environ["MORPH2D_LIBRARY"], *map(str, args)]), contextlib.redirect_stdout(text):
                try:
                    artcheck._main()
                except SystemExit as end:
                    return text.getvalue(), end.code
            return text.getvalue(), 0
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            for one, picture in self.pieces.items():
                (folder / f"{one}.png").write_bytes(images.png(*picture))
            text, _ = run(folder, "--json")
            self.assertEqual(set(json.loads(text)), {"concept", "body", "back", "crown", "lockL", "lockR", "figure"})
            (folder / "smile.png").write_bytes(images.png(*bent(self.pieces["body"], 14)))
            text, code = run(folder / "smile.png", "--map", folder / "segb.png")
            self.assertEqual(code, 1)
            self.assertRegex(text, r"redraw +smile +corners")
            eyes = "eyes=" + ",".join(str(v) for eye in EYES for v in eye)
            places = (eyes, "ear=160,350", "nose=350,400", f"mouth={LIPS[0] - 50},{LIPS[1] - 14},{LIPS[0] + 50},{LIPS[1] + 18}")
            self.assertRegex(run(folder / "smile.png", "--at", *places)[0], r"redraw +smile +corners")
            self.assertIn("--map or --at", run(folder / "smile.png")[1])
            self.assertIn("neither", run(folder / "none")[1] if (folder / "none").mkdir() is None else "")
        self.assertEqual(KEY["ear"], artcheck.KEYS["ear"])


if __name__ == "__main__":
    unittest.main()
