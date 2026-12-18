import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from authoring.flag import flag
from authoring.layers import layer
from authoring.model import Model, ModelError, Runtime, Usage
from authoring.project import Project, SetOffset, SetTriangle, StaleRevision
from authoring.revise_flag import change_end


@unittest.skipUnless(os.getenv("MORPH2D_LIBRARY") and os.getenv("MORPH2D_PLAYER"),
                     "Run CTest with MORPH2D_AUTHORING and Python3_EXECUTABLE")
class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.library = Path(os.environ["MORPH2D_LIBRARY"])
        self.runtime = Runtime(self.library)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = self.root / "source.m2project"
        model = flag()
        model.parts[1].pivot = (16, 32)
        model.parts[1].usages = [Usage("mount", 315, 45, ["wave"])]
        self.project = Project.create(self.path, self.runtime, model)

    def test_edit_and_restore(self):
        p = self.project
        self.assertEqual(p.summary()["revision"], 1)
        self.assertEqual(p.describe("cloth")["pivot"], (16, 32))
        edits = change_end(16)
        self.assertEqual(p.affected(1, edits), {"cloth": [
            dict(joint="mount", start=315, end=45, motions=["wave"])]})
        previous = p.preview(1, 1)
        proposed = p.preview(1, 1, edits)
        self.assertEqual(previous, p.preview(1, 1))
        self.assertNotEqual(previous[1], proposed[1])
        self.assertEqual(p.commit(1, edits), 2)
        self.assertEqual(p.preview(2, 1), proposed)
        self.assertEqual(p.part("pole", 1), p.part("pole", 2))
        self.assertEqual(p.region("cloth", (0, 0, 8, 4), 1), p.region("cloth", (0, 0, 8, 4), 2))
        for rev, expected in [(1, flag()), (2, flag(16))]:
            output = self.root / f"{rev}.m2d"
            receipt = p.export(rev, output)
            self.assertEqual(receipt["asset_sha256"], p.history()[rev-1]["asset_sha256"])
            self.assertEqual(output.read_bytes(), expected.encode())

        subprocess.run([sys.executable, "-c",
                        "from authoring.project import Project, Path, Runtime; import sys; "
                        "Project(Path(sys.argv[1]), Runtime(Path(sys.argv[2]))).restore(2, 1)",
                        self.path, self.library], check=True)
        self.assertEqual(p.summary()["revision"], 3)
        self.assertEqual(p.history()[2]["changes"], {"base": 2, "restore": 1})
        restored = self.root / "restored.m2d"
        p.export(3, restored)
        self.assertEqual(restored.read_bytes(), flag().encode())
        for value in (-1, -.5, 0, .5, 1):
            pixels = self.root / "out.rgba"
            info = subprocess.check_output([os.environ["MORPH2D_PLAYER"], restored,
                                            "bend", str(value), pixels])
            self.assertEqual((json.loads(info), pixels.read_bytes()),
                             self.runtime.preview(flag().encode(), "bend", value))

    def test_atomic_rejection(self):
        p = self.project
        before = p.history()
        for indices, code in [((0, 1, 4), "invalid_index"), ((1, 1, 2), "invalid_triangle")]:
            with self.assertRaises(ModelError) as ctx:
                p.commit(1, change_end(10) + [SetTriangle("cloth", 0, indices)])
            self.assertEqual(ctx.exception.diagnostic["code"], code)
        with self.assertRaises(KeyError):
            p.commit(1, [SetOffset("lost", 1, 1, (0, 5))])
        with self.assertRaises(IndexError):
            p.commit(1, [SetOffset("cloth", 1, -1, (0, 5))])
        with self.assertRaises(ValueError):
            p.export(1, self.path)
        with self.assertRaises(FileExistsError):
            Project.create(self.path, self.runtime, flag(20))
        self.assertEqual(before, p.history())

    def test_stale_editor(self):
        other = Project(self.path, self.runtime)
        other.preview(1, .5, change_end(12))
        self.project.commit(1, change_end(16))
        with self.assertRaises(StaleRevision):
            other.commit(1, change_end(12))
        with self.assertRaises(StaleRevision):
            other.restore(1, 1)
        self.assertEqual(len(other.history()), 2)

    def test_concurrent_writers(self):
        ready = Barrier(2, timeout=5)

        class Editor(Project):
            def _append(self, base, model, changes):
                ready.wait()  # Both candidates have passed validation on revision 1.
                return super()._append(base, model, changes)

        def save(distance):
            try:
                return Editor(self.path, self.runtime).commit(1, change_end(distance))
            except StaleRevision:
                return "stale"

        with ThreadPoolExecutor(max_workers=2) as workers:
            self.assertCountEqual(workers.map(save, (12, 14)), [2, "stale"])
        self.assertEqual(len(self.project.history()), 2)

    def test_collapse_between_valid_keys(self):
        # Rotate the right key by 180 degrees around the origin. Both end
        # triangles retain their winding but collapse halfway from key zero.
        edits = [SetOffset("cloth", 1, i, (-2*x, -2*y))
                 for i, (x, y, _, _) in enumerate(self.project.part("cloth").vertices)]
        with self.assertRaises(ModelError) as ctx:
            self.project.preview(1, 0, edits)
        self.assertEqual(ctx.exception.diagnostic["code"], "invalid_triangle")

    def test_layer(self):
        rgba = bytes.fromhex("ff0000ff" * 4 + "00000000" + "00ff00ff" * 4)
        part, rows = layer("ring", (3, 3), rgba, (1, 2), (2, 3), contour=True)
        self.assertEqual(len(part.triangles), 16)
        model = Model((5, 6), ("p", 0, 0, 1), {"ring": rows}, [part])
        p = Project.create(self.root / "ring.m2project", self.runtime, model)
        self.assertEqual(p.describe("ring")["bounds"], [1, 2, 4, 5])
        self.assertEqual(p.describe("ring")["transparent"], 1)
        self.assertEqual(p.region("ring", (1, 1, 1, 1)), [["00000000"]])
        with self.assertRaises(ValueError):
            p.region("ring", (-1, 0, 1, 1))
        rendered = p.preview(1, 0)[1]
        self.assertEqual(rendered[68:72], bytes(4))
        self.assertEqual(rendered[44:48], rgba[:4])
        dense, _ = layer("ring", (3, 3), rgba, (1, 2), (2, 3), cuts_x=[2])
        self.assertEqual(len(dense.vertices), 6)
