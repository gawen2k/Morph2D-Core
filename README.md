# Morph2D

[한국어](README.ko.md)

Morph2D is a general-purpose 2D mesh animation engine with Python authoring tools. Describe the motion you want, let an LLM build or revise the rig, and review the rendered result. The standalone C++20 runtime plays the finished model without Python or an LLM.

- **Author** with the Python API and C++ bindings. Assemble parts, adjust rigs, and [revise or restore a model](docs/specs/authoring.md).
- **Review** rendered poses and numerical diagnostics with the [pose inspection, motion, and rigging tools](docs/specs/playback.md).
- **Play** finished models using the [standalone SDK](docs/dev/playback.md) or try the [optional Godot example](docs/dev/godot.md), which was tested on Linux ARM64.

The [v1 model format](docs/specs/model-v1.md) deforms a textured mesh using one parameter. The [v2 format](docs/specs/model-v2.md) adds multiple axes and hierarchical deformers. Try the [flag](examples/flag.m2d) and [hierarchy](examples/hierarchy.m2d) examples to see both formats in action.

## Build and test

Install a C++20 compiler, CMake 3.20 or later, and Ninja. See the [build guide](docs/dev/setup.md) for the player command and [SDK installation guide](docs/dev/playback.md) for the Python bindings, standalone C++ example, and browser playback instructions. These detailed guides are in Korean.

```sh
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build
ctest --test-dir build --output-on-failure
```

## License and credits

Morph2D Core is released under the [Apache License 2.0](LICENSE). See the [third-party notices](THIRD_PARTY_NOTICES.md) for optional integrations and redistribution details.

Developed by [MOTISOFT](https://motisoft.net).
