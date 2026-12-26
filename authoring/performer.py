"""Motion files and the performer: faces, gestures, idle motion and speech on a model's axes.

A motion file adds values to the rest values of a model's axes over time. The files next to this module are the
standard set; more of them are added by putting them in a folder. `perform` plays them on a model the way the C++
runtime does and returns the axis values, `setup` writes what a parallax portrait adds to its axes: springs, inputs
that move several axes at once, and its mouth shapes.
"""

from __future__ import annotations

import ctypes as ct
import json
from pathlib import Path

from .model import ModelError, Runtime
from .parallax_face import MOUTH

STANDARD = Path(__file__).parent / "motions"
EXTRA = STANDARD / "extra"


def motions(*folders: Path) -> dict[str, bytes]:
    """Motion files by name, the standard ones first. A later file of the same name replaces an earlier one."""
    found = {}
    for folder in folders or (STANDARD,):
        paths = sorted(Path(folder).glob("*.motion"))
        if not paths:
            raise ValueError(f"No .motion files in {folder}")
        found.update((path.stem, path.read_bytes()) for path in paths)
    return found


def perform(runtime: Runtime, model: bytes, script: str | list[str], *, setup: str = "",
            actions: dict[str, bytes] | None = None, seed: int = 1) -> dict:
    """Play a script and return the axis values of every frame.

    Script commands, one a line: play ID [STRENGTH [SPEED]], stop ID_OR_GROUP, set INPUT VALUE, say TEXT, hush,
    settle (finish fades and springs at once), advance SECONDS [TIMES]. Each advance records a frame.
    The result has frames (a dict of axis values each), speeches (text, length, cues, marks, starts, questions)
    and missing (axes a motion names that this model lacks).
    """
    text = (script if isinstance(script, str) else "\n".join(script)).encode()
    actions = motions() if actions is None else actions
    run, result = runtime._lib.morph2d_perform, []
    run.argtypes = [ct.c_char_p, ct.c_size_t, ct.c_char_p, ct.c_size_t, ct.POINTER(ct.c_char_p),
                    ct.POINTER(ct.c_size_t), ct.c_size_t, ct.c_char_p, ct.c_size_t, ct.c_uint64, runtime._receive]
    run.restype = ct.c_int
    receive = runtime._receive(lambda header, _, size: result.append(json.loads(header)))
    files, written = list(actions.values()), setup.encode()
    if run(model, len(model), written, len(written), (ct.c_char_p * len(files))(*files),
           (ct.c_size_t * len(files))(*map(len, files)), len(files), text, len(text), seed, receive) or not result:
        raise RuntimeError("Native performance failed")
    if "error" in result[0]:
        raise ModelError(result[0]["error"])
    axes = result[0].pop("axes")
    return dict(result[0], frames=[dict(zip(axes, frame)) for frame in result[0]["frames"]])


def setup(converted) -> str:
    """The performer setup of a parallax portrait."""
    rig = converted.rig
    axes = {converted.model.parameter[0], *(axis[0] for axis in converted.model.axes)}
    lines = ["morph2d_performer 1"]

    def there(line, *names):
        if set(names) <= axes:
            lines.append(line)
    if converted.plain:
        raise ValueError("A version 2 model has no axes for a performance")
    if rig.shapes and set(MOUTH) <= axes:
        half = round((rig.closed[2] - rig.closed[0]) / 2, 3)
        lines += ["input wide -0.5 0.5  # share the mouth gets wider by",
                  f"drive mouth_l wide {-half:g}", f"drive mouth_r wide {half:g}"]
    # Eyes that look at the viewer stay there while the head turns; brows and lids go along with a look.
    there("drive gaze_x yaw -0.045", "gaze_x", "yaw")
    there("drive gaze_y pitch 0.06", "gaze_y", "pitch")
    there("drive brow_in gaze_y -0.16", "brow_in", "gaze_y")
    there("drive brow_out gaze_y -0.16", "brow_out", "gaze_y")
    for name, rate in (("yaw", 18), ("pitch", 18), ("tilt", 18), ("gaze_x", 26), ("gaze_y", 26),
                       *((side, 40) for side in MOUTH)):
        there(f"follow {name} {rate}", name)
    for name, pull, brake, gain, sources in (("sway_x", 62, 6.2, .15, (("yaw", 2.2), ("tilt", 3.2))),
                                             ("sway_y", 70, 8, .2143, (("pitch", -1.2),))):
        if name in axes:
            lines.append(f"lag {name} {pull} {brake} {gain}")
            lines += [f"from {source} {share}" for source, share in sources]
    if rig.shapes and set(MOUTH) <= axes:
        # One picture at a time: all of them fit the mouth box, which moves on smoothly, so the change does not jump,
        # while two half transparent mouths show double lips for a third of the time somebody talks.
        lines += ["change 0", "box " + " ".join(MOUTH)]
        for name, shape in rig.shapes.items():
            picture = f"show_{shape['show']}" if shape["show"] else "lips"
            lines.append(f"shape {name} {picture} " + " ".join(f"{v:g}" for v in (*shape["low"], *shape["full"])))
    return "\n".join(lines) + "\n"
