# 외부 텍스처 렌더링

[`<morph2d/scene.hpp>`](../../include/morph2d/scene.hpp) · [구현](../../src/scene.cpp) · [검사](../../tests/scene.cpp) · 쓰는 곳: [시차 초상 변환](parallax.md), [레이어 리깅과 재생](layered.md)

모델 파일에 넣기 큰 그림을 RGBA8 버퍼로 넘겨 그린다. 모델 버전에 관계없이 쓸 수 있다. 모델에는 텍스처 자리마다 작은 그림을 두고, 그릴 때 같은 순서로 실제 버퍼를 준다.

- `ExternalTexture{width, height, rgba}` — 행 우선이고 알파를 곱하지 않은 RGBA8 버퍼다. 레이어마다 크기가 달라도 되며 한 변은 1~8192다. 렌더링 호출 동안에만 빌린다.
- `render_layered(pose, textures, options)` — `model.textures` 선언 순서대로 버퍼를 연결해 그린다. 기본은 알파를 곱한 공간의 이중 선형 보간이고 `pixel_art=true`이면 가장 가까운 픽셀을 읽는다. 선택 항목 `shadows`로 텍스처마다 그림자를 준다. 개수, 크기, 바이트 길이가 맞지 않으면 `invalid_scene` 진단을 던진다.
- `SceneClip::load(model, data)` — 일정한 간격으로 적은 모션 파일(`scene 1`)을 읽는다. 이 파일은 [`LayeredRig.export_scene`](layered.md#다중-레이어-리깅-물리-및-검수)이 만든다.

```text
scene 1 width height hz frames pixel loop
axis_0 v0 v1 ... vN-1
axis_1 v0 v1 ... vN-1
```

- `hz`는 1~120, `frames`는 2~120×hz+1, `pixel`과 `loop`는 0 또는 1이다.
- 축 행은 `model.axes` 선언 순서와 같아야 하고 값은 축의 범위 안에 있는 유한한 수다. `loop`가 1이면 축마다 첫 값과 마지막 값이 같아야 한다.

Python에서는 [`Runtime.preview_layered`](../../authoring/model.py)가 같은 렌더러를 부른다. 텍스처는 `(너비, 높이, RGBA8 바이트)` 목록이다.

```python
from pathlib import Path
from authoring import images
from authoring.model import Runtime

runtime = Runtime(Path("build/author/libmorph2d_authoring.so"))
textures = [images.read_png(Path(name).read_bytes()) for name in ("back.png", "face.png")]
info, rgba = runtime.preview_layered(model.encode(), {"yaw": 10}, textures)
```
