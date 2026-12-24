# M0 · 깃발 모델과 제작·재생 계약 v1

[정상 입력 전체](../../examples/flag.m2d)

## 제작 원본과 재생 파일

제작 측은 캔버스, 분리한 원화와 배치, 리깅 설정, 원본 리비전과 변경 이력을 소유한다. M1의 원본은 버전 관리하는 Python 조립 예제다. M2에서 부분 수정과 복구를 위한 리비전 기록을 추가한다. 내보내기는 아래 실행 데이터만 단일 파일에 쓴다. 미리보기는 저장 직전의 같은 바이트를 메모리에서 SDK에 전달한다. 로더는 원본 경로, 편집 이력, Python, Godot을 요구하지 않는다.

| 후보 | 의존성과 라이선스 | 선택 근거 |
| --- | --- | --- |
| 순서가 정해진 ASCII 토큰 | 자체 형식, C++20 표준 라이브러리 | v1 채택. 작은 예제를 직접 검토하고 오프라인에서 단독 로드할 수 있다. 큰 텍스처에는 비효율적이다. |
| JSON과 [nlohmann/json](https://json.nlohmann.me/home/license/) | MIT, C++ 헤더 추가 | 단독 로드 가능. 가변 필드가 많아질 때 재검토한다. |
| C 함수와 [Python 표준 라이브러리](https://docs.python.org/3/license.html)의 ctypes | PSF 라이선스의 Python은 제작 시에만 사용 | 채택. 헤더나 추가 패키지 없이 선택적으로 빌드한다. 버퍼 소유권을 명시해야 한다. |
| [pybind11](https://github.com/pybind/pybind11/blob/master/LICENSE) | BSD 3-Clause, 바인딩과 Python 개발 헤더 | SDK 단독 사용 가능. 객체별 편집 API를 확장할 때 검토한다. |

공백, 탭, CR, LF로 구분하고 아래 순서와 개수를 지킨다. 주석과 남는 토큰은 거부한다. ID는 종류별로 고유한 영문자·숫자·밑줄·하이픈 1~64자다. 수는 십진수이며 실수는 유한한 double로 읽는다. 파일은 최대 8 MiB([v3](model-v3.md)는 32 MiB)이며 토큰은 최대 64자다. 숫자 맨 앞의 +는 허용하지 않는다.

1. `morph2d 1`, `canvas width height` (각 1~2048 px), `parameter id min default max`. v1은 축 하나이며 min < max, 기본값은 양 끝을 포함한 범위 안이다.
2. `textures N` 다음에 N개(1~256)의 `texture id width height`와 가로×세로 개의 RRGGBBAA 8자리 16진수. 각 변은 1~2048, 왼쪽 위부터 행 우선, 알파를 곱하기 전 색이다.
3. `parts N` 다음에 N개(1~256)의 `part id texture_id`. 뒤에 나올수록 앞에 그린다. 각 파츠에 다음 세 묶음이 이어진다.
   - `vertices V`와 V개(3~65536)의 x y u v. 원점은 왼쪽 위, 오른쪽 +x, 아래 +y, 단위는 px. UV는 같은 방향의 [0,1]이다.
   - `triangles T`와 T개(1~65536)의 0 기반 정점 번호 세 개.
   - `keys K`와 K개(0 또는 2~256)의 `key value` 및 정점 순서대로 V쌍의 dx dy(px). 첫 키는 min, 끝 키는 max, 사이는 엄격히 증가한다. 위치·변위·키·범위의 절댓값은 최대 10⁶이다.

모델은 로드 후 불변이며 여러 인스턴스가 공유한다. 각 인스턴스는 기본값에서 시작한다. 키가 없으면 원위치, 인접 키 a,b 사이에서는 원위치에 `lerp(Δa, Δb, (value-a)/(b-a))`를 더한다. 예제의 pole은 고정이고 cloth의 정점 0,3은 (16,16), (16,48)에 고정된다. 정점 1,2의 x는 80이고 y에 각각 8×bend를 더한다.

| bend | -1 | -0.5 | 0 | 0.5 | 1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 오른쪽 위 y | 8 | 12 | 16 | 20 | 24 |
| 오른쪽 아래 y | 40 | 44 | 48 | 52 | 56 |

## 실패 입력과 복구

정상 파일에서 한 곳씩만 치환한다. 첫 실패에 code, target, path, actual, expected를 문자열로 반환한다. 표의 경로는 대상 내부의 0 기반 경로다. 로드 성공 후에만 기존 모델을 교체하고 잘못된 값 설정은 이전 값을 유지한다.

| 입력 변경 | code | target | path | actual | expected |
| --- | --- | --- | --- | --- | --- |
| part cloth → part pole | duplicate_id | pole | id | pole | unique |
| cloth banner → cloth lost | missing_reference | cloth | texture | lost | texture id |
| 천의 첫 삼각형 0 1 2 → 0 1 4 | invalid_index | cloth | triangles[0][2] | 4 | 0..3 |
| 80 16 1 0 → 80 nan 1 0 | invalid_number | cloth | vertices[1].y | nan | finite [-1e6,1e6] |
| morph2d 1 → morph2d 4 | unsupported_version | model | version | 4 | 1, 2 or 3 |

유한한 범위 초과 입력은 가장 가까운 끝값으로 제한하고 `clamped` 경고를 반환한다. bend=2는 1로 평가한다. 비유한 입력과 알 수 없는 ID는 오류다. 제작 측은 검증에 실패하면 이전 파일을 덮어쓰지 않는다.

## 호출과 화면

| 목적 | C++ SDK | GDScript용 GDExtension 제안 |
| --- | --- | --- |
| 열기 | `auto model = Model::load(bytes);` | `node.open_model("res://flag.m2d")` |
| 인스턴스와 값 | `Instance player(model);` 및 `player.set("bend", 0.5);` | 노드마다 인스턴스를 만들고 `node.set_parameter("bend", 0.5)` |
| 평가와 그리기 | `player.evaluate()` 또는 `player.render()` | `node.advance(0.0)` 후 다시 그리기 |
| 모션과 시간(M5 예정) | `play(id)`, `advance(dt)`, `stop()` | `node.play_motion(id)`, `node.advance(dt)`, `node.stop_motion()` |
| 해제 | 인스턴스와 마지막 모델 참조의 수명 종료 | `node.close_model()` 또는 노드 해제 |

시간은 초, dt는 유한한 0 이상이다. v1 정적 자세는 시간에 무관하다. SDK가 보간·변형 및 향후 물리·모션 상태를 계산한다. 확장은 Godot 리소스를 바이트로 읽고 평가된 각 파츠의 정점, UV, 삼각형, 텍스처를 같은 로컬 픽셀 좌표와 순서로 CanvasItem에 제출한다. M3 마스크는 지정 파츠에만 알파를 곱하고 다음 파츠 전에 해제한다. SDK 오류는 확장에서 같은 다섯 필드의 Dictionary로 변환하고 오류와 경고를 구분해 호출자에게 돌려준다. 텍스처는 그리기 참조가 끝날 때까지 보유한다.

## 방향 예제와 검증 순서

주기 축은 후속 형식에서 `period=360`으로 표시한다. 남 0°, 남서 45°, 서 90°이며 각도는 `((a % 360) + 360) % 360`으로 정규화한다. 시간 0.25초, 속도 80 px/s, 상체 90°를 유지하면 이동 0°와 360°는 동일한 (0°,90°,80,0.25) 입력이다. 이동만 45°로 바꿔도 상체와 재생 시점은 유지한다. 카메라 투영은 평가 뒤에 적용한다. 한 주기 D초에 방향 N개와 시간 F개를 취하면 행 r은 −360r/N도, 열 c는 cD/F초다. N=32, F=8이면 256칸, 28행은 남서쪽이고 D=1이면 2열이 0.25초다. 연속 입력 17°를 행에 맞춰 반올림하지 않는다.

1. 표의 좌표, 독립 인스턴스, 실패별 응답을 C++로 대조한다.
2. 투명 배경에서 픽셀 중심을 표본으로 삼아 삼각형의 위·왼쪽 경계를 포함하고 공유 변을 한 번 그린다. UV에 크기를 곱해 내림한 뒤 끝 픽셀로 제한한다. 퇴화 삼각형은 건너뛴다. 캔버스로 자른 삼각형 경계 상자의 누적 면적이 프레임당 67,108,864픽셀을 넘으면 render_limit 오류를 반환한다. RGBA8 색 공간에서 source-over로 합성한다. 기본 자세의 (0,0)은 투명, (13,10)은 금속, 겹침 (16,16)은 빨강, (16,47)은 청록이다.
3. Python 조립 직후의 C++ 미리보기와 내보낸 파일만 읽은 별도 C++ 프로세스의 다섯 자세에서 파츠 순서·좌표·RGBA 전부를 비교한다. 고정 환경의 허용 차이는 0이다. 실패하면 최초 불일치와 최대 오차, 픽셀 차이 영상을 남긴다.
4. Godot 어댑터 구현 뒤 동일 자산의 다섯 자세를 Windows와 웹에서 따로 검증한다.
