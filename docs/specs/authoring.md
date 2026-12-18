# M2 · 파츠 단위 수정과 복구

[제작 API](../../authoring/project.py) · [깃발 수정 예제](../../authoring/revise_flag.py) · [회귀 검사](../../tests/test_authoring.py)

## 저장 범위

작업 원본은 SQLite 파일 하나다. 각 리비전은 전체 모델 JSON, 변경 내역, 내보낼 [v1 모델](model-v1.md)의 SHA256을 갖는다. 첫 리비전은 1이다. 수정과 복구 모두 이전 행을 유지하고 새 행을 추가한다. 복구 이력에는 기준과 복원 원본 번호가 모두 남는다. 한 파일 안에서만 리비전 번호를 비교한다. 큰 원화는 리비전마다 중복 저장되므로 이 형식은 작은 제작 예제에 적합하다.

다음은 [빌드](../dev/setup.md) 후 비어 있는 작업 위치에서 실행하는 예다. 같은 파일이 있으면 `Project.create`가 거부한다. 이미 있는 파일은 `Project(path, runtime)`으로 연다.

```python
from pathlib import Path
from authoring.flag import flag
from authoring.model import Runtime
from authoring.project import Project, SetOffset

runtime = Runtime(Path("build/author/libmorph2d_authoring.so"))
project = Project.create(Path("build/my-flag.m2project"), runtime, flag())
base = project.summary()["revision"]
detail = project.describe("cloth", base)
edits = [SetOffset("cloth", key, i, (0, 16 * key))
         for key in (-1, 1) for i in (1, 2)]
before = project.preview(base, 1)
after = project.preview(base, 1, edits)
rev = project.commit(base, edits)
receipt = project.export(rev, Path("build/changed.m2d"))
restored = project.restore(rev, base)
```

- `summary`는 파츠 순서, ID, 정점·삼각형 수와 키만 반환한다. `describe`의 bounds는 원형 정점의 캔버스 좌표 [왼쪽, 위, 오른쪽, 아래]다. `part`는 지정한 파츠의 분리된 사본, `region`은 텍스처 좌표 (x, y, 너비, 높이)의 픽셀만 반환한다.
- [layer](../../authoring/layers.py)는 행 우선 RGBA8 바이트, 캔버스상의 왼쪽 위와 피벗으로 사각 메시와 텍스처 행을 만든다. `contour=True`는 알파가 0과 양수 사이에서 바뀌는 픽셀 경계에 격자선을 넣고 투명한 칸을 제외한다. 변형이 클 곳에 cuts_x, cuts_y로 내부 픽셀 경계를 추가할 수 있다. 복잡한 윤곽은 v1 메시 한도를 넘을 수 있다.
- `Part.usages`에 `Usage("mount", 315, 45, ["wave"])`를 붙이면 mount 관절의 315° 이상부터 0°를 지나 45° 미만까지가 wave 동작과 연결된다. `affected`는 수정 대상의 등록 구간과 동작을 돌려준다. 피벗과 사용 구간은 제작 메타데이터이며 v1 재생 파일에 들어가지 않는다.
- `SetOffset`은 키의 정점 변위 한 쌍을 교체하고 `SetTriangle`은 삼각형 하나의 인덱스 세 개를 교체한다. 배열 인덱스는 0부터 센다. 미리보기와 저장은 동일한 변경 목록을 적용하고 C++ 로더로 검증한다. 제작 API는 추가로 기준 삼각형의 면적과 모든 키 구간에서 방향이 유지되는지 검사한다. 선형 보간한 두 변의 외적은 이차식이므로 양 끝과 구간 안의 최솟값을 확인한다.
- 없는 파츠·키는 KeyError, 잘못된 수정 위치는 IndexError, 모델 오류는 ModelError의 diagnostic으로 확인한다. 실패한 묶음은 저장하지 않는다. 저장 직전 쓰기 잠금 아래에서 기준이 달라졌으면 StaleRevision을 반환한다. 최신 리비전을 다시 조회하고 변경안을 재검토한다.
- `export`는 지정한 리비전의 재생 파일을 원자적으로 교체하고 리비전과 해시를 돌려준다. `history`에서 대조할 수 있다. 저장과 내보내기는 별도 호출이다. 복구는 작업 원본에만 적용되며 기존 출력 파일은 명시적으로 다시 내보낼 때까지 유지된다.
