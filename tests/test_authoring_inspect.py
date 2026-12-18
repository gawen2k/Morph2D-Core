import os
from pathlib import Path
import tempfile
import unittest

from authoring.hierarchy import hierarchy
from authoring.images import compare
from authoring.inspect_pose import View, inspect
from authoring.model import Runtime
from authoring.repair_flag import example


@unittest.skipUnless(os.getenv("MORPH2D_LIBRARY"),
                     "Use CTest with the authoring build")
class Inspection(unittest.TestCase):
    def setUp(self):
        self.runtime = Runtime(Path(os.environ["MORPH2D_LIBRARY"]))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"flag.m2project"

    def test_fix(self):
        rev, before, after, trials = example(self.path, self.runtime)
        self.assertEqual(rev, 3)
        self.assertEqual(trials, ["regression", "improved", "improved"])
        self.assertEqual({d["code"] for f in before for d in f.issues}, {"gap", "flip"})
        for a, b in zip(before, after):
            self.assertFalse(b.issues)
            if not a.issues:
                self.assertEqual(a, b)
        self.assertEqual(compare(hierarchy(), before[2], after[2]).count("<svg"), 3)

    def test_budget(self):
        rev, _, frames, trials = example(self.path, self.runtime, 1)
        self.assertEqual((rev, trials), (2, ["regression"]))
        self.assertTrue(frames[2].issues)

    def test_probes(self):
        model = hierarchy()
        model.bindings[1].mask = "pole"
        model.deformers[0].samples[2].offsets[4] = (-15, 10)
        views = [View({}), View({"bend": 1}, .1, {(57, 48): 0}, ("pole",))]
        frames = inspect(self.runtime, model, views, jump=5)
        self.assertEqual({d["code"] for d in frames[1].issues},
                         {"shrink", "jump", "missing", "leak"})

    def test_time_series(self):
        model = hierarchy()
        keys = [(0, 0), (.5, 1), (1, 1)]
        times = [i/60 for i in range(121)]
        bend = self.runtime.track(model, "bend", keys, times, rate=12)
        self.assertEqual(bend[::2], self.runtime.track(model, "bend", keys, times[::2], rate=12))
        tilt = self.runtime.track(model, "tilt", [(0, 0), (.5, 30)], times)
        frames = inspect(self.runtime, model,
                         [View(dict(tilt=t, bend=b), s) for t, b, s in zip(tilt, bend, times)],
                         seams=[("cloth", 0, "pole", 4)], jump=4)
        self.assertFalse([d for f in frames for d in f.issues])
        self.assertLess(bend[30], .9)
        self.assertAlmostEqual(bend[-1], 1, places=5)
        with self.assertRaises(ValueError):
            self.runtime.track(model, "bend", keys, [1, 0])
