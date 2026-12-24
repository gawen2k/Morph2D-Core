# 범용 다중 레이어 분리·리깅·독립 재생 파이프라인

일반 일러스트(전신 캐릭터, 동물, 몬스터, 소품, 의상, 배경, UI 등)를 PSD·OpenRaster·RGBA에서 분리해 [v2 모델](model-v2.md)로 리깅하고, C++20 SDK로 미리보기·검증·독립 재생하는 공통 파이프라인이다.

## C++20 독립 씬 재생

렌더링 함수와 모션 파일(`scene 1`)의 형식은 [외부 텍스처 렌더링](external-textures.md)에 있다. 독립 실행 파일 [`morph2d_scene`](../../examples/scene.cpp)은 Python 없이 씬 폴더(`rig.m2d`, `scene.txt`, `<texture_id>.rgba`)를 읽어 한 시점 또는 전체 프레임을 RGBA8로 출력한다.

```sh
build/morph2d_scene asset_dir frame.rgba 0.5
build/morph2d_scene asset_dir sequence.rgba
```

## Python 원화 입출력과 레이어 분리

인물 초상을 새로 만들 때는 [리깅용 원화 그리기](../llm-skills/artwork-draw.md)로 처음부터 레이어를 그린다. 이미 있는 한 장짜리 초상은 [원화 분리 절차](../llm-skills/artwork-split.md)로 자세를 판정하고 레이어를 준비한다.

외부 패키지나 브라우저 없이 Python 표준 라이브러리만으로 원화를 읽고 분할한다.

- [`authoring.images`](../../authoring/images.py) — 무손실 PNG 인코딩(`png`)과 8비트 PNG 디코딩(`read_png`, RGBA/RGB/Gray/Gray+Alpha/Indexed+tRNS 및 5종 필터), 알파 경계(`bounds`), `source-over` 합성(`compose`), 픽셀 비교(`compare_rgba`), 알파 선곱 리사이즈(`resize`)와 배치(`place`).
- [`authoring.artwork`](../../authoring/artwork.py):
  - `load_psd(path_or_bytes)` — 8비트 RGB·그레이스케일 PSD(무압축·PackBits RLE, 레이어 좌표·불투명도·가시성, UTF-16BE `luni` 레이어 이름, 병합 단일 레이어 폴백)를 아래→위 그리기 순서의 `ArtworkDocument`로 읽는다.
  - `write_ora` / `read_ora` — Krita·GIMP와 호환되는 OpenRaster 0.0.3(`.ora`)을 쓰고 다시 읽어 수작업 수정 후 재유입할 수 있다.
  - `parse_svg_path` / `rasterize_mask` / `split_layer` — SVG 경로(`M/L/H/V/Q/T/C/S/Z`) 또는 다각형으로 단일 레이어를 여러 부위 레이어와 `base`로 분할한다. `underpaint=0`이면 모든 원본 픽셀이 정확히 하나의 레이어에만 속해 정지 상태 재합성 오차가 0이다. `underpaint>0`이면 절단 경계 안쪽의 `base`에 주변 색을 채워 변형 시 틈을 줄인다. `SplitResult.mask_preview`로 분할 영역 확인용 오버레이 이미지를 만든다.

## 다중 레이어 리깅, 물리 및 검수

[`authoring.layered`](../../authoring/layered.py)는 분리된 레이어 묶음을 v2 모델과 모션으로 조립한다.

- **루트·전역 디포머**: `grid_deformer`, `translation_deformer`, `rotation_deformer`, `squash_deformer`를 `RootControl`로 연결한다.
- **방향성 보조 흔들림**: `AnchoredSway(anchor, direction, length, tip, middle=None, width_falloff=None, material="cotton")`는 임의 방향의 땋은 머리·옷자락·망토·소매·꼬리·깃발 등을 선언적으로 정의한다. `middle`을 주면 2축(`_mid`, `_tip`), 생략하면 1축(`tip`) 디포머를 만든다.
- **C++ 물리 베이크**: `LayeredRig.bake_secondary(runtime, ...)`가 루트 곡선의 가속도·바람·충격을 120 Hz로 계산해 C++ `morph2d::Chain`([재질 프리셋](../../authoring/materials.py))으로 보조 움직임을 굽는다. `loop=True`이면 최소 4초를 온전한 주기 단위로 예열하고 연속 두 주기의 같은 위상을 부드럽게 혼합한다. 양 끝 값이 다르면 거부한다. `acceleration_axis`의 1틱(1/120초) 2차 차분에 `acceleration_scale`을 곱한 값이 루트의 가속도이고 ±96으로 제한한다. 레이어는 이 가속도에 뒤처진다. 배율이 양수일 때 `tip`이 축이 움직이는 쪽을 향하면 출발할 때 뒤로 처지고 멈춘 뒤 앞으로 더 나간다. `tip`이 반대쪽을 향하면 음수를 준다. `impulse`는 이 가속도에 더하는 값이라 양수면 `tip` 반대쪽으로 밀고, `wind`는 양수면 `tip` 쪽으로 민다. 단발·반복 모두 최대 120초이며 예열과 끝 표본을 포함해 최대 28,801틱이다.
- **정지 정합성과 품질 검사**: `LayeredRig.verify_rest`가 C++ `render_layered` 출력과 원화를 픽셀 단위로 비교한다. `LayeredRig.bind`가 반환하는 `LayeredRenderer`는 [`authoring.inspect_pose.inspect`](../../authoring/inspect_pose.py)와 [`authoring.quality.audit`](../../authoring/quality.py)·`polish`에 그대로 연결된다.
- **내보내기와 뷰어**: `LayeredRig.export_scene`은 기존 폴더 덮어쓰기를 거부하며 `rig.m2d`, `scene.txt`, `<layer_id>.rgba`를 원자적으로 기록한다. `LayeredRig.export_ora`로 편집용 `.ora`를 저장하고, [`authoring.viewer.write_layered_viewer`](../../authoring/viewer.py)로 오프라인 원화 비교·동작 재생·레이어 분리 확인용 단일 HTML을 생성한다.

```python
from pathlib import Path
from authoring import artwork, layered, viewer
from authoring.model import Runtime
from authoring.inspect_pose import View
from authoring.quality import audit

rt = Runtime(Path("build/author/libmorph2d_authoring.so"))
doc = artwork.load_psd("character.psd")
src = doc.composite(target_size=(512, 640), scale=0.5)
split = artwork.split_layer(512, 640, src, [
    artwork.SplitRegion("braid", "M 10 40 L 140 40 L 140 120 L 10 120 Z", "땋은 머리"),
])
assert split.rest_diff["max_delta"] == 0

rig = layered.LayeredRig(
    (512, 640),
    (
        layered.LayerSpec("base", split.layers["base"], "몸체"),
        layered.LayerSpec(
            "braid", split.layers["braid"], "땋은 머리",
            sway=layered.AnchoredSway((140, 80), (-1, 0), 130, (8, 28), material="braid"),
        ),
    ),
    roots=(layered.RootControl("drop", layered.translation_deformer("drop", "drop", None, (512, 640), (0, 48))),),
)
model = rig.model()
frames = rig.bake_secondary(rt, 2.0, hz=30, root_curves={"drop": lambda t: -1.0 + layered.smoothstep(t / 0.6)},
                            acceleration_axis="drop", acceleration_scale=40000)
print(max(abs(f["braid"]) for f in frames))  # 0에 가까우면 움직임이 보이지 않고 1이면 한계에 닿는다
renderer = rig.bind(rt, model)
report = audit(renderer, model, [View(frames[i], i / 30) for i in (0, 15, 30, 60)])
rig.export_scene(rt, Path("build/out_scene"), model, frames, 30)
```

`audit`은 메시의 변형을 본다. 움직일 때 가려져 있던 잘린 가장자리, 단색으로 메운 면, 파츠 사이의 틈이 드러나는지는 [드러난 그림 검사](exposure.md)로 확인한다. `exposure.audit(runtime, model, renderer.textures, poses)`로 부른다.

머리카락과 옷감의 물리 계산은 [`<morph2d/dynamics.hpp>`](../../include/morph2d/dynamics.hpp)의 `Chain` 하나로 C++ 앱에서도 쓸 수 있다. 재질의 일곱 값은 `authoring.materials.Material`과 같다.

[C++ 씬 테스트](../../tests/scene.cpp) · [Python 파이프라인 및 독립 재생 비교](../../tests/test_authoring_layered.py)

## 원화와 재생 결과를 맞추는 방법

- PSD의 기본 픽셀 마스크는 원본 레이어 좌표에서 알파에 반영한다. 일반·곱하기·스크린 혼합과 클리핑은 문서의 `composite()`에서 계산한다. 레이어 단독 추출에는 다른 레이어와의 합성이 들어가지 않는다. 마스크의 추가 매개변수와 지원하지 않는 혼합 모드는 오류로 보고한다. 클리핑을 포함한 문서는 해당 그룹을 합친 뒤 ORA로 내보낸다.
- `split_layer(..., patches={"braid": donor}, underpaint=3)`은 캔버스 크기에 맞춰 위치를 정한 RGBA 복원본을 해당 부위의 완전 불투명 픽셀 뒤에만 붙인다. 나머지 경계에는 최대 3픽셀까지 주변 색을 채운다. 반투명 가장자리는 원화를 유지한다.
- `LayerSpec(..., contour=True)`는 알파 윤곽과 최소 1픽셀의 표본 여백에 닿는 격자 셀만 남기고 정점 번호를 다시 매긴다. 윤곽 해상도는 `cell_size`로 조절한다. 기본값은 사각 격자다.
- `RootControl(mode="wrap")`은 v2의 추가 축에 배치한다. 모든 축이 주기 축이면 기본 clamp 축을 하나 추가한다. 최대 키를 포함할 경우 최소 키와 같은 자세여야 한다. 중복된 끝 키는 컴파일할 때 제거한다. 두 축 디포머는 둘째 축 키마다 따로 확인하고 제거한다.
- `verify_rest`의 기본 비교 원화와 ORA는 레이어 순서와 불투명도를 반영한다. 씬의 축 값은 왕복 가능한 실수 정밀도로 저장한다.

[경계 조건과 파일 호환성 검사](../../tests/test_authoring_hardening.py)
