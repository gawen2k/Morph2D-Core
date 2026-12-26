# 인물 파일과 한 번에 만드는 명령

[제작 모듈](../../authoring/character.py) · [검사](../../tests/test_authoring_character.py) · [조각 원화 조립](assemble.md) · [시차 초상 변환](parallax.md) · [동작 파일과 연기 재생기](performer.md) · [재생 화면](page.md) · [리깅용 원화 그리기](../llm-skills/artwork-draw.md)

조각으로 그린 그림 폴더에서 말하고 움직이는 인물 파일까지 명령 하나로 만든다. 그림을 그린 뒤로는 LLM이 필요 없다. 끝나면 사람이 `sheet.png`를 보고, [재생 화면](page.md)에서 움직여 보며 확인한다.

```sh
LIB=build/author/libmorph2d_authoring.so
python3 -m authoring.character build "$LIB" work/pieces work/out --name 이름
```

## 입력

폴더에 [조립기가 받는 조각](assemble.md#입력)을 넣는다. 이미 조립한 인물이면 `source.json`과 레이어를 넣는다. 함께 두면 자동으로 쓰는 것이 둘 있다.

| 이름 | 내용 |
| --- | --- |
| `hand.json` | 조립할 때 [눈으로 찾아 적은 것](assemble.md#눈으로-찾아-적는-것) |
| `motions/*.motion` | 이 인물만의 [동작 파일](performer.md#동작-파일). 표준 동작과 이름이 같으면 이 파일을 쓴다 |

`--hand`로 다른 설정 파일을, `--motions 폴더`로 동작 폴더를 더 줄 수 있다. `--margin`과 `--limits`는 [변환기](parallax.md#실행)와 같다. 출력 폴더는 새 폴더나 빈 폴더만 받는다.

## 하는 일

| 단계 | 내용 |
| --- | --- |
| `assemble` 또는 `read` | 조각을 레이어로 자르거나 이미 자른 레이어를 읽는다 |
| `fit` | 고개를 끝까지 움직여도 화면을 벗어나지 않게 줄이고 옮긴다. 그림이 마주 보는 두 변에서 잘려 줄일 수 없으면 그대로 두고 `notes`에 적는다 |
| `convert` | 리그를 만들고 엔진 모델로 바꾼다 |
| `check` | 끝 자세 15개에서 [드러난 그림](exposure.md)을 찾는다 |
| `perform` | 모든 동작 파일을 읽고, 표정·입 모양·끝 자세를 그려 모아 본다. 기준 식과의 거리도 잰다(정점 일곱 개마다 하나) |
| `expressions` | [표정이 충분히 달라지는지](#표정-검사) 잰다 |
| `pack` | 인물 파일로 묶는다 |

1086×1448 초상에서 조각부터 완성까지 58초, 조립된 레이어부터 59초가 걸렸다(Linux ARM64, 두 개를 동시에 실행, 2026-12-25 KST). 표정 검사는 여기에 2초쯤 더한다.

## 출력

| 파일 | 내용 |
| --- | --- |
| `이름.m2c` | 인물 파일 |
| `sheet.png` | 한 줄에 여덟 개씩 표정, 입 모양, 끝 자세. 차례는 `report.json`의 `sheet` |
| `report.json` | 단계별 시간, 모델 크기, 찾은 문제, 표정 검사 `expressions`, 이 모델에 없는 축과 그 축을 쓰는 동작, 확인할 것(`notes`) |
| `exposure_*.png` | 문제를 덧칠한 그림. 문제가 있을 때만 |
| `work/` | 레이어, `source.json`, `rig.json`. 손으로 고쳐 단계별 명령으로 다시 만들 때 쓴다 |

결함이 있으면 파일을 모두 쓴 뒤 종료 코드 1로 끝난다. 결함이 0건이어도 그림이 자연스러운지는 판정하지 않으므로 `sheet.png`를 본다.

## 표정 검사

원화가 웃고 있으면 화난 얼굴이 평온해 보인다. 고개를 세운 채 표정마다 얼굴을 그려 `calm`과 비교하고, 부족하면 `notes`에 `expression 이름 is weak`과 이유를 적는다. 종료 코드는 바꾸지 않는다.

| 항목 | 뜻 | 약하다고 보는 때 |
| --- | --- | --- |
| `rest_corners` | 쉬는 얼굴에서 입꼬리가 입 가운데보다 올라간 정도(입 너비의 %) | |
| `faces.<이름>.change` | `calm`과 달라진 얼굴의 비율(%) | 2.5 미만 |
| `faces.<이름>.corners` | 표정이 끝났을 때 입꼬리의 위치(%) | `smile`·`joy`가 3 미만, `sad`·`worry`·`angry`가 −3 초과 |

다른 표정과의 차이가 2% 미만이어도 약하다고 적는다. 웃는 원화로 만든 셋째 인물에서는 `sad` −1.9, `worry` +0.6, `angry` +1.6이 나왔고 다른 세 인물은 모두 통과했다. 약하면 원화의 입을 [중립 표정](../llm-skills/artwork-draw.md#중립-표정)으로 고치거나 이 인물의 표정 파일에서 `smile`을 더 내린다. 기준은 네 명에서 정한 시작값이다.

## 동작 더하기

완성한 인물 파일에 동작을 더할 때는 다시 만들지 않는다. 이름이 같은 동작은 바뀐다.

```sh
python3 -m authoring.character add "$LIB" work/out/이름.m2c work/new.m2c authoring/motions/extra/*.motion
```

## 인물 파일

`.m2c`는 zip 파일이다. 재생하는 쪽은 `character.json`부터 읽는다.

| 이름 | 내용 |
| --- | --- |
| `character.json` | `format` morph2d.character, `version` 1, `name`, `canvas`, `model`·`setup`·`motions`의 파일 이름, `textures`(모델의 텍스처 순서대로 `slot`·`size`·`file`), `face`(두 눈의 가운데 `eyes`, 머리 상자 `head`) |
| `rig.m2d` | [v3 모델](model-v3.md) |
| `performer.txt` | [재생기 설정](performer.md#재생기-설정) |
| `textures/*.png` | 8비트 RGBA. `_cut`으로 끝나는 것은 자르는 데만 쓰므로 알파만 있다 |
| `motions/*.motion` | 표준 동작과 더한 동작 |

그림이 들어 있으므로 인물 파일은 저장소에 커밋하지 않는다. Python에서는 `character.read(runtime, 파일)`이 내용을 돌려준다.

## 한계

- 한쪽 귀가 보이는 반측면 초상만 만든다. 안경과 머리 장식은 따로 움직이지 않는다.
- 처음부터 끝까지 확인한 인물은 여섯 명이다. 그림체가 크게 다르면 조립 단계에서 `hand.json`이 더 필요할 수 있다.
- 없는 선택 조각은 다른 그림으로 대신한다. 입 그림이 `alt` 하나뿐이어도 말은 하지만 입 모양이 비슷해진다.
