"""Motion files and speech played on a small parallax portrait."""

import os
import tempfile
import unittest
from pathlib import Path

from authoring import parallax, performer
from authoring.model import ModelError, Runtime
from test_authoring_parallax_face import LAYERS, _source


class PerformerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = Runtime(Path(os.environ["MORPH2D_LIBRARY"]))
        with tempfile.TemporaryDirectory() as folder:
            cls.made, cls.bare = (parallax.convert(parallax.Rig(parallax.describe(
                _source(Path(folder), layers), Path(folder), mesh=4)), grid=4)
                for layers in (LAYERS, [layer for layer in LAYERS if not layer[0].startswith(("brow", "joy", "back", "lock"))]))
        cls.data, cls.setup = cls.made.model.encode(), performer.setup(cls.made)
        cls.ranges = {axis[0]: axis[1:4] for axis in [cls.made.model.parameter, *cls.made.model.axes]}

    def run_script(self, *script, **options):
        return performer.perform(self.rt, self.data, list(script), setup=options.pop("setup", self.setup), **options)

    def test_every_motion_fits_a_portrait(self):
        actions = performer.motions(performer.STANDARD, performer.EXTRA)
        self.assertGreaterEqual(set(actions), {
            "breathe", "blink", "breeze", "look_around", "talk", "ask", "calm", "smile", "joy", "sad", "worry", "angry",
            "surprise", "shy", "nod", "shake", "head_tilt", "wink", "sigh", "doze", "glance", "fake_smile"})
        self.assertEqual(self.run_script("advance 0.1", actions=actions)["missing"], {})
        rest = {name: value[1] for name, value in self.ranges.items()}
        for name, data in actions.items():
            alone = {name: data.replace(b"\nstart", b"\n# start")}
            result = self.run_script(f"play {name}", "advance 0.05 200", actions=alone)
            seen = {axis for frame in result["frames"] for axis, value in frame.items() if abs(value - rest[axis]) > .01}
            self.assertEqual(bool(seen), name != "calm", name)
            for axis, (low, _, high) in self.ranges.items():
                self.assertTrue(all(low <= frame[axis] <= high for frame in result["frames"]), (name, axis))
            if b"play once" in data:  # a gesture leaves nothing behind
                self.assertTrue(all(abs(value - rest[axis]) < .01 for axis, value in result["frames"][-1].items()), name)

    def test_a_figure_with_fewer_layers_plays_what_it_can(self):
        result = performer.perform(self.rt, self.bare.model.encode(), ["play joy", "settle", "advance 0.01"],
                                   setup=performer.setup(self.bare))
        self.assertEqual(result["missing"]["joy"], ["brow_in", "brow_out", "brow_mid", "joy"])
        self.assertNotIn("nod", result["missing"])
        self.assertGreater(result["frames"][0]["smile"], .8)

    def test_speech_moves_the_mouth_and_the_face(self):
        still = {name: data for name, data in performer.motions().items() if name not in ("blink", "look_around")}
        result = self.run_script("say {joy}안녕, 오늘 어때?", "advance 0.02 200", actions=still)
        speech, frames = result["speeches"][0], result["frames"]
        self.assertEqual((speech["text"], speech["marks"]), ("안녕, 오늘 어때?", [[0, "joy"]]))
        self.assertEqual((len(speech["starts"]), len(speech["questions"])), (len(speech["text"]), 1))
        self.assertLess(speech["length"], 4)
        self.assertTrue(all(max(frame["lips"], *(frame[f"show_{shape}"] for shape in "aeo")) == 1 for frame in frames))
        # One picture at a time: two half shown mouths look like a double outline.
        self.assertTrue(all(sorted([frame["lips"], *(value for name, value in frame.items() if name.startswith("show_"))])[-2] == 0 for frame in frames))
        during = frames[:int(speech["length"] / .02)]
        self.assertTrue(all(max(frame[axis] for frame in during) > .99 for axis in ("show_a", "show_e", "show_o", "joy")))
        self.assertGreater(max(frame["mouth_b"] for frame in during), 10)
        self.assertGreater(max(frame["yaw"] for frame in during) - min(frame["yaw"] for frame in during), 2)
        self.assertEqual((frames[-1]["lips"], round(frames[-1]["mouth_b"], 3)), (1, 0))

    def test_hosts_steer_through_inputs(self):
        still = {name: data for name, data in performer.motions().items() if b"start always" not in data}
        first, last = (self.run_script("set yaw 9", "set wide 0.1", "advance 0.03 40", actions=still)["frames"][i] for i in (4, -1))
        self.assertLess(first["sway_x"], -.3)  # hair stays behind
        self.assertAlmostEqual(last["gaze_x"], -.045 * 9, 2)  # the eyes keep to the viewer
        half = (self.made.rig.closed[2] - self.made.rig.closed[0]) / 2
        self.assertAlmostEqual(last["mouth_r"], .1 * half, 2)
        self.assertAlmostEqual(last["mouth_l"], -.1 * half, 2)
        with self.assertRaises(ModelError) as error:
            self.run_script("set nose 1")
        self.assertEqual(error.exception.diagnostic["target"], "nose")

    def test_the_seed_decides_when_eyes_blink(self):
        def blinks(seed):
            return [frame["blink_l"] for frame in self.run_script("advance 0.05 200", seed=seed)["frames"]]
        self.assertEqual(blinks(3), blinks(3))
        self.assertNotEqual(blinks(3), blinks(4))
        self.assertEqual(max(blinks(3)), 1)

    def test_a_folder_adds_and_replaces_motions(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            with self.assertRaisesRegex(ValueError, "motion"):
                performer.motions(folder)
            (folder / "nod.motion").write_text("morph2d_motion 1\nid nod\nplay hold\ntrack pitch\nkey 0 5\n")
            (folder / "bow.motion").write_text("morph2d_motion 1\nid bow\nplay hold\ntrack pitch\nkey 0 -8\n")
            actions = {name: data for name, data in performer.motions(performer.STANDARD, folder).items()
                       if b"start always" not in data}
            frames = [self.run_script(f"play {name}", "settle", "advance 0.01", actions=actions)["frames"][0]
                      for name in ("nod", "bow")]
            self.assertEqual([round(frame["pitch"]) for frame in frames], [5, -8])
            broken = dict(actions, bow=b"morph2d_motion 1\nid bow\ntrack pitch\nkey 1 2\n")
            with self.assertRaises(ModelError) as error:
                self.run_script("advance 0.1", actions=broken)
            self.assertEqual((error.exception.diagnostic["target"], error.exception.diagnostic["path"]), ("bow", "line 4"))

    def test_wrong_scripts_and_version_2_models_are_refused(self):
        for line in ("dance", "play", "play nobody", "play nod x", "advance", "advance -1", "advance 1 0", "set yaw"):
            with self.assertRaises(ModelError):
                self.run_script(line)
        plain = parallax.convert(self.made.rig, plain=True, grid=4)
        with self.assertRaisesRegex(ValueError, "version 2"):
            performer.setup(plain)


if __name__ == "__main__":
    unittest.main()
