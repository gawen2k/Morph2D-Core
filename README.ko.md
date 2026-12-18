# Morph2D

[English](README.md)

Morph2D는 LLM이 일러스트에 움직임을 만들고 사람이 재생 결과를 검수하는 범용 2D 애니메이션 프로젝트다.

- **제작** — Python API와 C++ 바인딩으로 파츠를 조립하고 리깅을 수정한다.
- **피드백** — LLM이 자세별 렌더링과 수치 검증 결과를 비교하며 모델을 다듬는다.
- **재생** — C++20 런타임이 제작 환경 없이 완성된 모델을 실행한다.

[모델 v1](docs/specs/model-v1.md)은 단일 파라미터로 텍스처 메시를 변형한다. [깃발 예제](examples/flag.m2d)는 Python에서 만든 모델을 C++20 플레이어로 재생하고 다섯 자세의 좌표와 RGBA를 비교한다. [빌드와 검증](docs/dev/setup.md)을 참고한다. [부분 수정과 복구](docs/specs/authoring.md)로 천만 수정하고 이전 버전을 복원할 수 있다. [Godot 예제](docs/dev/godot.md)는 Linux ARM64에서 검증했다. [모델 v2](docs/specs/model-v2.md)에서는 [깃대 회전과 천의 휘어짐](examples/hierarchy.m2d)을 두 축으로 제어한다.

[자세 진단·모션·리깅](docs/specs/playback.md)으로 결함을 수정하고 방향별 시트를 출력한다. [SDK 설치와 재생 예제](docs/dev/playback.md)에는 독립 C++ 앱, 대화와 달리기, Godot 확장과 단일 HTML 재생 절차가 있다.

이 공개판에는 범용 런타임과 제작 도구, 예제 소스가 들어 있다.

[빌드와 테스트](docs/dev/setup.md) · [설치 SDK와 소비자 예제](docs/dev/playback.md) · [Apache-2.0](LICENSE) · [외부 의존성 고지](THIRD_PARTY_NOTICES.md)

Developed by [MOTISOFT](https://motisoft.net).
