"""Demonstrate one atomic edit and a restore in an independent Python process."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

from .flag import flag
from .model import Runtime
from .project import Project, SetOffset


def change_end(displacement):
    return [SetOffset("cloth", key, vertex, (0, key*displacement))
            for key in (-1, 1) for vertex in (1, 2)]


def demonstrate(library, directory):
    directory.mkdir(parents=True, exist_ok=True)
    source = directory / "flag.m2project"
    project = Project.create(source, Runtime(library), flag())
    edits = change_end(16)
    original = project.export(1, directory / "original.m2d")
    proposed = project.preview(1, 1, edits)
    changed = project.commit(1, edits)
    if project.preview(changed, 1) != proposed:
        raise AssertionError("Saved pose differs from proposed edit")
    project.export(changed, directory / "changed.m2d")
    subprocess.run([sys.executable, "-m", "authoring.revise_flag", str(library), str(directory),
                    "--restore"], check=True)
    restored = project.export(3, directory / "restored.m2d")
    if original["asset_sha256"] != restored["asset_sha256"]:
        raise AssertionError("Restored model differs from original")
    print(json.dumps(project.history(), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("library", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--restore", action="store_true")
    args = parser.parse_args()
    if args.restore:
        Project(args.directory / "flag.m2project", Runtime(args.library)).restore(2, 1)
    else:
        demonstrate(args.library, args.directory)
