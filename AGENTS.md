# Guide for coding agents

Morph2D animates 2D artwork with deforming meshes. You, the agent, operate the authoring tools: build or change a model through the Python API, render it, look at the result, correct it. The person describes what they want and reviews pictures or a playable page. Do not ask them to move points or edit files. The finished model plays in a C++20 runtime without Python or an LLM.

Answer in the user's language. Read this file first, then only the document your task needs. Specifications without an English link exist in Korean only; their code blocks and field names are usable as they are.

## Set up

Needs a C++20 compiler, CMake 3.20 or later, Ninja and Python 3.12. No Python packages. Run everything from the repository root.

```sh
cmake -S . -B build/author -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DMORPH2D_AUTHORING=ON -DPython3_EXECUTABLE="$(command -v python3)"
cmake --build build/author
```

`build/author/libmorph2d_authoring.so` is the library that the tools below ask for. Rebuild it after changing C++ code. Write results under `build/` or `out/`; git ignores both.

## Pick the document for the request

| The user wants | Read | Main tools |
| --- | --- | --- |
| A new character portrait that moves | [artwork-draw skill](docs/llm-skills/artwork-draw.en.md) | your image generator, `authoring.artcheck`, `authoring.character build` |
| An existing portrait to move with its shapes unchanged | [artwork-split skill](docs/llm-skills/artwork-split.en.md) | `authoring.artwork`, then `authoring.parallax` |
| A moving character file from drawn pieces or finished portrait layers | [character files](docs/specs/character.md) | `authoring.character build`, `add` |
| One step of that again: assembly, margin, conversion, end poses | [assembler](docs/specs/assemble.en.md), [parallax converter](docs/specs/parallax.md) | `authoring.assemble`, `authoring.parallax fit`, `describe`, `convert --check` |
| New or changed expressions, gestures, blinking, talking | [motion files and performer](docs/specs/performer.md) | a `.motion` file, `authoring.performer`, `morph2d::Performer` |
| A page to try a character in the browser | [character page](docs/specs/page.md) | `authoring.page` (needs Emscripten the first time) |
| Anything else in layers: full figure, animal, prop, clothing, scenery, UI | [layered rigging](docs/specs/layered.md) and the example below | `authoring.artwork`, `authoring.layered` |
| A small change to a saved model, or an earlier version back | [revisions](docs/specs/authoring.md) | `authoring.project` |
| Movement on a clock, directions, sprite sheets | [playback and rigging tools](docs/specs/playback.md) | `authoring.rigs`, `authoring.sheets` |
| The model in a C++ app, a browser page or Godot | [SDK guide](docs/dev/playback.md), [Godot](docs/dev/godot.md) | `morph2d_player`, `morph2d_scene` |
| To read or write a model file | [v1](docs/specs/model-v1.md), [v2](docs/specs/model-v2.md), [v3](docs/specs/model-v3.md), [external textures](docs/specs/external-textures.md) | `authoring.model` |

`artcheck`, `assemble`, `character`, `page`, `parallax`, `parallax_page`, `flag`, `revise_flag`, `repair_flag`, `sheets`, `viewer` and `probe` are commands: `python3 -m authoring.<name> --help`. The other modules are libraries to import.

To try the portrait tools without artwork, take a figure out of the demo page as shown in the [README](README.md#portrait-skills).

## Example: rig two layers

This runs as it is. It makes its own two pictures, moves them, adds cloth physics, checks the result and writes a page the user can open. Save it as `build/first_rig.py` and run `PYTHONPATH=. python3 build/first_rig.py`.

```python
from math import pi, sin
from pathlib import Path

from authoring import exposure, images, layered, viewer
from authoring.inspect_pose import View
from authoring.model import Runtime
from authoring.quality import audit

SIZE = W, H = 320, 320
OUT = Path("build/first-rig")
OUT.mkdir(parents=True)  # export_scene refuses to overwrite, so use a new folder for each version
runtime = Runtime(Path("build/author/libmorph2d_authoring.so"))


def block(x0, y0, x1, y1, color):
    """Stand-in artwork. For a real layer use images.read_png(path.read_bytes())[2]."""
    rgba = bytearray(W * H * 4)
    for y in range(y0, y1):
        for x in range(x0, x1):
            shade = (x * 7 + y * 5) % 23
            rgba[(y * W + x) * 4:(y * W + x + 1) * 4] = bytes([c - shade for c in color] + [255])
    return bytes(rgba)


# Full-canvas RGBA layers, back to front. The scarf goes on for 30 px under the bar that covers its top.
rig = layered.LayeredRig(SIZE, (
    layered.LayerSpec("scarf", block(140, 100, 180, 270, (220, 70, 70)), "scarf", sway=layered.AnchoredSway(
        anchor=(160, 115), direction=(0, 1), length=155, tip=(40, 0), material="cotton")),
    layered.LayerSpec("bar", block(80, 60, 240, 130, (120, 90, 60)), "bar"),
), roots=(layered.RootControl("shift", layered.translation_deformer("shift", "shift", None, SIZE, (40, 0))),))
model = rig.model()
renderer = rig.bind(runtime, model)
assert rig.verify_rest(runtime, model)["max_delta"] == 0  # the rest pose is the artwork, pixel for pixel

# The scarf lags behind the bar. tip points the way shift moves; a tip that points the other way needs a negative scale.
frames = rig.bake_secondary(runtime, 2.0, hz=30, loop=True, root_curves={"shift": lambda t: sin(pi * t)},
                            acceleration_axis="shift", acceleration_scale=60000)
print("sway", min(f["scarf"] for f in frames), max(f["scarf"] for f in frames))

shown = audit(renderer, model, [View(f, i / 30) for i, f in enumerate(frames)])
print("mesh issues", [issue for frame in shown for issue in frame.issues])
found = exposure.audit(runtime, model, renderer.textures, exposure.end_poses(model, "shift", "scarf"))
print("artwork issues", found.issues)

for index in (0, 15, 30, 45):
    (OUT / f"frame{index}.png").write_bytes(images.png(W, H, shown[index].rgba))
rig.export_scene(runtime, OUT / "scene", model, frames, 30, loop=True)
viewer.write_layered_viewer(OUT / "viewer.html", title="First rig", canvas=SIZE, original_rgba=shown[0].rgba,
                            frames_rgba=[frame.rgba for frame in shown], fps=30, loop=True,
                            layers=[(layer.label, layer.rgba) for layer in rig.layers])
```

It prints a sway of about ±0.41 and two empty lists. `build/author/morph2d_scene build/first-rig/scene build/half.rgba 0.5` plays the export without Python and gives the same pixels as frame 15.

- Coordinates are canvas pixels with y pointing down. An axis such as `shift` runs from -1 to 1.
- `acceleration_scale` has no unit. Print the sway: near 0 means nobody will see it, ±1 means it hits the limit.
- One flat picture: cut it with `artwork.split_layer`. PSD and OpenRaster files: `artwork.load_psd`, `artwork.read_ora`.

## Check before you show anything

1. Render the rest pose, both ends of every axis, the corners where axes combine and a few frames in between.
2. Open the pictures and look at them. A tool that reports nothing does not mean the picture looks right.
3. Run the checks. They find different faults:
   - `authoring.quality.audit`, which includes `inspect_pose.inspect`: triangles that flip, shrink or stretch, seams that open, jumps between frames ([codes and limits](docs/specs/playback.md)).
   - `authoring.exposure.audit`: cut edges, flat fills and gaps that were hidden at rest ([what it finds](docs/specs/exposure.md)). `convert --check` and `character build` run it for portraits.
   - `authoring.artcheck`: pose, corners of the mouth, eyebrows, number of ears and margins of portrait artwork, before the pieces are assembled.
   - `character build` also reports expressions that are too weak in `notes` of `report.json`. Look at `sheet.png`: it shows every expression, mouth shape and end pose.
4. Fix the layer or the rig and render the same poses again. `images.difference` and `exposure.compare` show what changed.
5. Give the user a page or a few stills, and say what you did not check.

## What it does not do

- The portrait tools need a three-quarter view with one visible ear. A frontal view with both ears was tried and given up; the assembler cannot handle it. Glasses and hair ornaments do not move separately.
- There is no speech engine. `speak` makes mouth shapes from Korean or English text, and they can follow any voice whose sound timings you supply.
- The public demo pages are built separately from `authoring.page` and contain two voice models that are not in this repository.
- Nothing finds the parts of a finished picture for you. `artwork.split_layer` cuts along paths you give it.
- Portraits were tested up to 15° of turn, 10° of nod and 16° of tilt. A larger turn needs artwork drawn from another angle.
- The artwork-draw procedure has been carried through on six portraits of women, from anime styles to realistic proportions. Expect to adjust it for other styles.
- Tested on Linux ARM64; CI runs on Ubuntu x86-64.

## Rules

- Before sending a picture to an external image service, name the picture and the purpose and get the user's approval.
- For a new portrait, get the concept picture approved before drawing the pieces.
- Keep the user's originals unchanged and write each version to a new folder.
- Use only artwork the user has the right to use, and do not commit it here. Character files and pages that contain a character are artwork too.

## Changing this repository

- Keep changes small and run the tests, which take a few minutes: `ctest --test-dir build/author --output-on-failure`. For one area, set `MORPH2D_LIBRARY`, `MORPH2D_PLAYER` and `MORPH2D_SCENE` to the built files and run `python3 -m unittest discover -s tests -p "test_authoring_layered.py"`. The browser part of `test_authoring_page.py` is skipped unless `MORPH2D_PAGE_ENGINE` is set ([how](docs/specs/page.md)); run it after changing `web/`.
- The runtime (`include/`, `src/`) stays free of Python and other dependencies. Preview and playback use the same engine code.
- Write code comments and commit messages in English.
- `README.md` contains a copy of `README.ko.md`. After editing either one, change the other to match and run `python3 docs/sync_readme.py --write`. CI compares them.
- The skill documents and `docs/specs/assemble` exist in English and Korean. Change both.
- If you add, rename or remove a tool or a document, update this file.
