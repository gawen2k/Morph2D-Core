# Godot 깃발 사전 검증

[예제 장면](../../godot/project/flag.tscn) · [GDScript](../../godot/project/flag.gd) · [GDExtension](../../godot/extension.cpp) · [SDK 계약](../specs/model-v1.md)

## Linux ARM64에서 재현

[개발 환경](setup.md)을 준비하고 [Godot 4.7.2 일반판](https://github.com/godotengine/godot/releases/tag/4.7.2-stable)의 실행 파일을 사용한다. 아래 GODOT 경로를 설치 위치로 지정한다. 이 예제는 [godot-cpp 4.5](https://github.com/godotengine/godot-cpp/tree/e83fd0904c13356ed1d4c3d09f8bb9132bdc6b77) API를 대상으로 빌드한다. 의존성은 별도 체크아웃이며 SDK 기본 빌드에는 필요하지 않다.

```sh
GODOT="$PWD/build/tools/Godot_v4.7.2-stable_linux.arm64"
git clone --depth 1 --branch godot-4.5-stable https://github.com/godotengine/godot-cpp.git build/godot-cpp
test "$(git -C build/godot-cpp rev-parse HEAD)" = e83fd0904c13356ed1d4c3d09f8bb9132bdc6b77
cmake -S . -B build/probe -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DMORPH2D_GODOT_CPP="$PWD/build/godot-cpp" -DMORPH2D_GODOT_EXECUTABLE="$GODOT" \
  -DMORPH2D_AUTHORING=ON -DPython3_EXECUTABLE="$(command -v python3)"
cmake --build build/probe -j4
ctest --test-dir build/probe --output-on-failure
xvfb-run -a "$GODOT" --audio-driver Dummy --path build/probe/godot/project -- --verify-pixels
xvfb-run -a "$GODOT" --audio-driver Dummy --path build/probe/godot/project -- --hierarchy --verify-pixels
```

CMake가 빌드 폴더에 두 모델, 프로젝트와 공유 라이브러리를 모은다. Godot 4.7.2에서 처음 확장을 발견한 뒤 가져오기 종료 중 발생한 비정상 종료를 피하기 위해 생성된 프로젝트의 .godot/extension_list.cfg에 확장을 미리 등록한다. CTest의 godot_import가 프로젝트를 가져온 뒤 godot_flag가 헤드리스로 다섯 자세의 정점, 순서, UV, 인덱스, 텍스처 크기, 범위 제한, 잘못된 입력 뒤 상태 유지, 해제와 재열기를 검사한다. 화면이 있는 환경에서는 마지막 명령에서 xvfb-run과 --verify-pixels를 빼고 애니메이션을 재생한다. 시간에 따른 사인파 입력은 이 예제의 GDScript가 생성한다.

Morph2DPlayer는 RefCounted 객체다. open_model이 파일을 읽고 SDK 모델과 텍스처를 준비한 뒤에 교체한다. set_parameter는 SDK 인스턴스에 값을 전달하고 advance는 그릴 순서대로 parts를 반환한다. 실패는 error, 제한된 입력은 warning 키를 확인한다. Node2D가 평가된 정점과 UV를 RenderingServer에 제출한다. 프레임을 보관하는 동안 해당 텍스처 참조도 살아 있다.

[v2 모델](../specs/model-v2.md)은 --hierarchy로 재생한다. 헤드리스 검사에서 아홉 자세의 접합점과 천 끝 좌표를 비교하고 --verify-pixels로 각 자세의 겹침 색을 확인한다. 마스크가 있는 모델은 SDK가 합성한 화면을 canvas 텍스처 하나로 전달하며 parts는 비어 있다. 이 경로는 매 프레임 CPU 렌더링과 텍스처 업로드 비용이 든다.

## 설치한 깃발 예제

위의 Godot 빌드를 설치하면 프로젝트, 깃발 모델 두 개, 현재 빌드 대상의 확장 라이브러리, godot-cpp 라이선스가 함께 설치된다. 설치 경로에 쓰기 권한이 있어야 Godot가 가져오기 캐시를 만들 수 있다.

```sh
cmake --install build/probe --prefix "$PWD/build/godot-sdk"
PROJECT="$PWD/build/godot-sdk/share/morph2d/godot/project"
"$GODOT" --headless --path "$PROJECT" --import
"$GODOT" --headless --path "$PROJECT" -- --verify
"$GODOT" --path "$PROJECT"
```

제작 도구만 설치한 경우 이 위치의 Godot 파일은 `authoring.probe`에서 프로젝트를 조립할 때 쓰는 템플릿이다. 확장은 위의 Godot 빌드에서 생성한다.

## 실제 결과와 남은 대상

- Linux ARM64의 새 캐시에서 확장 목록을 포함한 최초 가져오기, v2 아홉 자세의 좌표와 160×144 화면의 겹침 색을 확인했다.

- Linux ARM64, Godot 4.7.2, Compatibility, Mesa llvmpipe에서 확장 로드와 다섯 자세가 통과했다. 96×96 뷰포트에서 깃대와 겹침, 투명 여백 및 x=79의 위·아래 색을 검사했다. 전체 픽셀 비교는 독립 SDK와 제작 경로에서 별도로 수행한다. Xvfb 환경의 V-Sync 변경 경고는 남아 있다.
- 두 축 키를 쓰는 초상 모델을 같은 환경(Compatibility, llvmpipe)에서 그려 SDK 결과와 비교했다(2026-12-24 KST). 1086×1448, 파츠 30개, 두 축 디포머 21개이며 절반 크기 텍스처를 모델에 넣었다(약 28 MB). 정지, yaw, 세 축 끝, 중간, 입 벌림, 교차 페이드의 열 자세에서 정점 67,236개가 float32로 완전히 같다. 화면 차이는 아래 표와 같다. 원화는 저장소에 넣지 않으므로 자동 검사에는 없다.

  | 그리는 방식 | 비교 대상 | RGB 평균 차이 | 8 초과 | 30 초과 |
  | --- | --- | --- | --- | --- |
  | 마스크가 있는 모델(SDK가 합성한 `canvas`) | SDK | 0 | 0 | 0 |
  | 마스크를 텍스처 알파에 미리 적용, nearest | SDK | 0.026~0.030 | 0.008 % 이하 | 0.0011 % 이하 |
  | 같은 모델, 기본 필터(linear) | SDK(nearest) | 3.25~3.32 | 약 12 % | 약 1.5 % |
  | 같은 모델, 기본 필터(linear) | SDK 외부 텍스처 렌더러 | 0.95 | 1.67~1.87 % | 0.04 % |
  | 투명한 픽셀에 이웃 색을 네 칸 채움, linear | SDK 외부 텍스처 렌더러 | 0.78~0.79 | 0.65~0.69 % | 0.005 % |

- Godot 프로젝트의 기본 텍스처 필터는 linear다. SDK 화면과 맞추려면 예제 장면처럼 노드의 `texture_filter`를 nearest로 둔다. 줄이거나 늘려 그리려고 linear를 쓸 때는 완전히 투명한 픽셀에도 이웃 색을 채운 텍스처를 쓴다. 투명한 픽셀의 색이 검정이면 보간할 때 섞여 가장자리가 어두워진다.
- 확장은 모델 안에 든 텍스처만 읽는다. [외부 텍스처](../specs/external-textures.md)는 연결할 수 없고, 32 MiB 한도 때문에 이 초상의 원본 해상도 텍스처는 넣지 못한다.
- Windows x86_64는 별도 빌드 디렉터리에서 동일한 확장을 DLL로 빌드하고 내보내기 시 *.m2d를 포함한다. 웹은 단일 스레드용 godot-cpp와 WebAssembly 확장, 확장 지원 템플릿 및 격리 헤더가 있는 서버를 준비한다. [M7 예제](playback.md)에서 Windows 빌드와 웹 실시간 재생을 확인했다. Windows 실기기 재생은 남아 있다.
