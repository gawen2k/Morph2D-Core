# 동작 파일과 연기 재생기

[재생기 SDK](../../include/morph2d/performer.hpp) · [말하기 SDK](../../include/morph2d/speech.hpp) · [재생 구현](../../src/performer.cpp) · [글자를 입 모양으로](../../src/speech.cpp) · [표준 동작](../../authoring/motions) · [제작 도구](../../authoring/performer.py) · [SDK 검사](../../tests/performer.cpp) · [제작 검사](../../tests/test_authoring_performer.py) · [모델 v3](model-v3.md) · [시차 초상 변환](parallax.md) · [재생 화면](page.md)

모델은 축 값에 따른 자세만 담는다. 재생기 `Performer`는 표정·몸짓·대기 동작을 담은 동작 파일과 말하기, 호스트가 넣는 값을 합쳐 축 값을 만든다. C++ SDK에 있어 Python과 LLM 없이 동작한다. 정해진 시간표를 그대로 재생하는 `Motion`(motion.hpp)과 달리 언제든 동작을 겹치고 바꿀 수 있다.

동작을 늘리는 방법은 파일 하나를 폴더에 넣는 것이다. 코드는 고치지 않는다.

## 동작 파일

확장자는 `.motion`이고 한 파일이 동작 하나다. 한 줄에 한 가지를 적고 `#` 뒤는 주석이다. 첫 줄은 `morph2d_motion 1`이다.

```
morph2d_motion 1
id nod
title ko 끄덕임
title en Nod
group gesture
play once
length 1.15
fade 0.05 0.2
track pitch
key 0 0
key 0.32 -7
key 0.8 -3.6
key 1.15 0
```

| 줄 | 뜻 |
| --- | --- |
| `id 이름` | 필수. 부르는 이름. 영문자·숫자·`_`·`-` |
| `title 언어 글자` | 화면에 보일 이름. 언어마다 하나 |
| `group 이름` | 같은 묶음의 동작은 서로 교체되고 다른 묶음끼리는 더해진다. 생략하면 `id` |
| `play once｜loop｜hold` | 한 번, 되풀이, 멈출 때까지 유지. 기본 `once` |
| `start manual｜always｜speech｜question` | 부를 때만, 항상, 말하는 동안, 묻는 문장이 끝나기 1.1초 전. 기본 `manual` |
| `length 초` | 생략하면 마지막 키의 시각 |
| `fade 들어오기 나가기` | 초. `once`는 두 값의 합이 길이 이하여야 한다 |
| `pause 최소 최대` | `loop`에서 다음 번까지 쉬는 시간을 이 사이에서 무작위로 고른다. 첫 번도 쉬고 시작한다 |
| `speaking 비율` | 말하는 동안 이 동작의 크기를 줄인다. 0~1 |
| `track 축 [smooth｜spline｜linear｜step] [fixed]` | 움직일 축. 뒤에 `key 초 값`을 시간 순서로 적고 첫 키는 0초다 |
| `mouth` | 뒤에 `cue 초 입모양 [벌림 0~1]`을 적는다. 다음 cue까지 유지한다 |

- 값은 축의 기본값에 더하는 양이다. `lid`의 기본값이 1이면 `key 0 -0.12`는 0.88이 된다. 합이 축 범위를 넘으면 범위에서 멈춘다.
- `smooth`는 키마다 부드럽게 멈추고, `spline`은 멈추지 않고 지나간다. 물결처럼 이어지는 되풀이 동작에는 `spline`을 쓴다. `loop`는 처음과 마지막 값이 같아야 한다.
- `step`은 사이를 잇지 않고 페이드와 세기도 받지 않는다. 그림을 바꾸는 축(`joy`)에 쓴다. `fixed`는 페이드만 받고 세기는 받지 않는다. 약하게 웃을 때도 눈은 완전히 감아야 하므로 `blink_*`에 쓴다.
- 모델에 없는 축은 건너뛰고 `add`가 그 이름을 돌려준다. 눈썹이 따로 없는 인물도 나머지 동작은 한다.
- 파일은 1 MiB, 트랙 64개, 트랙마다 키 4,096개까지다. 잘못된 파일은 줄 번호와 함께 `Diagnostic`으로 거절한다.

## 표준 동작

`authoring/motions`에 있고 모든 초상에 같은 파일을 쓴다. 눈썹·입꼬리·시선의 폭은 모델이 얼굴 크기에 맞춰 두었으므로 인물마다 고치지 않는다.

| 묶음 | 동작 | 시작 |
| --- | --- | --- |
| 대기 | `breathe` 숨쉬기, `blink` 깜박임, `breeze` 산들바람, `look_around` 둘러보기 | 항상 |
| `expression` | `calm` 평온, `smile` 미소, `joy` 기쁨, `sad` 슬픔, `worry` 걱정, `angry` 화남, `surprise` 놀람, `shy` 수줍음 | 부를 때 |
| `gesture` | `nod` 끄덕임, `shake` 고개 젓기, `head_tilt` 갸웃 | 부를 때 |
| 말하기 | `talk` 말하는 몸짓, `ask` 물어보기 | 말할 때 |

`authoring/motions/extra`에는 파일만 넣어 늘리는 예로 `wink` 윙크, `sigh` 한숨, `doze` 졸기, `glance` 두리번거리기, `fake_smile` 가식 웃음이 있다. 모두 새 그림 없이 축만 쓴다. `fake_smile`은 눈을 그대로 두고 눈썹과 입만 웃는다. 눈까지 웃는 `joy`와 대비된다.

## 말하기

`speak(글)`은 UTF-8 글을 시간표가 있는 입 모양으로 바꾼다. 입 모양은 `M`(다묾), `A`, `EO`(ㅓ), `E`, `I`, `EU`(ㅡ), `S`, `O`, `U`다.

- 한글은 음절마다 모음으로 입 모양을 정한다. ㅁ·ㅂ·ㅃ·ㅍ은 입술을 다물고, ㅅ·ㅆ·ㅈ·ㅉ·ㅊ은 이를 맞춘다. ㅘ·ㅢ 같은 겹모음은 두 모양을 잇는다. 받침 ㅁ·ㅂ·ㅄ·ㅍ은 끝에서 다문다. 음절 하나는 0.165초이고 쉼표와 문장 끝에서 쉰다.
- 영어는 철자 묶음을 읽는 규칙과 자주 쓰는 불규칙 단어 표로 어림한다. 발음 사전이 아니므로 단어에 따라 어긋난다.
- 글 안의 `{이름}`은 다음 글자부터 그 동작을 하라는 표시이고 글에서는 빠진다. 표정은 말보다 0.18초 먼저 바뀐다. 말이 끝나고 1.6초 뒤에 말하기 전의 표정으로 돌아간다. 없는 이름은 건너뛴다.
- 녹음에 맞출 때는 `Speech::stretch(녹음 길이)`로 시간표를 늘이거나 줄이고, 재생 중에 `speech_time(녹음 위치)`로 맞춘다. 정확한 시간표가 있으면 `cues`를 직접 채운다. 음성 합성은 포함하지 않는다.

## 재생기 설정

모델이 스스로 알 수 없는 것을 짧은 글로 넘긴다. 첫 줄은 `morph2d_performer 1`이다. 시차 초상의 설정은 `authoring.performer.setup(converted)`이 만든다. 설정이 없으면 동작이 축을 직접 움직인다.

| 줄 | 뜻 |
| --- | --- |
| `input 이름 최소 최대` | 모델에 없는 입력. 기본값은 0. 예: 입 너비 `wide` |
| `drive 대상 원본 배율` | 원본이 기본값에서 벗어난 만큼에 배율을 곱해 대상에 더한다. 예: 고개를 돌려도 눈은 보는 사람에게 남는다 |
| `follow 축 속도` | 목표를 임계 감쇠 스프링으로 따라간다(rad/s) |
| `lag 축 당김 감쇠 배율`, `from 원본 배율` | 원본의 합을 뒤늦게 따라가는 스프링. 늦은 만큼을 tanh로 눌러 축에 넣는다. 머리카락이 고개보다 늦게 따라온다 |
| `change 초` | 입 그림 하나가 다른 그림으로 바뀌는 시간. 바뀌는 동안 적어도 하나는 불투명하다. `0`이면 한 번에 바뀐다. 초상은 `0`을 쓴다. 모든 입 그림이 같은 입 상자에 맞춰 늘어나고 상자는 부드럽게 움직이므로 튀지 않는다. 0.075초로 겹쳐 바꾸면 말하는 동안 셋 중 한 장면에서 입술이 두 겹으로 보였다 |
| `box 축…` | 입 모양이 정하는 축 |
| `shape 이름 그림축 시작값… 다벌린값…` | 입 모양. 첫 번째가 쉬는 모양이다 |

## C++

```cpp
#include <morph2d/performer.hpp>

morph2d::Performer figure(model, setup, seed);
for (const auto& file : motion_files) figure.add(morph2d::Action::load(file));
figure.play("smile");              // 세기와 빠르기: play("smile", 0.6, 1.2)
figure.play("nod");
figure.set("gaze_x", 0.5);         // 호스트가 넣는 값. 동작 위에 더해진다
figure.say(morph2d::speak("{joy}반가워요! {calm}오늘 어때요?"));
figure.advance(1.0 / 60);          // 매 프레임
auto vertices = figure.pose().evaluate();
```

- 같은 묶음의 동작을 부르면 앞의 것은 자기 `fade` 나가기로 빠지고 새 것이 들어온다. 이미 하고 있는 `loop`·`hold`를 다시 부르면 세기와 빠르기만 바뀐다.
- 안에서는 1/120초 이하로 나눠 계산한다. 같은 순서로 부르면 결과가 같고, 깜박임 간격은 `seed`로 정해진다.
- `settle()`은 페이드와 스프링을 바로 끝낸다. 표정 한 장을 뽑을 때 쓴다.

## Python

```python
from authoring import parallax, performer

converted = parallax.convert(rig)
actions = performer.motions(performer.STANDARD, performer.EXTRA, Path("work/motions"))  # 뒤의 폴더가 같은 이름을 바꾼다
result = performer.perform(runtime, converted.model.encode(), [
    "play joy", "settle", "advance 0.01", "say {smile}안녕하세요!", "advance 0.033 90",
], setup=performer.setup(converted), actions=actions)
info, pixels = runtime.preview_layered(converted.model.encode(), result["frames"][0], converted.load(Path("work")))
```

`perform`은 C++ 재생기로 대본을 돌려 `advance`마다 축 값을 돌려준다. 명령은 `play 이름 [세기 [빠르기]]`, `stop 이름`, `set 입력 값`, `say 글`, `hush`, `settle`, `advance 초 [횟수]`다. `missing`은 이 모델에 없는 축, `speeches`는 말의 길이·입 모양·글자별 시각이다.
