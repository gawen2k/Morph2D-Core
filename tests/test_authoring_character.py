"""One command from drawn pieces, or assembled layers, to a finished character file."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from authoring import character, images, performer
from authoring.model import Runtime
from test_authoring_assemble import draw_pieces
from test_authoring_parallax_face import CANVAS, LAYERS, _source

BOW = "morph2d_motion 1\nid bow\ntitle ko 인사\ngroup gesture\nplay once\nlength 1\ntrack pitch\nkey 0 0\nkey 0.5 -8\nkey 1 0\n"


def _run(*args):
    """The command line, with what it printed and what it ended with."""
    text = io.StringIO()
    with mock.patch.object(sys, "argv", ["character", *map(str, args)]), contextlib.redirect_stdout(text):
        try:
            character._main()
        except SystemExit as end:
            return text.getvalue(), end.code
    return text.getvalue(), 0


class CharacterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = Runtime(Path(os.environ["MORPH2D_LIBRARY"]))
        cls.temp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.temp.name)
        (cls.folder / "figure/motions").mkdir(parents=True)
        source = _source(cls.folder / "figure", [layer for layer in LAYERS if layer[0] not in ("browL", "browR")])
        (cls.folder / "figure/source.json").write_text(json.dumps(source))
        (cls.folder / "figure/motions/bow.motion").write_text(BOW)
        cls.told = []
        cls.report = character.build(cls.rt, cls.folder / "figure", cls.folder / "out", name="작은 그림", say=cls.told.append)
        cls.file = cls.folder / "out/작은 그림.m2c"
        cls.made = character.read(cls.rt, cls.file)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_the_report_says_what_was_done(self):
        self.assertEqual(self.told, ["read", "fit", "convert", "check", "perform", "expressions", "pack"])
        self.assertEqual(self.report, json.loads((self.folder / "out/report.json").read_text()))
        self.assertEqual(self.report["file"], {"name": self.file.name, "bytes": self.file.stat().st_size})
        self.assertIn("bow", self.report["motions"]["names"])
        self.assertEqual(self.report["motions"]["missing_axes"]["smile"], ["brow_in", "brow_out", "brow_mid"])
        self.assertNotIn("bow", self.report["motions"]["missing_axes"])
        self.assertLess(self.report["model"]["worst_vertex"]["px"], 2)
        self.assertEqual(self.report["sheet"][:3], ["calm", "smile", "joy"])
        self.assertIn("mouth_EO", self.report["sheet"])
        wide, high, pixels = images.read_png((self.folder / "out/sheet.png").read_bytes(), self.rt.unfilter)
        rows = -(-len(self.report["sheet"]) // 8)
        self.assertEqual((wide, high), (8 * 240, rows * 320))
        # Every picture of the sheet differs from the first one, so every pose took effect.
        tiles = [b"".join(pixels[4 * ((r * 320 + y) * wide + c * 240):4 * ((r * 320 + y) * wide + (c + 1) * 240)]
                          for y in range(320)) for r, c in (divmod(i, 8) for i in range(len(self.report["sheet"])))]
        self.assertTrue(all(tile != tiles[0] for tile in tiles[1:]))

    def test_the_file_holds_everything_a_host_needs(self):
        with zipfile.ZipFile(self.file) as archive:
            names = set(archive.namelist())
            manifest = json.loads(archive.read("character.json"))
        self.assertEqual((manifest["format"], manifest["version"], manifest["name"]), ("morph2d.character", 1, "작은 그림"))
        self.assertLessEqual({manifest["model"], manifest["setup"], *manifest["motions"],
                              *(item["file"] for item in manifest["textures"])}, names)
        self.assertEqual([item["slot"] for item in manifest["textures"]][0], "blank")
        self.assertEqual(self.made.canvas, CANVAS)
        x, y = self.made.face["eyes"]
        self.assertTrue(130 < x < 230 and 120 < y < 220)
        self.assertEqual(self.made.motions["bow"], BOW.encode())
        frame = performer.perform(self.rt, self.made.model, ["play joy", "settle", "advance 0.01"], setup=self.made.setup,
                                  actions=self.made.motions)["frames"][0]
        info, pixels = self.rt.preview_layered(self.made.model, frame, self.made.buffers())
        self.assertEqual(len(pixels), 4 * CANVAS[0] * CANVAS[1])
        self.assertEqual({part["id"]: part["opacity"] for part in info["parts"] if part["texture"] != "blank"}["joyL"], 1)
        # The same character is written as the same bytes.
        again = self.folder / "again.m2c"
        self.made.write(again)
        self.assertEqual(again.read_bytes(), self.file.read_bytes())

    def test_motions_are_added_without_building_again(self):
        more = self.folder / "more.m2c"
        text, code = _run("add", os.environ["MORPH2D_LIBRARY"], self.file, more, performer.EXTRA / "wink.motion",
                          performer.EXTRA / "sigh.motion")
        self.assertEqual(code, 0, text)
        self.assertLessEqual({"wink", "sigh", "bow", "nod"}, set(json.loads(text)["motions"]))
        made = character.read(self.rt, more)
        self.assertEqual((made.model, made.textures), (self.made.model, self.made.textures))
        frames = performer.perform(self.rt, made.model, ["play wink", "advance 0.05 5"], setup=made.setup,
                                   actions=character._quiet(made.motions))["frames"]
        self.assertEqual((frames[-1]["blink_l"], frames[-1]["blink_r"]), (1, 0))
        broken = self.folder / "broken.motion"
        broken.write_text("morph2d_motion 1\nid broken\nkey 0 1\n")
        for motion, output in ((broken, self.folder / "none.m2c"), (performer.EXTRA / "wink.motion", more)):
            text, code = _run("add", os.environ["MORPH2D_LIBRARY"], self.file, output, motion)
            self.assertTrue(code, text)
        self.assertIn("line 3", _run("add", os.environ["MORPH2D_LIBRARY"], self.file, self.folder / "none.m2c", broken)[1])
        self.assertFalse((self.folder / "none.m2c").exists())

    def test_drawn_pieces_become_a_character(self):
        pieces = self.folder / "pieces"
        pieces.mkdir()
        for name, picture in draw_pieces().items():
            if name != "m_i":
                (pieces / f"{name}.png").write_bytes(images.png(*picture))
        (pieces / "hand.json").write_text(json.dumps({"cut": {"face": [[1, 1, 2, 2]]}}))
        text, code = _run("build", os.environ["MORPH2D_LIBRARY"], pieces, self.folder / "made")
        report = json.loads((self.folder / "made/report.json").read_text())
        self.assertEqual(code, int(report["check"]["defects"] > 0), text)
        self.assertEqual(text.splitlines()[:6], ["assemble", "fit", "convert", "check", "perform", "expressions"])
        self.assertTrue(any("m_i.png" in note for note in report["notes"]))
        self.assertEqual(report["motions"]["missing_axes"], {})
        self.assertLess(report["model"]["worst_vertex"]["px"], 3)
        # The drawn mouth is level, so every expression takes its corners where it should.
        faces = report["expressions"]["faces"]
        self.assertAlmostEqual(report["expressions"]["rest_corners"], 0, delta=1.5)
        self.assertEqual([word for item in faces.values() for word in item["weak"] if "corners" in word], [])
        self.assertTrue(faces["angry"]["corners"] < -7 and faces["smile"]["corners"] > 4)
        made = character.read(self.rt, self.folder / "made/pieces.m2c")
        self.assertIn("shape I show_e ", made.setup)
        self.assertTrue((self.folder / "made/work/rig.json").exists())
        self.assertIn("not an empty folder", _run("build", os.environ["MORPH2D_LIBRARY"], pieces, self.folder / "made")[1])

    def test_what_is_missing_or_wrong_is_named(self):
        empty = self.folder / "empty"
        empty.mkdir()
        for args, words in (((empty, self.folder / "x"), "body.png"),
                            ((self.folder / "figure", self.folder / "x", "--name", "a/b"), "name"),
                            ((self.folder / "figure", self.folder / "x", "--motions", empty), "motion")):
            self.assertIn(words, str(_run("build", os.environ["MORPH2D_LIBRARY"], *args)[1]))
        self.assertFalse((self.folder / "x").exists())
        bad = self.folder / "bad.m2c"
        bad.write_bytes(b"nothing")
        with self.assertRaisesRegex(ValueError, "not a character file"):
            character.read(self.rt, bad)
        with zipfile.ZipFile(bad, "w") as archive:
            archive.writestr("character.json", json.dumps({"format": "morph2d.character", "version": 9}))
        with self.assertRaisesRegex(ValueError, "version 1"):
            character.read(self.rt, bad)


if __name__ == "__main__":
    unittest.main()
