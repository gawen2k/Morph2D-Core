"""Inspect SDK output and accept bounded repairs only after replaying the whole suite."""

from copy import deepcopy
from dataclasses import dataclass, field
from itertools import islice
from math import dist, isfinite

from .model import Binding, ModelError
from .project import SetGrid, _area, _edges


@dataclass
class View:
    values: dict
    time: float = 0
    # Screen probes specify the maximum permitted final alpha.
    alpha_limits: dict = field(default_factory=dict)
    visible: tuple = ()
    hidden: tuple = ()


@dataclass
class Frame:
    view: View
    info: dict
    rgba: bytes
    issues: list
    frame: int

    def drawn(self):
        """Parts that leave ink in this pose. A part faded out to nothing has no visible defect."""
        return {part["id"] for part in self.info["parts"] if part.get("opacity") != 0}

    def report(self, code, part, position, actual, limit, **detail):
        self.issues.append(dict(code=code, part=part, frame=self.frame, time=self.view.time,
                                parameters=self.view.values, position=position, actual=actual,
                                limit=limit, **detail))


def inspect(runtime, model, views, seams=(), min_area=.1, gap=.01, jump=None):
    if not 0 < min_area <= 1 or not isfinite(gap) or gap < 0:
        raise ValueError("Invalid inspection limits")
    data = model.encode()
    frames, previous = [], {}
    parts = {p.id: p for p in model.parts}
    excluded = {}
    for index, view in enumerate(views):
        info, rgba = runtime.preview_many(data, view.values)
        frame = Frame(view, info, rgba, [], index)
        frames.append(frame)
        points = {p["id"]: p["vertices"] for p in info["parts"]}
        seen = frame.drawn()
        w, h = model.canvas
        for name, vertices in points.items():
            if name not in seen:
                continue
            part = parts[name]
            for i, tri in enumerate(part.triangles):
                rest = _area(_edges([part.vertices[j] for j in tri]))
                xy = [vertices[j] for j in tri]
                ratio = _area(_edges(xy)) / rest if rest else 0
                if ratio < min_area:
                    frame.report("flip" if ratio <= 0 else "shrink", name,
                                 [sum(v)/3 for v in zip(*xy)], ratio, min_area,
                                 triangle=i, vertices=tri)
            if jump is not None and name in previous:
                for i, (a, b) in enumerate(zip(previous[name], vertices)):
                    if dist(a, b) > jump:
                        frame.report("jump", name, b, dist(a, b), jump, vertices=[i])
        for a, i, b, j in seams:
            x, y = points[a][i], points[b][j]
            if {a, b} <= seen and dist(x, y) > gap:
                frame.report("gap", a, x, dist(x, y), gap, vertices=[i], peer=[b, j])
        for (x, y), limit in view.alpha_limits.items():
            if not (0 <= x < w and 0 <= y < h):
                raise ValueError("Probe outside canvas")
            alpha = rgba[4*(w*y+x)+3]
            if alpha > limit:
                frame.report("leak", "canvas", [x, y], alpha, limit)
        for name in set(view.visible) - set(view.hidden):
            if name not in points:
                frame.report("missing", name, None, 0, 1)
                continue
            if name not in excluded:
                other = deepcopy(model)
                binding = next((b for b in other.bindings if b.part == name), None)
                if binding is None:
                    binding = Binding(name)
                    other.bindings.append(binding)
                binding.opacity = 0
                excluded[name] = other.encode()
            if runtime.preview_many(excluded[name], view.values)[1] == rgba:
                frame.report("occluded", name, points[name][0], 0, 1)
        previous = {name: vertices for name, vertices in points.items() if name in seen}
    if not frames:
        raise ValueError("No sample poses")
    return frames


def grid_changes(model, reference):
    """Generate point edits relative to a known-good rig with the same topology."""
    for node in model.deformers:
        old = next(d for d in reference.deformers if d.id == node.id)
        if old.grid != node.grid:
            raise ValueError("Grid topology changed")
        for key in node.samples:
            prior = next(k for k in old.samples if (k.value, k.second) == (key.value, key.second))
            for i, offset in enumerate(prior.offsets):
                if offset != key.offsets[i]:
                    yield [SetGrid(node.id, key.value, i, offset, key.second)]


def repair(project, base, views, proposals, budget=16, **limits):
    """Keep trials in memory. Failed, stagnant or regressing proposals never reach disk."""
    views = tuple(views)
    def replay(edits):
        return inspect(project.runtime, project.candidate(base, edits), views, **limits)

    before = best = replay([])
    edits, trials = [], []
    for batch in islice(proposals, budget):
        if not any(f.issues for f in best):
            break
        candidate = edits + list(batch)
        try:
            results = replay(candidate)
        except (ModelError, IndexError, KeyError, ValueError) as error:
            trials.append(str(error))
            continue
        if any(not a.issues and (b.issues or a.rgba != b.rgba or a.info != b.info)
               for a, b in zip(best, results)):
            trials.append("regression")
        elif sum(len(f.issues) for f in results) >= sum(len(f.issues) for f in best):
            trials.append("no improvement")
        else:
            edits, best = candidate, results
            trials.append("improved")
    revision = project.commit(base, edits) if edits else base
    return revision, before, best, trials
