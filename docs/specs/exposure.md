# 드러난 그림 검사

[검사 모듈](../../authoring/exposure.py) · [픽셀 계산](../../authoring/exposure.cpp) · [검사의 검사](../../tests/test_authoring_exposure.py) · [시차 초상 변환](parallax.md) · [다중 레이어 리깅](layered.md)

레이어를 겹쳐 만든 그림은 정지 자세에서 멀쩡해도 움직이면 가려져 있던 곳이 드러난다. [자세 검사](playback.md)와 [메시 품질 검사](layered.md)는 메시가 뒤집히거나 늘어나는지를 보므로 이런 결함은 찾지 못한다. `authoring.exposure`는 자세마다 화면의 모든 픽셀을 그 파츠의 정지 위치로 되짚어, 정지 자세에서 아무도 보지 못한 그림이 어디에 얼마나 나타났는지 센다.

외부 RGBA 텍스처를 쓰는 모든 모델에 쓸 수 있다. 레이어 이름은 보지 않는다. Python 제작 도구에만 있고 재생 SDK에는 들어가지 않는다.

## 찾는 것

| 종류 | 뜻 | 흔한 원인 |
| --- | --- | --- |
| `rim` | 정지 때 가려져 있던 레이어의 가장자리(폭 2px)가 배경에서 3px 안에 보인다 | 가려진 쪽을 덜 그리고 잘랐다 |
| `flat` | 정지 때 가려져 있던 결 없는 면이 결 있는 레이어에 드러났다 | 빈 곳을 한 가지 색으로 메웠다 |
| `leftover` | 정지 때 인물이 서 있던 배경에 주변과 밝기가 10 넘게 다른 자국이 보인다 | 배경에서 인물을 덜 지웠다 |
| `gap` | 정지 때 맞닿아 있던 파츠 사이가 벌어져 배경이 보인다 | 두 레이어가 겹치는 폭이 모자란다 |
| `outside` | 파츠가 캔버스 밖으로 나간다 | 인물 둘레의 여백이 모자란다 |

- 가려졌는지는 정지 자세에서 그 위에 다른 파츠의 불투명한 픽셀(알파 128 이상)이 있었는지로 정한다. 자세와 함께 불투명도 축으로 나타나는 파츠와 텍스처를 바꾼 파츠는 가려졌던 것으로 보지 않는다.
- 머리카락 사이처럼 정지 때부터 있던 구멍은 `gap`이 아니다. 구멍을 둘러싼 픽셀의 절반 넘게가 정지 때 배경과 맞닿지 않았던 경우만 센다. 전체 구멍의 수와 넓이는 `holes`와 `enclosed`에 따로 남는다.
- `flat`은 결이 있어야 하는 레이어만 본다. 정지 때 보이는 부분에서 결 없는 면이 15% 미만인 레이어다. 피부처럼 원래 매끈한 레이어는 빠진다. 자동 판정이 맞지 않으면 `grained`에 이름을 준다.
- `leftover`는 무늬가 있는 배경에서는 재지 않는다. 정지 때 보이는 배경의 5% 넘게가 고르지 않으면 무늬로 본다.
- 정지 때 이미 캔버스에서 잘려 있던 쪽은 `outside`로 보지 않는다.
- 배경은 `backdrop`에 준 파츠다. 주지 않으면 가장 아래 파츠가 캔버스의 90% 이상을 채울 때 그 파츠를 쓰고, 아니면 배경이 없는 그림으로 본다.

## 쓰는 법

[빌드](../dev/setup.md)한 제작 라이브러리가 필요하다. 첫 자세가 그림을 확인한 정지 자세다. 자세에서 뺀 축은 기본값을 쓴다. 한 번에 64개까지 잰다.

```python
from pathlib import Path
from authoring import exposure, images
from authoring.model import Runtime

runtime = Runtime(Path("build/author/libmorph2d_authoring.so"))
# model과 textures는 Runtime.preview_layered에 넘기는 것과 같다.
poses = exposure.end_poses(model, "turn", "nod")  # 정지, 축마다 양 끝, 모든 모서리
found = exposure.audit(runtime, model, textures, poses)
for issue in found.issues:
    print(issue["level"], issue["code"], issue["part"], issue["position"], issue["actual"], issue["parameters"])

for index in found.worst():  # 종류마다 가장 심한 자세
    _, pixels = runtime.preview_layered(model.encode(), found.poses[index], textures)
    Path(f"pose{index}.png").write_bytes(images.png(*found.canvas, found.overlay(index, pixels)))
```

`issues`는 [자세 검사](playback.md)와 같은 필드(`code`, `part`, `frame`, `parameters`, `position`, `actual`, `limit`)에 `level`과 파츠별 픽셀 수 `parts`를 더한다. `part`는 그 종류의 픽셀이 가장 많은 파츠, `position`은 64×64 칸 가운데 가장 많은 칸 안에서 표시된 픽셀의 중심이다. `outside`에는 넘은 쪽 `side`가 있다.

`overlay`는 렌더링한 그림 위에 `rim` 빨강, `flat` 노랑, `leftover` 파랑, `gap` 분홍으로 칠한다. 한 곳을 자세히 볼 때는 `box=(x, y, 폭, 높이)`를 준다. 자세마다 그 안에서 맨 위에 보이는 파츠와 픽셀 수, 그중 가려졌던 수(`hidden`), 가장자리 수(`rim`)를 `found.found[i]["box"]`에 넣는다. 고칠 레이어를 고를 때 쓴다.

파츠마다 떨어진 조각의 수(`pieces`, 알파 60 초과·6px 이상)와 가장 큰 조각의 넓이는 `layers`에 있다. 통째로 이어져야 하는 머리 가닥이 끊겼는지 볼 때 쓴다. 결함으로 판정하지는 않는다.

고친 판을 앞 판과 비교할 때는 `report()` 두 개를 `compare(앞, 뒤)`에 넣는다. 같은 자세에서 어떤 종류가 100px 넘게, 그리고 25% 넘게 늘면 알려 준다.

시차 초상은 [명령 한 줄](parallax.md#실행)로 변환과 검사를 함께 한다.

## 기준값

`Limits`는 종류마다 (주의, 결함) 픽셀 수다. 1086×1448 그림의 값이며 다른 크기에서는 `rim`을 넓이의 제곱근에, `flat`·`leftover`·`gap`을 넓이에 비례해 바꾼다. `outside`는 크기와 관계없이 px다.

| | `rim` | `flat` | `leftover` | `gap` | `outside` |
| --- | --- | --- | --- | --- | --- |
| 주의 / 결함 | 150 / 600 | 3000 / 8000 | 200 / 600 | 150 / 800 | 0 / 8 |

초상 네 개를 끝 자세 15개에서 잰 최댓값이다(2026-12-24 KST). 가는 처음부터 조각으로 그려 여백까지 맞춘 그림이고 나머지는 한 장을 오려 낸 그림이다.

| 초상 | `rim` | `flat` | `leftover` | `gap` | `outside` | 결함 / 주의 |
| --- | --- | --- | --- | --- | --- | --- |
| 가 (조각으로 그림) | 565 | 1,245 | 0 | 391 | 0 | 0 / 16 |
| 나 (오려 냄) | 911 | 479 | 0 | 1,937 | 0 | 13 / 12 |
| 다 (오려 냄) | 973 | 2,356 | 0 | 745 | 31 | 11 / 16 |
| 라 (오려 냄) | 391 | 2,768 | 0 | 0 | 29 | 7 / 19 |

나의 `gap` 1,937은 전에 사람이 턱 밑에서 찾은 틈과 같은 자리다. 가의 391은 오른쪽 앞가닥과 뒷머리 사이로 배경이 가늘게 비치는 자리이며 그림으로 보고 그대로 두었다. 다와 라의 `outside`는 앞가닥이 화면을 벗어난 것이다.

이 검사의 앞선 시험판(브라우저 도구)과 나·다의 같은 자세 11개를 비교하면, 가장 심한 칸의 `rim`은 나에서 최대 11px, 다에서 최대 15px 다르고 머리의 `flat` 합계는 나에서 64px, 다에서 305px 안에서 같다.

## 측정한 한계

- 픽셀 수는 확인할 곳을 알려 주는 값이다. 귀나 꽃잎처럼 가장자리까지 잘 그린 레이어가 가려져 있다 드러나도 `rim`에 들어간다. 결함으로 나와도 덧칠한 그림을 보고 판단한다.
- 둘러싸이지 않은 틈은 `gap`에 들어가지 않는다. 화면 바깥과 이어진 틈은 `rim`과 그림으로 확인한다.
- 정지 화면이 원화와 같은지는 보지 않는다. [`verify_rest`](layered.md#다중-레이어-리깅-물리-및-검수)나 [`parallax compare`](parallax.md#실행)를 쓴다.
- 반투명한 레이어(알파 128 미만)는 아래를 가리지 않는 것으로 본다.
- 파츠 33개, 정점 74,439개인 1086×1448 초상에서 자세 하나에 약 0.35초가 걸렸다(Linux ARM64 코어 하나).
