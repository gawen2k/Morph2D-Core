import argparse
import json
from pathlib import Path

from .hierarchy import hierarchy
from .images import compare
from .inspect_pose import View, grid_changes, repair
from .model import Runtime
from .project import Project, SetGrid


def example(path, runtime, budget=16):
    reference = hierarchy()
    project = Project.create(path, runtime, reference)
    bad = project.commit(1, [SetGrid("wave", 1, 4, (-26, 14)), SetGrid("wave", 1, 0, (9, 0))])
    views = [View(dict(tilt=t, bend=b)) for t in (0, -30, 30) for b in (-1, 0, 1)]
    proposals = list(grid_changes(project.candidate(bad), reference))
    proposals.insert(0, proposals[0]+[SetGrid("wave", -1, 3, (0, 20))])
    return repair(project, bad, views, proposals, budget, seams=[("cloth", 0, "pole", 4),
                                                               ("cloth", 5, "pole", 7)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("library", type=Path)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    out = args.directory
    out.mkdir(parents=True, exist_ok=False)
    rev, before, after, trials = example(out/"flag.m2project", Runtime(args.library))
    report = dict(revision=rev, trials=trials, before=[f.issues for f in before],
                  after=[f.issues for f in after])
    (out/"report.json").write_text(json.dumps(report, indent=2))
    panels = ['<!doctype html><meta charset="utf-8"><title>M4</title>',
              '<style>body{background:#eef2eb;color:#163c38;font:16px system-ui}svg{max-width:33%;height:auto}</style>',
              '<h1>깃발의 접합부와 삼각형 검사</h1><p>왼쪽부터 수정 전, 수정 후, 바뀐 픽셀입니다.</p>']
    for a, b in zip(before, after):
        panels.append(f'<h3>{a.view.values} · 결함 {len(a.issues)} → {len(b.issues)}</h3>')
        panels.append(compare(hierarchy(), a, b))
        if a.issues:
            panels.append('<br>'+compare(hierarchy(), a, b, (20, 12, 130, 112), 3))
    (out/"compare.html").write_text("\n".join(panels))
