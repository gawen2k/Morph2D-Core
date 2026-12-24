"""Append-only authoring revisions. Only the selected model is exported to the SDK."""

import hashlib
import json
import math
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path

from .model import Binding, Deformer, Model, ModelError, Number, Part, Point, Runtime, Sample, Usage


class StaleRevision(ValueError):
    pass


@dataclass(frozen=True)
class SetOffset:
    part: str
    key: Number
    vertex: int
    offset: Point


@dataclass(frozen=True)
class SetGrid:
    node: str
    key: Number
    point: int
    offset: Point
    # Second-axis key of the sample, for a deformer keyed on two axes.
    second: Number | None = None


@dataclass(frozen=True)
class SetTriangle:
    part: str
    triangle: int
    indices: tuple[int, int, int]


def _part(model, name):
    for part in model.parts:
        if part.id == name:
            return part
    raise KeyError(name)


def _apply(model, edit):
    if isinstance(edit, SetGrid):
        for node in model.deformers:
            if node.id == edit.node:
                for sample in node.samples:
                    if sample.value == edit.key and sample.second == edit.second:
                        if type(edit.point) is not int or not 0 <= edit.point < len(sample.offsets):
                            raise IndexError(edit.point)
                        sample.offsets[edit.point] = edit.offset
                        return
        raise KeyError((edit.node, edit.key, edit.second))
    part = _part(model, edit.part)
    if isinstance(edit, SetOffset):
        if type(edit.vertex) is not int or not 0 <= edit.vertex < len(part.vertices):
            raise IndexError(edit.vertex)
        for key, offsets in part.keys:
            if edit.key == key:
                offsets[edit.vertex] = edit.offset
                return
        raise KeyError((edit.part, edit.key))
    if isinstance(edit, SetTriangle):
        if type(edit.triangle) is not int or not 0 <= edit.triangle < len(part.triangles):
            raise IndexError(edit.triangle)
        part.triangles[edit.triangle] = edit.indices
        return
    raise TypeError("Unsupported edit")


def _edges(points):
    a, b, c = points
    return b[0] - a[0], b[1] - a[1], c[0] - a[0], c[1] - a[1]


def _area(e):
    return e[0] * e[3] - e[1] * e[2]


def _validate_faces(model):
    # The signed double area of a linearly interpolated triangle is quadratic.
    # Check its interior minimum as well as both keys. This is authoring policy,
    # independent of the renderer's ability to draw either winding.
    for part in model.parts:
        positions = [(x, y) for x, y, _, _ in part.vertices]
        for index, tri in enumerate(part.triangles):
            rest = _edges([positions[j] for j in tri])
            sign = 1 if _area(rest) >= 0 else -1
            minimum = abs(_area(rest))
            previous = None
            for _, offsets in part.keys:
                current = _edges([(positions[j][0] + offsets[j][0], positions[j][1] + offsets[j][1])
                                  for j in tri])
                minimum = min(minimum, sign * _area(current))
                if previous is not None:
                    delta = [a-b for a, b in zip(current, previous)]
                    quadratic = sign * _area(delta)
                    linear = sign * (_area(current) - _area(previous)) - quadratic
                    if quadratic > 0 and -2 * quadratic < linear < 0:
                        minimum = min(minimum, sign * _area(previous) - linear**2 / (4 * quadratic))
                previous = current
            if minimum <= 0:
                raise ModelError(dict(code="invalid_triangle", target=part.id,
                                      path=f"triangles[{index}]", actual=str(minimum),
                                      expected="positive oriented area throughout the key interval"))


def _decode(source):
    obj = json.loads(source)
    obj["canvas"] = tuple(obj["canvas"])
    obj["parameter"] = tuple(obj["parameter"])
    for p in obj["parts"]:
        p["vertices"] = [tuple(v) for v in p["vertices"]]
        p["triangles"] = [tuple(t) for t in p["triangles"]]
        p["keys"] = [(k, [tuple(point) for point in offsets]) for k, offsets in p["keys"]]
        if p["pivot"] is not None:
            p["pivot"] = tuple(p["pivot"])
        p["usages"] = [Usage(**u) for u in p["usages"]]
    obj["parts"] = [Part(**p) for p in obj["parts"]]
    obj["axes"] = [tuple(axis) for axis in obj.get("axes", [])]
    for node in obj.get("deformers", []):
        if node["grid"] is not None:
            node["grid"] = tuple(node["grid"])
        for sample in node["samples"]:
            sample["pivot"] = tuple(sample["pivot"])
            sample["offsets"] = [tuple(point) for point in sample["offsets"]]
        node["samples"] = [Sample(**sample) for sample in node["samples"]]
    for binding in obj.get("bindings", []):
        binding["switches"] = [tuple(s) for s in binding["switches"]]
        binding["fades"] = [tuple(f) for f in binding.get("fades", [])]
    obj["deformers"] = [Deformer(**node) for node in obj.get("deformers", [])]
    obj["bindings"] = [Binding(**b) for b in obj.get("bindings", [])]
    return Model(**obj)


def _digest(model):
    return hashlib.sha256(model.encode()).hexdigest()


class Project:
    def __init__(self, path: Path, runtime: Runtime):
        self.path = path.resolve()
        self.runtime = runtime

    @classmethod
    def create(cls, path: Path, runtime: Runtime, model: Model):
        project = cls(path, runtime)
        project._validate(model)
        # Exclusive creation avoids clobbering an existing project or asset.
        project.path.touch(exist_ok=False)
        with closing(sqlite3.connect(project.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE revisions (
                id INTEGER PRIMARY KEY, source TEXT NOT NULL, changes TEXT NOT NULL,
                asset_sha256 TEXT NOT NULL)""")
            project._insert(db, model, {"create": 1})
        return project

    def _connect(self):
        return sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True)

    @staticmethod
    def _insert(db, model, changes):
        row = db.execute("INSERT INTO revisions(source, changes, asset_sha256) VALUES(?,?,?)",
                         (json.dumps(asdict(model), allow_nan=False), json.dumps(changes), _digest(model)))
        return row.lastrowid

    def history(self):
        with closing(self._connect()) as db:
            rows = db.execute("SELECT id, changes, asset_sha256 FROM revisions ORDER BY id")
            return [dict(revision=i, changes=json.loads(changes), asset_sha256=sha)
                    for i, changes, sha in rows]

    def _read(self, revision=None):
        with closing(self._connect()) as db:
            if revision is None:
                row = db.execute("SELECT id, source FROM revisions ORDER BY id DESC LIMIT 1").fetchone()
            else:
                row = db.execute("SELECT id, source FROM revisions WHERE id=?", (revision,)).fetchone()
            if row is None:
                raise KeyError(revision)
            return row[0], _decode(row[1])

    def summary(self, revision=None):
        rev, model = self._read(revision)
        return dict(revision=rev, canvas=model.canvas, parameter=model.parameter, axes=model.axes,
                    parts=[dict(id=p.id, texture=p.texture, vertices=len(p.vertices),
                                triangles=len(p.triangles), keys=[k for k, _ in p.keys]) for p in model.parts])

    def part(self, name, revision=None):
        _, model = self._read(revision)
        return _part(model, name)

    def region(self, name, rect, revision=None):
        _, model = self._read(revision)
        rows = model.textures[_part(model, name).texture]
        x, y, w, h = rect
        if not (0 <= x < x+w <= len(rows[0]) and 0 <= y < y+h <= len(rows)):
            raise ValueError("Region outside texture")
        return [row[x:x+w] for row in rows[y:y+h]]

    def describe(self, name, revision=None):
        rev, model = self._read(revision)
        part = _part(model, name)
        rows = model.textures[part.texture]
        xs, ys, _, _ = zip(*part.vertices)
        return dict(revision=rev, id=name, pivot=part.pivot,
                    bounds=[min(xs), min(ys), max(xs), max(ys)],
                    texture_size=[len(rows[0]), len(rows)],
                    transparent=sum(pixel[-2:] == "00" for row in rows for pixel in row),
                    usages=[asdict(u) for u in part.usages])

    def affected(self, base, edits):
        edits = list(edits)
        model = self._candidate(base, edits)
        names = {e.part for e in edits if not isinstance(e, SetGrid)}
        changed = {e.node for e in edits if isinstance(e, SetGrid)}
        parents = {d.id: d.parent for d in model.deformers}
        for binding in model.bindings:
            node = binding.deformer
            while node:
                if node in changed:
                    names.add(binding.part)
                node = parents[node]
        names.update(b.part for b in model.bindings if b.mask in names)
        return {p.id: [asdict(u) for u in p.usages] for p in model.parts if p.id in names}

    def candidate(self, base, edits=()):
        """Return an isolated, validated model for a batch of preview frames."""
        return self._candidate(base, edits)

    def _validate(self, model):
        name, _, default, _ = model.parameter
        self.runtime.preview(model.encode(), name, default)
        _validate_faces(model)
        for part in model.parts:
            if part.pivot is not None and (len(part.pivot) != 2 or not all(map(math.isfinite, part.pivot))):
                raise ValueError(f"Invalid pivot for {part.id}")
            for usage in part.usages:
                if not (usage.joint and 0 <= usage.start < 360 and 0 <= usage.end <= 360
                        and usage.start != usage.end and usage.motions and all(usage.motions)):
                    raise ValueError(f"Invalid direction metadata for {part.id}")

    def _candidate(self, base, edits):
        current, model = self._read()
        if current != base:
            raise StaleRevision(f"Expected {base}, current revision is {current}")
        for edit in edits:
            _apply(model, edit)
        self._validate(model)
        return model

    def preview(self, base, value, edits=()):
        model = self._candidate(base, edits)
        if isinstance(value, dict):
            return self.runtime.preview_many(model.encode(), value)
        return self.runtime.preview(model.encode(), model.parameter[0], value)

    def _append(self, base, model, changes):
        # Validate outside the write lock, then check again under the lock.
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT MAX(id) FROM revisions").fetchone()[0]
            if current != base:
                raise StaleRevision(f"Expected {base}, current revision is {current}")
            return self._insert(db, model, changes)

    def commit(self, base, edits):
        edits = list(edits)
        if not edits:
            raise ValueError("Empty batch")
        model = self._candidate(base, edits)
        changes = [dict(operation=type(e).__name__, **asdict(e)) for e in edits]
        return self._append(base, model, {"base": base, "edits": changes})

    def restore(self, base, revision):
        _, model = self._read(revision)
        self._validate(model)
        return self._append(base, model, {"base": base, "restore": revision})

    def export(self, revision, path: Path):
        protected = {str(self.path) + suffix for suffix in ("", "-journal", "-wal", "-shm")}
        if str(path.resolve()) in protected:
            raise ValueError("Cannot overwrite the authoring project")
        rev, model = self._read(revision)
        self.runtime.export(model, path)
        return dict(revision=rev, asset_sha256=_digest(model))
