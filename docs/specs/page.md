# 인물 재생 화면

[묶음 도구](../../authoring/page.py) · [화면](../../web/page.html) · [조작과 그리기](../../web/page.js) · [WebAssembly 다리](../../web/engine.cpp) · [검사](../../tests/test_authoring_page.py) · [브라우저 검사](../../tests/page.cjs) · [인물 파일](character.md) · [동작 파일과 연기 재생기](performer.md)

완성한 [인물 파일](character.md#인물-파일)을 열어 표정·동작·말하기를 확인하는 HTML 한 파일이다. 엔진이 안에 들어 있어 서버와 네트워크가 필요 없고, 연 파일은 화면 밖으로 나가지 않는다. 모든 인물에 같은 화면을 쓴다.

```sh
source emsdk/emsdk_env.sh   # Emscripten SDK를 받은 폴더. em++를 PATH에 넣는다. 4.0.20에서 확인했다
python3 -m authoring.page build/player.html                                 # 빈 화면. 파일을 끌어다 놓는다
python3 -m authoring.page build/player.html work/out/이름.m2c --engine build/engine.js
```

뒤에 적은 인물 파일은 처음부터 화면에 들어간다. `--engine`이 가리키는 파일이 없으면 그 자리에 엔진을 빌드하고, 있으면 다시 쓴다. 엔진 소스를 고친 뒤에는 그 파일을 지우고 다시 만든다. 그림이 든 화면은 인물 파일과 같이 저장소에 커밋하지 않는다.

## 조작

| 조작 | 내용 |
| --- | --- |
| 파일 끌어다 놓기, 열기 버튼 | `.m2c`는 인물 추가, `.motion`은 동작 추가, 소리 파일은 녹음 붙이기. 여러 개를 함께 놓을 수 있다 |
| 표정·동작 버튼 | 인물 파일에 든 동작이 모두 나온다. 이름은 동작 파일의 `title`을 쓴다. 모르는 동작은 공통 아이콘으로 보인다 |
| 말하기 | 글을 쓰면 입 모양과 자막이 나온다. `{기쁨}`이나 `{joy}`로 표정을 바꾼다. 없는 이름은 뺀다 |
| 녹음 붙이기 | 같은 글을 녹음한 소리 길이에 입 모양을 맞춘다 |
| 목소리 | 기기에 있는 목소리로 읽는다. 처음에는 꺼져 있다. 목소리가 없으면 입만 움직인다 |
| 그림 끌기, 두 번 누르기 | 고개를 돌리고, 처음으로 되돌린다 |
| 시선 | 커서와 손가락 → 보는 사람 → 직접 조절 |
| 조절 막대 | 고개 세 방향, 눈 두 방향, 바람, 동작 세기. 모델에 없는 축은 나오지 않는다 |

- 화면에서 더한 동작은 창을 닫을 때까지 모든 인물에 쓴다. 인물 파일에 남기려면 [동작 더하기](character.md#동작-더하기) 명령을 쓴다.
- 파일이 잘못되면 이유를 알리고 보던 인물을 그대로 둔다. 압축을 푼 크기는 256 MiB까지 받는다.
- 화면 언어는 주소의 `?lang=ko|en`을 따르고, 없으면 브라우저 언어가 한국어일 때 한국어, 아니면 영어다.
- 기기가 움직임 줄이기로 설정되어 있으면 대기 동작을 끄고 시작한다.

## 다른 스크립트에서 조작하기

`--script`로 넣은 스크립트는 `morph2d` 이벤트를 받은 뒤 `window.morph2d`를 쓴다.

```js
addEventListener('morph2d', () => {
  morph2d.set({ expression: 'smile', yaw: 8, look: 'viewer', lang: 'ko' });
  morph2d.play('nod');
  morph2d.say('{joy}반가워요!');
  morph2d.onchange = () => console.log(morph2d.values());
  // 목소리 엔진 연결. starts는 글자마다 소리 나는 시각(초)이며 없어도 된다
  morph2d.voice = async (text, language, { marks, expression, figure }) => ({ sound: audioBuffer, starts });
});
```

| 이름 | 내용 |
| --- | --- |
| `set(값)`, `values()` | 조절 막대, `look`(cursor·viewer·free), `idle`, `voice`, `expression`, `lang` |
| `open(bytes, 이름)`, `show(번호)`, `cast()` | 파일 열기, 인물 바꾸기, 인물 이름 |
| `play`, `stop`, `say`, `hush`, `home`, `actions()` | 동작과 말하기 |
| `pause`, `resume`, `step(초)`, `picture(너비)`, `state()`, `axis(축)` | 멈추고 원하는 만큼 진행해 PNG와 축 값을 얻는다. 검사와 그림 뽑기에 쓴다 |

`voice`가 `null`을 돌려주면 기기 목소리를 쓴다. `starts`를 주면 자막과 입 모양이 글자마다 그 시각에 맞춰 간다. 음성 엔진은 저장소에 넣지 않는다.

## 그리는 방법

- 자세와 동작은 C++ SDK가 WebAssembly로 계산하고 WebGL 2가 삼각형을 그린다. 정점 약 25,000개인 초상에서 한 프레임 계산은 가운데값 4.3 ms다(Neoverse-N1의 Node 22, 2026-12-25 KST). 휴대전화의 프레임 시간은 재지 않았다.
- 순서, 불투명도, 마스크는 `draw_order()`와 `appearance()`를 따른다. 마스크는 화면 크기의 텍스처에 그려 알파만 곱한다.
- 실제 초상의 다섯 자세를 1086×1448로 그려 SDK 렌더와 비교했다. 채널 차이의 평균은 0.02~0.05, 최대는 17이다(255 단계, Chromium의 소프트웨어 WebGL).

## 검사

```sh
export MORPH2D_LIBRARY="$PWD/build/author/libmorph2d_authoring.so" PYTHONPATH="$PWD:$PWD/tests"
export MORPH2D_PAGE_ENGINE="$PWD/build/engine.js" MORPH2D_PLAYWRIGHT=playwright가 있는 폴더
python3 -m unittest test_authoring_page
```

앞의 두 변수만 있으면 묶는 방법만 검사한다. `MORPH2D_PAGE_ENGINE`까지 주면 그려 만든 인물로 Chromium에서 화면 네 크기, 모든 버튼, 말하기와 녹음, 파일 추가, 잘못된 파일 아홉 가지, 그래픽 장치 초기화, SDK와의 그림 비교를 약 30초에 확인한다. 가진 화면 하나만 볼 때는 `node tests/page.cjs 화면.html 결과폴더 동작.motion 인물.m2c`를 쓴다.

기기 목소리, 실제 휴대전화, Safari와 Firefox는 확인하지 않았다.
