# 모델 v3 · 두 축 키, 축으로 바꾸는 불투명도, 넓힌 한도

[계산 검증](../../tests/hierarchy.cpp) · [크기·버전 검증](../../tests/runtime.cpp) · [제작 검사](../../tests/test_authoring_v3.py) · [쓰는 곳: 시차 초상 변환](parallax.md)

## 파일 구조

[모델 v2](model-v2.md)의 버전 토큰을 3으로 바꾸고 디포머와 바인딩 줄에 토큰을 더한다. v1·v2 파일은 그대로 읽고 결과도 같다. 대괄호는 조건부 필드이고 별표는 앞에서 정한 횟수만큼 반복한다.

```text
deformers N
  deformer id parent axis second columns rows [left top width height] sample_count [second_count]
    sample value [second_value] degrees pivot_x pivot_y [dx dy]*
bindings N
  bind part deformer mask opacity order axis switch_count fade_axis fade_count
    switch value texture order
    fade value opacity
```

- `second`와 `fade_axis`는 축 ID이거나 없음을 뜻하는 점 하나다. 두 토큰은 v3에서 항상 쓴다.
- `second`가 점이면 `second_count`와 `second_value`를 쓰지 않고 디포머는 v2와 같다.
- `fade_axis`가 점이면 `fade_count`는 0이어야 한다. 축을 쓰면 1~256이다. `fade` 줄은 `switch` 줄 뒤에 온다.

| 한도 | v1·v2 | v3 |
| --- | --- | --- |
| 디포머 | 64 | 256 |
| 모델 파일 | 8 MiB | 32 MiB |
| 디포머 하나의 샘플 | 256 | 첫 축 키 수 × 둘째 축 키 수 ≤ 256 |
| 자세 하나의 정점 계산량 | 닿지 않음 | 64 Mi |

크기 한도는 파일이 `morph2d 3`으로 시작할 때만 32 MiB다. 그 밖의 파일은 8 MiB를 넘으면 버전을 읽기 전에 too_large로 거부한다. 텍스처·파츠·축·정점·격자·캔버스 한도와 프레임당 64 Mi 표본 제한은 v2와 같다. 모션 클립, 물리, 표정 같은 보조 파일은 8 MiB 그대로다.

정점 계산량은 파츠마다 정점 수에 그 파츠가 거치는 디포머 수(부모 포함)를 곱해 더한 값이다. 자세를 바꿀 때마다 드는 비용이므로 67,108,864를 넘으면 로드에서 거부한다. 버전에 관계없이 검사하지만 8 MiB 파일은 정점이 최대 1 Mi개, 디포머가 64단이라 v1·v2 모델은 이 값을 넘을 수 없다. 한도를 꽉 채운 모델(65,536정점 파츠 4개, 2×2 격자 256단)은 `morph2d_player`로 읽고 한 자세를 그리는 데 3.8초가 걸렸다(ARM64, 코어 2개, nice 19). 이 검사를 넣기 전에 재 본 가장 무거운 모델은 73초였다.

| 입력 | code | path | expected |
| --- | --- | --- | --- |
| `second`가 `axis`와 같은 축 | invalid_axis | second | another axis |
| 줄마다 첫 축 키가 다르다 | invalid_key | keys[j].value | the first-axis keys of the first row |
| 한 줄 안에서 둘째 축 키가 다르다 | invalid_key | second_keys[i].value | one second-axis key per row |
| 둘째 축 키나 불투명도 키가 오름차순이 아니거나 축 구간 밖 | invalid_key | second_keys[i].value, fades[j].value | v2의 키 규칙 |
| 키 수의 곱이 256 초과, `fade_axis` 없이 `fade_count` > 0 | invalid_count | second_samples, fades | 허용 범위 |
| 불투명도 키가 [0,1] 밖 | invalid_opacity | fades[j].opacity | [0,1] |
| 두 축 키의 한 칸에서 최단 회전 방향이 어긋난다([두 축 키](#두-축-키)) | invalid_angle | keys[j].degrees | 칸을 한 바퀴 돌았을 때 회전 합 0 |
| 정점 계산량이 67,108,864 초과 | evaluation_limit | deformers | 허용 범위 |
| `morph2d 4` | unsupported_version | version | 1, 2 or 3 |

## 두 축 키

디포머가 둘째 축을 쓰면 샘플은 둘째 축 키마다 한 줄씩이고, 줄마다 첫 축 키를 전부 같은 순서로 적는다. 줄은 둘째 축 키의 오름차순이다. 첫 축 키 5개와 둘째 축 키 3개면 샘플은 15개다.

1. 두 축에서 각각 v2 규칙으로 이웃한 두 키와 비율을 구한다. clamp 축은 끝 키를 유지하고 wrap 축은 마지막과 첫 키를 이웃으로 본다.
2. 둘째 축의 두 줄 각각에서 첫 축 방향으로 피벗·격자 변위·각도를 섞는다.
3. 두 결과를 둘째 축 비율로 섞는다. 이웃한 키끼리의 각도 차만 360도에 대한 std::remainder로 줄이고, 둘째 줄의 각도는 첫 모서리에서 변을 따라 이어 간 값을 쓴다.

네 키의 값은 그 자리에서 정확히 나오고 사이는 이중 선형이다. 디포머 하나가 두 축의 조합을 직접 가지므로 v2처럼 두 디포머의 결과를 계층 순서로 합성할 때 생기는 어긋남이 없다. 격자를 읽는 위치와 부모로 넘기는 순서는 v2와 같다.

이웃한 키 사이는 늘 짧은 쪽으로 돈다. 그래서 네 키로 된 칸의 변을 따라 한 바퀴 돌았을 때 짧은 쪽 회전의 합이 0이 아니면 칸 안에서 도는 방향이 갑자기 바뀌고 자세가 튄다. 예를 들어 네 각도가 차례로 0, 100, 200, 300도면 합이 360도다. 섞는 순서를 바꿔도 없앨 수 없으므로 로드에서 `invalid_angle`로 거부한다. wrap 축은 마지막과 첫 키 사이의 칸도 검사한다. 크게 도는 동작은 키를 더 촘촘히 두거나 디포머를 나눈다. 두 키의 차가 +180도면 +로, −180도면 −로 돈다(0→180은 +, 180→0은 −). 540도처럼 한 바퀴를 더한 차는 std::remainder의 방향을 따른다(0→540은 −). 반 바퀴에서 10⁻⁹도 안으로 벗어난 차는 소수 표기의 반올림 오차로 보고 정확한 반 바퀴로 계산한다. 축이 하나인 디포머는 검사하지 않고 v2와 같은 식으로 계산한다.

## 축으로 바꾸는 불투명도

바인딩의 `fade_axis`는 전환 축과 따로 정한다. 그릴 때의 불투명도는 바인딩의 상수 불투명도에 키 사이를 선형 보간한 값을 곱한 것이다. 키가 하나면 상수다. clamp 축은 끝 키를 유지하고 wrap 축은 마지막과 첫 키 사이를 잇는다. 텍스처·순서 전환과 함께 쓸 수 있다.

불투명도가 0인 파츠는 `draw_order`에 남지만 래스터하지 않는다. 그 파츠의 마스크도 그리지 않으므로 프레임당 표본 제한을 쓰지 않는다. 마스크 파츠가 0이면 그 마스크를 쓰는 파츠는 보이지 않는다. 두 그림을 교차 페이드하려면 두 파츠에 서로 다른 축을 주고 호스트가 두 값을 함께 움직인다.

## 호출과 확인 범위

- C++: `Deformer::second`(없으면 −1)와 `second_keys`, `Part::fade_axis`와 `fades`, `Draw::opacity`가 추가됐다. `Instance::draw_order()`가 현재 불투명도를 돌려준다. `Model::max_bytes`는 32 MiB, `legacy_max_bytes`는 8 MiB다.
- Python: `Sample(…, second=키)`, `Deformer(…, second="축")`, `Binding(…, fade_axis="축", fades=[(값, 불투명도), …])`. `Model.encode()`는 모델을 담을 수 있는 가장 낮은 버전으로 쓴다. 둘째 축, 불투명도 키, 디포머 65개 이상, 8 MiB 초과 가운데 하나라도 있으면 v3이고 그렇지 않으면 이전과 같은 바이트다.
- 프로젝트 편집의 `SetGrid`는 `second`로 둘째 축 키를 고른다. 생략하면 한 축 샘플을 가리킨다. 자세 검사의 격자 수정 후보도 같은 키를 넣는다.
- 자세 검사(`inspect`)와 품질 검사(`audit`)는 불투명도가 0인 파츠의 뒤집힘·축소·이동·접합·접촉·고정점·늘어남을 결함으로 세지 않는다. v3 프레임의 `opacity`(상수 × 축 값)로 판단하므로 v2 모델의 검사 결과는 전과 같다. 필수 표시 파츠가 0이면 전과 같이 occluded로 보고한다.
- v3 프레임 JSON의 parts에는 `opacity`가 더 들어간다. v2 프레임은 바뀌지 않는다.
- GDExtension은 그리기 목록의 `opacity`에 현재 값을 넣고 32 MiB까지 파일을 읽어 SDK에 넘긴다. Linux ARM64, Godot 4.7.2, godot-cpp 4.5로 빌드해 헤드리스 검사와 v1 다섯 자세·v2 아홉 자세의 화면 픽셀 검사를 통과했다. v2 계층 예제를 v3 형식으로 바꾼 파일도 아홉 자세의 좌표가 같고, 불투명도 키 0·0.5·1이 `parts`의 `opacity`에 그대로 나온다(2026-12-24 KST). 두 축 디포머 21개를 쓴 초상 모델도 Godot 화면에서 열 자세를 그려 SDK와 비교했다. 정점은 완전히 같고, 마스크가 있으면 SDK가 합성한 화면을 그대로 붙이므로 화면도 같다. 마스크 없이 Godot이 직접 그리면 텍스처 필터에 따라 달라진다. 기본값 linear는 SDK의 nearest와 평균 3.3 다르고, 투명한 픽셀의 색이 검정이면 가장자리가 어두워진다. [재현 방법과 수치](../dev/godot.md)
