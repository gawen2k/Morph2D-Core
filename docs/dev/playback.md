# 설치 SDK와 재생 검사

[동작과 진단 명세](../specs/playback.md) · [개발 환경](setup.md) · [Godot 준비](godot.md)

## 독립 SDK와 제작 도구

Linux ARM64의 GCC 13 Release에서 사용한 명령이다. 먼저 개발 환경 안내에 따라 Python과 C++ 도구 모음을 준비한다. 설치본을 별도 앱에 연결할 때 CMake의 Morph2D 패키지를 찾을 수 있도록 설치 루트를 지정한다.

```sh
cmake -S . -B build/pure -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build/pure -j4
ctest --test-dir build/pure --output-on-failure
cmake --install build/pure --prefix "$PWD/build/install"
cmake -S build/install/share/morph2d/consumer -B build/standalone -G Ninja \
  -DCMAKE_PREFIX_PATH="$PWD/build/install"
cmake --build build/standalone
build/standalone/consumer build/install/share/morph2d/hierarchy.m2d build/standalone/pose.rgba

cmake -S . -B build/sdk -G Ninja -DCMAKE_BUILD_TYPE=Release -DMORPH2D_AUTHORING=ON \
  -DPython3_EXECUTABLE="$(command -v python3)"
cmake --build build/sdk -j4
ctest --test-dir build/sdk --output-on-failure
cmake --install build/sdk --prefix "$PWD/build/package"
LIB="$PWD/build/sdk/libmorph2d_authoring.so"
python3 -m authoring.repair_flag "$LIB" build/repair
python3 -m authoring.sheets "$LIB" build/actors
```

repair_flag는 새 디렉터리에 작업 원본과 report.json, compare.html을 남긴다. sheets는 지정 디렉터리의 같은 이름의 시트를 갱신한다. 설치한 제작 패키지는 share/morph2d에서 해당 설치 루트의 lib/libmorph2d_authoring.so와 함께 사용한다.

| 조합 | 호환 범위 |
| --- | --- |
| C++20 SDK | v1, v2, [v3](../specs/model-v3.md) 파일 로드. 그 외 버전은 unsupported_version. 소유권은 shared_ptr로 공유하며 재생 인스턴스별 값은 독립이다. |
| 제작용 바인딩 | 이전 단일 축 C 진입점 유지. 다축·트랙·기사 입력 함수는 이번 소스와 함께 빌드한 라이브러리로 실행한다. Python 3.12에서 검사했다. |
| Godot | 4.7.2 일반판 Compatibility와 godot-cpp 4.5 API. GDExtension의 capture는 SDK 합성 결과를 복사해 반환한다. 화면 자체의 읽기와 구분한다. |

[최소 소비자](../../examples/consumer/main.cpp)처럼 Diagnostic을 처리하고 기존 입력 파일과 출력 파일을 구분한다. [테스트](../../tests/runtime.cpp)는 버전별 크기 한도를 넘는 파일, 잘린 데이터, 잘못된 참조와 버전을 거부하고 기존 모델이 유지되는지 확인한다. [프로젝트](../specs/authoring.md)는 임시 파일 검증 이후에만 실행 자산을 교체한다.

## Godot 예제 내보내기

먼저 [Linux 예제](godot.md)의 godot-cpp와 호스트를 준비한다. 아래 명령은 호스트 빌드를 build/probe에 둔다. Windows는 LLVM-MinGW 20261215 UCRT aarch64 호스트 도구의 bin을 PATH에 넣었다. 웹은 Emscripten 4.0.20을 활성화한다. 검증에 사용한 공식 4.7.2 내보내기 템플릿은 windows_release_x86_64.exe와 web_dlink_nothreads_release.zip이다. 해당 버전의 Godot 템플릿 디렉터리에 설치한다.

```sh
cmake -S . -B build/win -G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF \
  -DMORPH2D_GODOT_CPP="$PWD/build/godot-cpp" -DCMAKE_SYSTEM_NAME=Windows \
  -DCMAKE_SYSTEM_PROCESSOR=x86_64 -DCMAKE_CXX_COMPILER=x86_64-w64-mingw32-clang++ \
  -DCMAKE_C_COMPILER=x86_64-w64-mingw32-clang -DCMAKE_RC_COMPILER=x86_64-w64-mingw32-windres \
  -DCMAKE_SHARED_LINKER_FLAGS=-static -DCMAKE_CXX_FLAGS="-include cstdlib -include cstring -include algorithm"
cmake --build build/win --target morph2d_godot -j3

# Emscripten 캐시에 위치 독립 C++ 예외 처리 라이브러리를 준비한다.
echo 'int main(){return 0;}' >build/main.cpp
em++ -O2 -sMAIN_MODULE=2 -fwasm-exceptions build/main.cpp -o build/release.js
emcmake cmake -S . -B build/web -G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF \
  -DMORPH2D_GODOT_CPP="$PWD/build/godot-cpp" -DGODOTCPP_THREADS=OFF \
  -DCMAKE_CXX_FLAGS=-fwasm-exceptions
cmake --build build/web --target morph2d_godot -j3
python3 -m authoring.probe "$LIB" build/demo \
  build/probe/godot/project/bin/morph2d_godot.so \
  build/win/godot/project/bin/morph2d_godot.dll \
  build/web/godot/project/bin/morph2d_godot.wasm
"$GODOT" --headless --path build/demo --import
"$GODOT" --headless --path build/demo -- --verify
mkdir -p build/site build/windows
"$GODOT" --headless --path build/demo --export-release Web "$PWD/build/site/index.html"
"$GODOT" --headless --path build/demo --export-release Windows "$PWD/build/windows/Morph2D.exe"
```

Windows에서는 EXE·PCK·DLL을 함께 둔다. 웹은 단일 스레드 확장 지원 빌드다. 로컬 HTTP 서버에서 wasm은 application/wasm으로 제공하고 Cross-Origin-Opener-Policy는 same-origin, Cross-Origin-Embedder-Policy는 require-corp로 설정했다. 기본 웹 빌드와 확장 지원 템플릿을 혼합하지 않는다. Godot 4.5 바인딩의 디버그 할당 코드는 디버그 엔진의 메모리 여백을 전제로 한다. 릴리스 내보내기에는 template_release를 사용한다.

[예제 노드](../../godot/project/actors.gd)는 시작할 때 기준 프레임을 검사한다. 모델 교체 시 이전 텍스처와 인스턴스를 해제하고 시각을 초기화한다. Space로 전신과 대화를 바꾸고 좌우로 진행 방향, 위아래로 조준 방향을 조절한다. F로 연속 회전과 고정 방향을 바꾸고 A로 갑옷을 교체한다. 대화용 상반신은 96×96 캔버스이며 대화창 배치는 사용 앱이 맡는다.

## 단일 HTML

Godot 웹 내보내기를 로컬 파일로 열면 Chromium이 별도 wasm과 PCK 읽기를 거부한다. 아래 뷰어는 SDK를 별도로 링크하고 리그와 기본 표정을 한 파일에 포함한다. WebAssembly가 없는 환경은 기본 표정만 표시한다.

```sh
em++ -O3 -std=c++20 -fwasm-exceptions -Iinclude src/model.cpp src/evaluate.cpp \
  src/render.cpp src/motion.cpp examples/viewer.cpp -sSINGLE_FILE=1 \
  -sSINGLE_FILE_BINARY_ENCODE=0 -sENVIRONMENT=web -sEXPORTED_FUNCTIONS=_malloc,_free \
  -sEXPORTED_RUNTIME_METHODS=HEAPU8 -sALLOW_MEMORY_GROWTH=1 -o build/offline.js
python3 -m authoring.viewer build/offline.js build/lab.html build/actors/talk0.png
```

움직이는 초상을 확인하는 화면은 따로 있다. [인물 재생 화면](../specs/page.md)을 쓴다.

## 성능 기준과 범위

Linux ARM64 Neoverse-N1, GCC 13 Release에서 기본 자세 500회, 한 스레드에서 측정했다. 여덟 인스턴스는 모델을 공유하고 순차 렌더링한다. 아래는 95백분위 마이크로초와 프로세스 전체 최대 RSS이다. 명령은 [개발 환경](setup.md)의 --measure를 사용한다.

| 모델 | 로드 | 평가 | 평가 포함 렌더링 | 8개 렌더링 | RSS KiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| v1 깃발 | 13.56 | 0.12 | 81.72 | 747.72 | 3452 |
| v2 깃발 | 30.88 | 0.52 | 97.08 | 844.68 | 3572 |
| 기사 | 428.04 | 3.12 | 94.68 | 747.96 | 3712 |
| 대화 | 94.76 | 1.52 | 215.72 | 1688.44 | 3712 |

시트 생성 비용은 모델별 JSON의 summary에서 확인한다. 공격 32방향 256칸은 PNG 74,044바이트였으며 같은 호스트에서 생성과 재검사에 약 0.50초가 들었다. 여덟 방향 투구와 공통 텍스처를 조립한 합성 예제다. 수작업 원화 대비 제작 시간 절감률과 실제 게임 프레임 예산은 측정하지 않았다.

## 확인 결과와 남은 범위

- Linux ARM64의 독립 앱에서 설치 SDK로 160×144 RGBA 프레임 92,160바이트를 만들었다. 설치한 제작 패키지로 정적 예제 왕복 검사, 수정, 방향별 시트, Godot 프로젝트 조립과 단일 HTML 생성을 확인했다.
- Linux와 Chromium의 Godot 웹 내보내기에서 깃발 5자세, 기사 256자세의 순서·정점·SDK RGBA, 대화 16자세의 합성 결과와 재열기를 검사했다. 좌표 허용 오차는 0.0001 px이며 SDK 이미지의 SHA-256은 원본 바이트를 소문자 16진 문자열로 변환한 뒤 대조한다. GPU 최종 화면 전체의 픽셀 일치를 의미하지 않는다. WebGL의 ReadPixels 대기 경고와 Xvfb의 V-Sync 경고가 있었다.
- 단일 HTML의 WebAssembly는 Chromium에서 32방향 공격 시트의 256칸과 모든 채널이 일치했다. WebAssembly를 끈 환경의 기본 표정 표시도 별도로 확인했다.
- Windows x86_64는 교차 빌드와 EXE·PCK·DLL 내보내기까지 확인했다. 편집기 없는 Windows PC에서 실제 재생, 대상 기기의 프레임 시간·메모리, 게임 내 대화 장면의 발화·표정·해제와 기존 시트 호환은 미검증이다. 실제 게임의 소스와 배포 상태는 변경하지 않았다.
