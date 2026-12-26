# Morph2D

[English](README.md)

**[▶ 실시간 데모 — 말하는 초상](https://gawen2k.github.io/Morph2D-Core/?lang=ko)** — 초상 네 개가 브라우저에서 고개를 돌리고, 시선을 옮기고, 말하고, 표정을 바꾼다 (English / 한국어).

- **A**와 **D**만 이미지 생성 단계부터 [리깅용 원화 그리기 스킬](docs/llm-skills/artwork-draw.md)을 사용해 레이어별로 그렸다.
- **B**와 **C**는 완성된 원화를 [원화 분리 스킬](docs/llm-skills/artwork-split.md)로 분해해 만들었다.
- **목소리:** 한국어 대사는 [풀잎TTS](https://github.com/heavyrain39/PulipTTS), 영어 대사는 [mesm-tts](https://huggingface.co/mesmertech/mesm-tts)가 방문자의 기기 안에서 읽는다. 둘 다 오픈소스 음성 합성 모델이다(Apache-2.0). 입 모양, 자막, 표정은 두 모델이 알려 주는 소리 길이를 따르고, 표정마다 대사와 말투가 다르다. 목소리를 켤 때만 내려받으며 한국어는 약 10MB, 영어는 인물마다 약 5MB이다.
- **[다른 인물 다섯](https://gawen2k.github.io/Morph2D-Core/samples/?lang=ko):** **E**부터 **I**까지는 모두 리깅용 원화 그리기 스킬로 그렸다. **I**를 조립할 때는 아직 이 저장소에 없는 조립 도구 수정을 함께 썼다.

이 페이지는 자체 WebGL2 미리보기 플레이어를 쓴다. [이전 데모](https://gawen2k.github.io/Morph2D-Core/expressions/)는 A(당시 이름 E3)의 표정을 WebAssembly로 재생해 비교한다. 두 음성 모델은 데모 페이지에만 들어 있다. Morph2D에는 음성 엔진이 없으며 어떤 음성이든 그에 맞춘 입 동작을 받아 재생한다.

Morph2D는 Python 제작 도구를 갖춘 범용 2D 메시 애니메이션 엔진이다. LLM이 일러스트에 움직임을 만들고 사람이 재생 결과를 검수한다. 원하는 움직임을 설명하면 LLM이 리깅을 만들거나 고치고, 사람은 렌더링한 결과를 확인한다. 완성한 모델은 독립 C++20 런타임이 Python과 LLM 없이 재생한다.

- **제작** — Python API와 C++ 바인딩으로 파츠를 조립하고 리깅을 수정한다. [부분 수정과 복구](docs/specs/authoring.md)로 깃발의 천 부분만 고치거나 이전 버전을 복원할 수 있다.
- **피드백** — LLM이 자세별 렌더링과 수치 검증 결과를 비교하며 모델을 다듬는다. [자세 진단·모션·리깅](docs/specs/playback.md) 도구로 결함을 수정하고 방향별 시트를 출력한다.
- **레이어 리깅** — PSD·OpenRaster·PNG 원화를 레이어로 조립하고, 머리카락과 옷감의 흔들림을 물리로 만들고, 뒤집힘·틈·튐을 검사한다([레이어 리깅과 재생](docs/specs/layered.md)).
- **드러난 그림 검사** — [`authoring.exposure`](docs/specs/exposure.md)는 움직일 때 드러나는 잘린 가장자리, 단색 면, 배경의 자국, 레이어 사이의 틈과 화면 이탈을 자세와 좌표로 알려 준다.
- **재생** — C++20 런타임이 제작 환경 없이 완성된 모델을 실행한다. [SDK 설치와 재생 예제](docs/dev/playback.md)에는 독립 C++ 앱, 대화와 달리기, Godot 확장과 단일 HTML 재생 절차가 있다. [Godot 예제](docs/dev/godot.md)는 선택 사항이며 Linux ARM64에서 검증했다.

[모델 v1](docs/specs/model-v1.md)은 단일 파라미터로 텍스처 메시를 변형한다. [모델 v2](docs/specs/model-v2.md)는 여러 축과 계층 디포머를 더한다. [모델 v3](docs/specs/model-v3.md)에는 두 축 키 디포머와 불투명도 키가 있고 디포머 256개, 파일 32 MiB까지 쓸 수 있다. [깃발 예제](examples/flag.m2d)는 Python에서 만든 모델을 C++20 플레이어로 재생하고 다섯 자세의 좌표와 RGBA를 비교한다. [깃대 예제](examples/hierarchy.m2d)는 깃대 회전과 천의 휘어짐을 두 축으로 제어한다.

이 공개판에는 범용 런타임과 제작 도구, 예제 소스가 들어 있다.

**코딩 에이전트로 쓸 때**는 [AGENTS.md](AGENTS.md)를 먼저 읽게 한다. 요청마다 볼 문서와 도구, 그대로 실행되는 예제, 검사 방법과 한계가 영어로 정리되어 있다. Claude Code는 [CLAUDE.md](CLAUDE.md)로 같은 내용을 읽는다.

## 초상 스킬

코딩 에이전트가 그림에서 움직이는 초상까지 만드는 절차다. Claude(`.claude/skills`), Codex(`.agents/skills`), Grok(`.grok/skills`)용 진입 파일이 있다. 절차 문서와 [조립 도구](docs/specs/assemble.md) 설명은 한국어와 [영어](README.md#portrait-skills)로 있고 이미지 생성 지시문은 영어다. 절차 문서가 가리키는 다른 명세는 한국어로만 있다.

| 스킬 | 쓰는 때 | 결과 |
| --- | --- | --- |
| [리깅용 원화 그리기](docs/llm-skills/artwork-draw.md) ([지시문](docs/llm-skills/artwork-draw-prompts.md)) | 인물을 새로 만들거나 다시 그려도 될 때 | 뒷머리, 얼굴, 정수리, 앞가닥을 온전한 조각으로 생성 |
| [원화 분리](docs/llm-skills/artwork-split.md) ([지시문](docs/llm-skills/artwork-split-prompts.md)) | 있는 그림의 모양을 그대로 지켜야 할 때 | 원화를 레이어로 나누고 가려진 곳은 보조 그림으로 채움 |

스킬은 순서, 수치, 검사 방법을 적은 문서다. [`authoring.assemble`](docs/specs/assemble.md)은 리깅용 원화 그리기로 만든 그림을 완성된 레이어로 조립한다. 그림에서 얼굴·귀·목·옷·눈·입을 찾아 나누고, 머리 조각의 초록 배경을 지우고, 색을 맞추고, 그림자를 만든다. 눈으로 찾아야 하는 몇 곳만 설정 파일에 적는다. 아래 빌드의 제작 라이브러리가 필요하다. 원화 분리에는 지정한 경로를 따라 레이어를 자르는 `authoring.artwork`가 있고, 완성된 그림에서 부위를 스스로 찾는 도구는 없다.

```sh
python3 -m authoring.assemble build/author/libmorph2d_authoring.so pieces build/layers
```

조각에서 움직이는 인물까지는 명령 하나로 만든다. [`authoring.character`](docs/specs/character.md)는 조립, 여백 맞추기, 변환, 끝 자세 검사, 표준 동작을 차례로 실행하고 인물 파일 `.m2c`를 만든다. [`authoring.page`](docs/specs/page.md)는 그 파일을 넣은 HTML 한 파일을 만들며, 여기서 표정·동작·말하기를 확인한다. 화면을 만들 때만 Emscripten이 필요하다.

```sh
python3 -m authoring.artcheck build/author/libmorph2d_authoring.so pieces
python3 -m authoring.character build build/author/libmorph2d_authoring.so pieces build/hero --name hero
python3 -m authoring.page build/player.html build/hero/hero.m2c --engine build/engine.js
```

- [`authoring.artcheck`](docs/llm-skills/artwork-draw.md)는 구상 그림과 조각에서 자세, 입꼬리, 눈썹, 귀의 수, 여백을 잰다.
- [동작 파일](docs/specs/performer.md)은 짧은 글 파일이다. 숨쉬기, 깜박임, 표정 여덟 가지, 고갯짓, 말하는 몸짓이 들어 있고, 파일을 더하면 동작이 는다. C++ 런타임의 `Performer`가 Python 없이 재생하며, 한국어와 영어 글에서 입 모양을 만든다.

리깅용 원화 그리기와 이 도구들은 화풍과 비례가 다른 초상 여섯 명으로 끝까지 시험했다. 모두 한쪽 귀가 보이는 반측면 여성 초상이다.

[시차 초상 변환기](docs/specs/parallax.md)는 완성한 레이어를 고개 좌우·상하·기울임, 입 모양, 눈 깜박임, 시선, 눈썹과 입꼬리, 숨쉬기, 머리카락 흔들림을 축으로 움직이는 v3 모델로 바꾼다. 시간에 따른 움직임은 연기 재생기가 맡는다. `fit`은 고개를 끝까지 움직여도 머리가 화면 안에 남도록 인물을 줄이고, `convert --check`는 끝 자세 15개에서 드러난 그림을 찾는다. 데모 페이지의 인물도 읽을 수 있다. 아래 빌드의 제작 라이브러리와 libwebp가 필요하다.

```sh
curl -L https://gawen2k.github.io/Morph2D-Core/ -o build/demo.html
python3 -m authoring.parallax_page build/demo.html A build/a
python3 -m authoring.parallax fit build/author/libmorph2d_authoring.so build/a/source.json build/a-fitted --measure
python3 -m authoring.parallax describe build/a/source.json build/a/rig.json
python3 -m authoring.parallax convert build/author/libmorph2d_authoring.so build/a/rig.json build/a-model \
  --pose rest:0,0,0 --pose turn:15,-10,16 --check
```

## 빌드와 첫 재생

C++20 컴파일러, CMake 3.20 이상, Ninja가 필요하다. 독립 SDK와 Python 제작 도구는 Linux ARM64에서 검증했다. [빌드와 검증](docs/dev/setup.md)과 [SDK 설치 안내](docs/dev/playback.md)에 Python 바인딩, 독립 C++ 예제, 브라우저 재생 방법이 있다.

```sh
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build
ctest --test-dir build --output-on-failure
build/morph2d_player examples/flag.m2d bend 0.5 build/flag.rgba
```

플레이어는 정점 좌표와 그리기 순서를 JSON으로 출력하고, 96 × 96 RGBA 프레임을 `build/flag.rgba`에 저장한다. 비공개 취약점 제보는 [보안 정책](SECURITY.md)을 참고한다.

## Linux에서 Python 제작 도구 쓰기

Python 3.12가 있으면 선택 기능인 제작 라이브러리를 빌드하고 깃발 모델을 만들 수 있다. 제작 도구는 Python 표준 라이브러리만 쓴다.

```sh
cmake -S . -B build/author -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DMORPH2D_AUTHORING=ON -DPython3_EXECUTABLE="$(command -v python3)"
cmake --build build/author
ctest --test-dir build/author --output-on-failure
python3 -m authoring.flag build/author/libmorph2d_authoring.so build/authored-flag.m2d
build/author/morph2d_player build/authored-flag.m2d bend 0.5 build/authored-flag.rgba
```

## 라이선스와 크레딧

[MIT 라이선스](LICENSE)로 배포한다. 선택 의존성과 재배포 조건은 [외부 의존성 고지](THIRD_PARTY_NOTICES.md)를 참고한다.

[MOTISOFT](https://motisoft.net)에서 바이브 코딩으로 개발했다. 자연어와 AI 코딩 에이전트로 엔진을 개발하고, 코드와 렌더링 결과를 검수하며 개선한다.

공식 연락처는 [motisoft26@gmail.com](mailto:motisoft26@gmail.com)이다.
