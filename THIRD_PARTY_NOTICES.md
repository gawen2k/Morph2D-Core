# Third-party components

The base SDK builds against the C++ standard library. The Python authoring
tools use the Python standard library, including ctypes. This repository
contains source and example data. It does not bundle either runtime.

- The optional Godot example uses a separately installed
  [Godot engine](https://godotengine.org/license/) and a separate checkout
  of [godot-cpp](https://github.com/godotengine/godot-cpp/blob/e83fd0904c13356ed1d4c3d09f8bb9132bdc6b77/LICENSE.md).
  Both use the MIT license. When built with the Godot extension, the SDK
  installs the godot-cpp license as `LICENSE.godot-cpp.md`. Include the relevant copyright and license
  notices when redistributing either component and consult the
  [Godot attribution guide](https://docs.godotengine.org/en/stable/about/complying_with_licenses.html)
  for notices covering dependencies in the Godot export.
- The optional browser example and the character page (`authoring.page`) use a separately installed
  [Emscripten toolchain](https://emscripten.org/docs/introducing_emscripten/emscripten_license.html).
  For a compiled viewer, review the notices for the runtime and libraries
  included by the toolchain version and build settings you use.
- `authoring/parallax_page.py` can decode WebP layers with a separately installed
  [libwebp](https://chromium.googlesource.com/webm/libwebp/+/refs/heads/main/COPYING)
  (BSD 3-Clause). It is loaded at run time and is not bundled.
