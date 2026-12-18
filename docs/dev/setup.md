# 빌드 환경

CMake 3.20 이상, C++20 컴파일러와 Ninja를 준비한다. 제작 도구와
Python 테스트에는 Python 3.12를 사용한다. 추가 Python 패키지는 필요 없다.

```sh
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build
ctest --test-dir build --output-on-failure
build/morph2d_player examples/flag.m2d bend 0.5 build/half.rgba
```

플레이어는 정점과 그리기 순서를 JSON으로 출력하고 화면을 행 우선 RGBA8로 저장한다.
성능을 측정하려면 `build/morph2d_tests examples/flag.m2d --measure`를 실행한다.

Python 바인딩, 설치 SDK와 소비자 예제는 [설치 SDK와 재생 검사](playback.md)를 참고한다.
