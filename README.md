# Morph2D

[한국어](README.ko.md)

**[▶ Live demo — Talking portraits](https://gawen2k.github.io/Morph2D-Core/)** — four portraits that turn, look around, talk and change expression in your browser (English / 한국어).

- **A** and **D** were made with the [artwork-draw skill](docs/llm-skills/artwork-draw.en.md) from the image generation step on, drawn in separate layers. Only these two used a skill from that step.
- **B** and **C** were made with the [artwork-split skill](docs/llm-skills/artwork-split.en.md) by splitting finished artwork into layers.
- **Voice:** Korean lines are spoken by [PulipTTS](https://github.com/heavyrain39/PulipTTS) and English lines by [mesm-tts](https://huggingface.co/mesmertech/mesm-tts), two open-source text-to-speech models (both Apache-2.0) that run on the visitor's device. The lips, captions and expressions follow the sound lengths they report, and each expression has its own lines and tone of voice. A voice is loaded only when it is turned on: about 10 MB for Korean, about 5 MB for each English speaker.

The page uses its own WebGL2 preview player. The [earlier demo](https://gawen2k.github.io/Morph2D-Core/expressions/) compares expressions of A, called E3 there, with realtime WebAssembly playback. Both speech models are part of the demo page only; Morph2D itself has no speech engine and accepts mouth motion from any voice.

Morph2D is a general-purpose 2D mesh animation engine with Python authoring tools. Describe the motion you want, let an LLM build or revise the rig, and review the rendered result. The standalone C++20 runtime plays the finished model without Python or an LLM.

- **Author** with the Python API and C++ bindings. Assemble parts, adjust rigs, and [revise or restore a model](docs/specs/authoring.md).
- **Review** rendered poses and numerical diagnostics with the [pose inspection, motion, and rigging tools](docs/specs/playback.md).
- **Rig layers** from PSD, OpenRaster or PNG artwork, add hair and cloth physics, and check poses for flips, gaps and jumps with the [layered rigging tools](docs/specs/layered.md) (guide in Korean).
- **Check uncovered artwork.** [`authoring.exposure`](docs/specs/exposure.md) (guide in Korean) finds what the rest pose hides and a movement brings to light: cut layer edges, flat fills, leftovers in the background, gaps between layers and parts that leave the canvas.
- **Play** finished models using the [standalone SDK](docs/dev/playback.md) or try the [optional Godot example](docs/dev/godot.md), which was tested on Linux ARM64.

The [v1 model format](docs/specs/model-v1.md) deforms a textured mesh using one parameter. The [v2 format](docs/specs/model-v2.md) adds multiple axes and hierarchical deformers. The [v3 format](docs/specs/model-v3.md) adds deformers keyed on two axes, opacity keys, up to 256 deformers and 32 MiB files. Try the [flag](examples/flag.m2d) and [hierarchy](examples/hierarchy.m2d) examples to see the first two formats in action.

## Portrait skills

Two skills guide a coding agent from a picture to a movable portrait. Entry files are included for Claude (`.claude/skills`), Codex (`.agents/skills`) and Grok (`.grok/skills`). The procedures and the guide to the [assembler](docs/specs/assemble.en.md) are available in English and [Korean](README.ko.md#초상-스킬); the other specifications they link to are in Korean.

| Skill | Use it when | Result |
| --- | --- | --- |
| [artwork-draw](docs/llm-skills/artwork-draw.en.md) ([prompts](docs/llm-skills/artwork-draw-prompts.en.md)) | You are creating a character, or may redraw one | Back hair, face, crown and front strands generated as complete pieces |
| [artwork-split](docs/llm-skills/artwork-split.en.md) ([prompts](docs/llm-skills/artwork-split-prompts.en.md)) | An existing picture must keep its exact shapes | Layers cut from the artwork, with helper pictures for the hidden parts |

The skills describe the steps, measurements and checks. [`authoring.assemble`](docs/specs/assemble.en.md) turns the pictures of the artwork-draw skill into finished layers: it finds the face, ear, neck, clothing, eyes and mouth in the drawings, removes the green background from the hair, matches the colours and makes the shadows. The few places that have to be found by looking go into a settings file. It needs the authoring bridge from the build below. For the artwork-split skill, `authoring.artwork` cuts a layer along paths you supply; the repository has no tool that finds the parts in a finished picture.

```sh
python3 -m authoring.assemble build/author/libmorph2d_authoring.so pieces build/layers
```

The artwork-draw skill and the assembler have been tested end to end on two portraits in a similar style.

The [parallax converter](docs/specs/parallax.md) turns the finished layers into a v3 model with head turn, nod, tilt and mouth shapes. It does not add hair physics, blinking, gaze or expressions. `fit` shrinks a figure until the head stays inside the canvas at the end of every movement, and `convert --check` looks for uncovered artwork at 15 end poses. The converter can also read a figure from the demo page. This needs the authoring bridge from the build below and libwebp:

```sh
curl -L https://gawen2k.github.io/Morph2D-Core/ -o build/demo.html
python3 -m authoring.parallax_page build/demo.html A build/a
python3 -m authoring.parallax fit build/author/libmorph2d_authoring.so build/a/source.json build/a-fitted --measure
python3 -m authoring.parallax describe build/a/source.json build/a/rig.json
python3 -m authoring.parallax convert build/author/libmorph2d_authoring.so build/a/rig.json build/a-model \
  --pose rest:0,0,0 --pose turn:15,-10,16 --check
```

## Build and test

Install a C++20 compiler, CMake 3.20 or later, and Ninja. The standalone SDK and Python authoring tools have been tested on Linux ARM64. The [build guide](docs/dev/setup.md) and [SDK installation guide](docs/dev/playback.md) cover the Python bindings, standalone C++ example, and browser playback in Korean.

```sh
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build
ctest --test-dir build --output-on-failure
build/morph2d_player examples/flag.m2d bend 0.5 build/flag.rgba
```

The player prints mesh coordinates and draw order as JSON and writes a 96 × 96 raw RGBA frame to `build/flag.rgba`. For private vulnerability reports, see the [security policy](SECURITY.md).

## Python authoring on Linux

With Python 3.12 available, build the optional bridge and generate a flag model.
The authoring tools use the Python standard library.

```sh
cmake -S . -B build/author -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DMORPH2D_AUTHORING=ON -DPython3_EXECUTABLE="$(command -v python3)"
cmake --build build/author
ctest --test-dir build/author --output-on-failure
python3 -m authoring.flag build/author/libmorph2d_authoring.so build/authored-flag.m2d
build/author/morph2d_player build/authored-flag.m2d bend 0.5 build/authored-flag.rgba
```

## License and credits

Morph2D Core is released under the [MIT License](LICENSE). See the [third-party notices](THIRD_PARTY_NOTICES.md) for optional integrations and redistribution details.

Developed by [MOTISOFT](https://motisoft.net) through vibe coding. We use natural language and AI coding agents to iterate on the engine, then review the code and test the rendered results.

Official contact: [motisoft26@gmail.com](mailto:motisoft26@gmail.com).
