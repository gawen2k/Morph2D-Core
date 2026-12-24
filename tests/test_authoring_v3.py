"""Model version 3: larger limits, opacity keys and deformers keyed on two axes."""

import os
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from authoring import model as format
from authoring.hierarchy import hierarchy
from authoring.inspect_pose import View, grid_changes, inspect
from authoring.layered import RootControl
from authoring.model import Binding, Deformer, Model, ModelError, Part, Runtime, Sample
from authoring.project import Project, SetGrid
from authoring.quality import Clearance, audit

SQUARE = ([(0, 0, 0, 0), (4, 0, 1, 0), (4, 4, 1, 1), (0, 4, 0, 1)], [(0, 1, 2), (0, 2, 3)])


def layers(*colours):
    textures = {f"t{i}": [[colour]] for i, colour in enumerate(colours)}
    return textures, [Part(f"p{i}", f"t{i}", *SQUARE, []) for i in range(len(colours))]


@unittest.skipUnless(os.getenv("MORPH2D_LIBRARY"), "Run with the authoring library")
class VersionThreeTests(unittest.TestCase):
    def setUp(self):
        self.runtime = Runtime(Path(os.environ["MORPH2D_LIBRARY"]))

    def test_earlier_models_keep_their_version_and_meaning(self):
        rig = hierarchy()
        old = rig.encode()
        self.assertTrue(old.startswith(b"morph2d 2\n"))
        new = rig._encode(3)
        self.assertTrue(new.startswith(b"morph2d 3\n"))
        for values in ({}, {"tilt": 30, "bend": -1}, {"tilt": -12, "bend": 0.4}):
            before, pixels = self.runtime.preview_many(old, values)
            after, same = self.runtime.preview_many(new, values)
            self.assertEqual(pixels, same)
            self.assertEqual([part.pop("opacity") for part in after["parts"]], [1, 1])
            self.assertEqual(before, after)

    def test_limits_rise_only_in_version_three(self):
        textures, parts = layers("ffffffff")
        chain = [Deformer(f"d{i}", f"d{i - 1}" if i else None, "x", [Sample(0, 0, (0, 0))]) for i in range(65)]
        small = Model((4, 4), ("x", 0, 0, 1), textures, parts, deformers=chain[:64], bindings=[Binding("p0", "d63")])
        self.assertTrue(small.encode().startswith(b"morph2d 2\n"))
        large = Model((4, 4), ("x", 0, 0, 1), textures, parts, deformers=chain, bindings=[Binding("p0", "d64")])
        self.assertTrue(large.encode().startswith(b"morph2d 3\n"))
        self.runtime.preview(large.encode(), "x", 0)
        with self.assertRaises(ModelError) as error:
            self.runtime.preview(large._encode(2), "x", 0)
        self.assertEqual(error.exception.diagnostic["code"], "invalid_count")
        more = [Deformer(f"d{i}", None, "x", [Sample(0, 0, (0, 0))]) for i in range(format.MAX_DEFORMERS + 1)]
        with self.assertRaises(ModelError):
            self.runtime.preview(Model((4, 4), ("x", 0, 0, 1), textures, parts, deformers=more).encode(), "x", 0)

        big = Model((4, 4), ("x", 0, 0, 1), {"t0": [["ff0000ff"] * 1000] * 1000}, parts)
        data = big.encode()
        self.assertGreater(len(data), format.LEGACY_BYTES)
        self.assertLess(len(data), format.MAX_BYTES)
        self.assertTrue(data.startswith(b"morph2d 3\n"))
        self.assertEqual(self.runtime.preview(data, "x", 0)[1][:4], b"\xff\x00\x00\xff")
        with self.assertRaises(ModelError) as error:
            self.runtime.preview(big._encode(1), "x", 0)
        self.assertEqual(error.exception.diagnostic["code"], "too_large")

    def test_opacity_keys_fade_a_part(self):
        textures, parts = layers("0000ffff", "ff0000ff")
        rig = Model((4, 4), ("x", 0, 0, 1), textures, parts, axes=[("show", 0, 0, 1, "clamp")],
                    bindings=[Binding("p1", opacity=0.5, fade_axis="show", fades=[(0, 0), (1, 1)])])
        data = rig.encode()
        self.assertTrue(data.startswith(b"morph2d 3\n"))
        hidden, pixels = self.runtime.preview_many(data, {})
        self.assertEqual([(part["id"], part["opacity"]) for part in hidden["parts"]], [("p0", 1), ("p1", 0)])
        self.assertEqual(pixels[:4], bytes([0, 0, 255, 255]))
        half, pixels = self.runtime.preview_many(data, {"show": 0.5})
        self.assertEqual(half["parts"][1]["opacity"], 0.25)
        self.assertEqual(pixels[:4], bytes([64, 0, 191, 255]))
        with self.assertRaises(ValueError):
            Model((4, 4), ("x", 0, 0, 1), textures, parts, bindings=[Binding("p1", fades=[(0, 0)])]).encode()
        rig.bindings[0].fades[1] = (1, 2)
        with self.assertRaises(ModelError) as error:
            self.runtime.preview_many(rig.encode(), {})
        self.assertEqual(error.exception.diagnostic["code"], "invalid_opacity")

    def lattice(self):
        textures, parts = layers("ffffffff")
        corners = {(0, 0): 0, (1, 0): 4, (0, 1): 0, (1, 1): 12}
        samples = [Sample(a, 0, (0, 0), [(corners[a, b], 0)] * 4, second=b) for b in (0, 1) for a in (0, 1)]
        return Model((4, 4), ("x", 0, 0, 1), textures, parts,
                     axes=[("a", 0, 0, 1, "clamp"), ("b", 0, 0, 1, "clamp")],
                     deformers=[Deformer("g", None, "a", samples, (2, 2, 0, 0, 4, 4), second="b")],
                     bindings=[Binding("p0", "g")])

    def test_two_axis_keys_hold_what_two_stages_cannot(self):
        rig = self.lattice()
        data = rig.encode()
        self.assertIn(b"deformer g . a b 2 2 0 0 4 4 2 2\nsample 0 0 0 0 0 ", data)
        for (a, b), x in {(0, 0): 0, (1, 0): 4, (0, 1): 0, (1, 1): 12, (0.5, 0.5): 4, (1, 0.25): 6}.items():
            info, _ = self.runtime.preview_many(data, {"a": a, "b": b})
            self.assertEqual(info["parts"][0]["vertices"][0], [x, 0])
        ragged = deepcopy(rig)
        ragged.deformers[0].samples.pop()
        with self.assertRaises(ValueError):
            ragged.encode()
        mixed = deepcopy(rig)
        mixed.deformers[0].samples[0].second = None
        with self.assertRaises(ValueError):
            mixed.encode()
        half = deepcopy(rig)
        half.deformers[0].samples[0].second = half.deformers[0].samples[1].second = None
        with self.assertRaises(ValueError):
            half.encode()
        swapped = deepcopy(rig)
        swapped.deformers[0].samples[2].value = 0.5
        with self.assertRaises(ModelError) as error:
            self.runtime.preview_many(swapped.encode(), {})
        self.assertEqual(error.exception.diagnostic["code"], "invalid_key")

    def test_checks_skip_parts_that_are_faded_out(self):
        textures, parts = layers("0000ffff", "ff0000ff")
        # At fold 1 the grid turns p1 inside out and moves it far away.
        fold = [Sample(0, 0, (0, 0), [(0, 0)] * 4), Sample(1, 0, (0, 0), [(60, 0), (40, 0), (60, 0), (40, 0)])]
        rig = Model((4, 4), ("x", 0, 0, 1), textures, parts,
                    axes=[("fold", 0, 0, 1, "clamp"), ("show", 0, 1, 1, "clamp")],
                    deformers=[Deformer("g", None, "fold", fold, (2, 2, 0, 0, 4, 4))],
                    bindings=[Binding("p1", "g", fade_axis="show", fades=[(0, 0), (1, 1)])])
        limits = dict(seams=[("p0", 0, "p1", 0)], jump=5)
        extra = dict(contacts=[Clearance(("p1", 0), ("p0", 0), (1, 0), 0)], pins=[(("p1", 0), (0, 0), 1)])

        def codes(frames):
            return [{issue["code"] for issue in frame.issues} for frame in frames]
        shown = [View({"fold": 0}), View({"fold": 1})]
        self.assertEqual(codes(inspect(self.runtime, rig, shown, **limits)), [set(), {"flip", "jump", "gap"}])
        self.assertEqual(codes(audit(self.runtime, rig, shown, **extra, **limits)),
                         [set(), {"flip", "jump", "gap", "contact", "drift", "stretch"}])
        faded = [View({"fold": 0}), View({"fold": 1, "show": 0}), View({"fold": 0})]
        self.assertEqual(codes(inspect(self.runtime, rig, faded, **limits)), [set()] * 3)
        self.assertEqual(codes(audit(self.runtime, rig, faded, **extra, **limits)), [set()] * 3)
        # A part that the view asks for still has to be seen.
        wanted = inspect(self.runtime, rig, [View({"show": 0}, visible=("p1",))])
        self.assertEqual(codes(wanted), [{"occluded"}])

    def test_wrap_root_drops_the_closing_key_of_every_row(self):
        samples = [Sample(a, a + 10 * b, (2, 2), second=b) for b in (0, 1) for a in (0, 120, 240, 360)]
        root = Deformer("g", None, "spin", samples, second="lift")
        closed = RootControl("spin", root, 0, 0, 360, "wrap").compile()
        self.assertEqual([(s.value, s.second) for s in closed.samples],
                         [(a, b) for b in (0, 1) for a in (0, 120, 240)])
        textures, parts = layers("ffffffff")
        rig = Model((4, 4), ("lift", 0, 0, 1), textures, parts, axes=[("spin", 0, 0, 360, "wrap")],
                    deformers=[closed], bindings=[Binding("p0", "g")])
        self.runtime.preview_many(rig.encode(), {"spin": 300, "lift": 0.5})
        samples[-1].degrees += 5
        with self.assertRaises(ValueError):
            RootControl("spin", root, 0, 0, 360, "wrap").compile()

    def test_projects_store_and_edit_the_new_fields(self):
        rig = self.lattice()
        rig.axes.append(("show", 0, 1, 1, "clamp"))
        rig.bindings[0].fade_axis, rig.bindings[0].fades = "show", [(0, 0.5), (1, 1)]
        with tempfile.TemporaryDirectory() as directory:
            project = Project.create(Path(directory) / "rig.m2project", self.runtime, rig)
            self.assertEqual(project.candidate(1, []).encode(), rig.encode())
            revision = project.commit(1, [SetGrid("g", 1, 0, (20, 0), second=1)])
            info, _ = project.preview(revision, {"a": 1, "b": 1, "show": 0})
            self.assertEqual((info["parts"][0]["vertices"][0], info["parts"][0]["opacity"]), ([20, 0], 0.5))
            self.assertEqual(project.preview(revision, {"a": 1, "b": 0})[0]["parts"][0]["vertices"][0], [4, 0])
            with self.assertRaises(KeyError):
                project.candidate(revision, [SetGrid("g", 1, 0, (20, 0))])
            edited = project.candidate(revision, [])
            self.assertEqual(list(grid_changes(edited, rig)), [[SetGrid("g", 1, 0, (12, 0), 1)]])


if __name__ == "__main__":
    unittest.main()
