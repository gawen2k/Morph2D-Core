"""The player page: how it is put together, and in a browser whether it draws and does what it says.

The browser part needs a compiled engine (MORPH2D_PAGE_ENGINE, written by `python -m authoring.page --engine`), Node and
Playwright (MORPH2D_PLAYWRIGHT, unless Node finds it itself). Without the engine that part is skipped.
"""

import base64
import contextlib
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from authoring import character, images, page, performer
from authoring.model import Runtime
from test_authoring_parallax_face import LAYERS, _source

ENGINE = os.environ.get("MORPH2D_PAGE_ENGINE")


def _package(path: Path, **manifest) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("character.json", json.dumps({"format": "morph2d.character", "version": 1, **manifest}))
    return path


class PageTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.engine = self.folder / "engine.js"
        self.engine.write_text("const createEngine=0;/* __BUNDLE__ __PAGE__ */")

    def run_main(self, *args):
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            code = page.main([str(a) for a in args])
        return code, text.getvalue()

    def test_everything_is_inside_one_file(self):
        one = _package(self.folder / "one.m2c", name="</script><b>")
        two = _package(self.folder / "two.m2c")
        extra = self.folder / "extra.js"
        extra.write_text("addEventListener('morph2d',()=>{})\n")
        code, said = self.run_main(self.folder / "new/page.html", one, two, "--engine", self.engine, "--script", extra, "--title", "A <b>")
        self.assertEqual(code, 0, said)
        text = (self.folder / "new/page.html").read_text()
        bundle = json.loads(re.search(r"const BUNDLE=(.*);</script>", text)[1])
        self.assertEqual([item["name"] for item in bundle], ["</script><b>", "two"])
        self.assertEqual(base64.b64decode(bundle[0]["data"]), one.read_bytes())
        self.assertIn("<title>A &lt;b&gt;</title>", text)
        # The engine's own text is left alone, even where it looks like a slot of the page.
        self.assertIn(self.engine.read_text(), text)
        self.assertIn(extra.read_text(), text)
        self.assertEqual(text.count("</script"), 4)
        self.assertNotRegex(text.replace(self.engine.read_text(), ""), "__[A-Z]+__|https?://")

    def test_what_cannot_be_built_is_named(self):
        target = self.folder / "page.html"
        wrong = self.folder / "wrong.js"
        wrong.write_text("'</script>'")
        for args, words in (((_package(self.folder / "old.m2c", version=2), "--engine", self.engine), "old.m2c"),
                            ((self.engine, "--engine", self.engine), "zip"),
                            (("--engine", wrong), "wrong.js"),
                            (("--engine", self.engine, "--script", self.folder / "none.js"), "none.js")):
            code, said = self.run_main(target, *args)
            self.assertEqual(code, 1)
            self.assertIn(words, said)
        with mock.patch.dict(os.environ, {"PATH": ""}):
            self.assertIn("em++", self.run_main(target)[1])
        self.assertFalse(target.exists())


@unittest.skipUnless(ENGINE, "MORPH2D_PAGE_ENGINE is not set")
class BrowserTest(unittest.TestCase):
    def test_the_page_draws_and_does_what_it_says(self):
        rt = Runtime(Path(os.environ["MORPH2D_LIBRARY"]))
        script = Path(__file__).with_name("page.cjs")
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "figure").mkdir()
            (folder / "figure/source.json").write_text(json.dumps(_source(folder / "figure", LAYERS)))
            character.build(rt, folder / "figure", folder / "out", name="drawn", say=lambda _: None)
            file = folder / "out/drawn.m2c"
            page.write(folder / "page.html", Path(ENGINE), [file, file])
            page.write(folder / "empty.html", Path(ENGINE))
            runs = [subprocess.Popen(["node", script, folder / name, folder / "seen", performer.EXTRA / "wink.motion", file, *parts],
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                    for name, parts in (("page.html", []), ("empty.html", ["empty"]))]
            for run in runs:
                said = run.communicate(timeout=240)[0]
                self.assertEqual(run.returncode, 0, said)
            # The page draws what the engine draws from the same axis values.
            made = character.read(rt, file)
            axes = [line.split()[1] for line in made.model.decode().splitlines() if line.startswith(("parameter ", "axis "))]
            for pose in json.loads((folder / "seen/poses.json").read_text()):
                with self.subTest(pose["name"]):
                    wide, high, seen = images.read_png((folder / f"seen/pose-{pose['name']}.png").read_bytes(), rt.unfilter)
                    self.assertEqual((wide, high), made.canvas)
                    _, own = rt.preview_layered(made.model, dict(zip(axes, pose["axes"])), made.buffers())
                    self.assertLess(images.compare_rgba(own, seen)["mean_delta"], .5)


if __name__ == "__main__":
    unittest.main()
