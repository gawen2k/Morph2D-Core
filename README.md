# Morph2D

[한국어](README.ko.md)

**[▶ Live Interactive Demo — E3 Expressions](https://gawen2k.github.io/Morph2D-Core/)** — Realtime WebAssembly playback in your browser (English / 한국어).

Morph2D is a general-purpose 2D mesh animation engine with Python authoring tools. Describe the motion you want, let an LLM build or revise the rig, and review the rendered result. The standalone C++20 runtime plays the finished model without Python or an LLM.

- **Author** with the Python API and C++ bindings. Assemble parts, adjust rigs, and [revise or restore a model](docs/specs/authoring.md).
- **Review** rendered poses and numerical diagnostics with the [pose inspection, motion, and rigging tools](docs/specs/playback.md).
- **Play** finished models using the [standalone SDK](docs/dev/playback.md) or try the [optional Godot example](docs/dev/godot.md), which was tested on Linux ARM64.

The [v1 model format](docs/specs/model-v1.md) deforms a textured mesh using one parameter. The [v2 format](docs/specs/model-v2.md) adds multiple axes and hierarchical deformers. Try the [flag](examples/flag.m2d) and [hierarchy](examples/hierarchy.m2d) examples to see both formats in action.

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
