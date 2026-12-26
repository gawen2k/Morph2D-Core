"""Eyes, brows, mouth corners, blush, breath and hair sway of a layered parallax portrait.

`describe` measures them from the layers. `Face` holds the reference motion for one point, and `stages`
turns it into the deformers that authoring.parallax puts below the head turn. Every stage is the reference
of one step sampled on a grid, looked up at the point the steps before it moved, so the model and the
reference go through the same steps in the same order.

Values are the same for every figure: 1 on a brow axis is 16 px on an eye with an iris radius of 30 px, 1 on
smile lifts the mouth corners by a tenth of the mouth's width.
"""

from __future__ import annotations

import math

SIDES = ("L", "R")
ROLES = ("white", "iris", "lash", "closed", "joy")
SHUT = ("closed", "joy")
MOUTH = ("mouth_l", "mouth_t", "mouth_r", "mouth_b")
# id, least, rest, most
AXES = {
    "breath": (-1, 0, 1), "sway_x": (-1, 0, 1), "sway_y": (-1, 0, 1),
    "wind_sin": (-1.5, 0, 1.5), "wind_cos": (-1.5, 0, 1.5),
    "blink_l": (0, 0, 1), "blink_r": (0, 0, 1), "lid": (.5, 1, 1), "slant": (0, 0, .4), "joy": (0, 0, 1),
    "gaze_x": (-3, 0, 3), "gaze_y": (-2, 0, 2),  # up to 1 a glance, beyond it all the way to the edge of the eye
    "brow_in": (-1.5, 0, 1.5), "brow_out": (-1.5, 0, 1.5), "brow_mid": (-1.5, 0, 1.5), "brow_knit": (-1.5, 0, 1.5),
    "smile": (-1.5, 0, 1.5), "blush": (0, 0, 1),
}
# Mouth shape: pictures that can show it, how far it opens, its width. The first picture there is wins.
SHAPES = {
    "A": (("A", .92, 1), ("E", 1, .95)),
    "EO": (("A", .6, .84), ("E", .8, .84)),
    "E": (("E", .85, 1), ("A", .55, 1.05)),
    "I": (("I", 1, 1), ("E", .5, 1.05), ("A", .35, 1.1)),
    "EU": (("E", .3, .84), ("I", .7, .84), ("A", .25, .95)),
    "S": (("I", .8, .78), ("E", .4, .8), ("A", .25, .85)),
    "O": (("O", 1, 1), ("A", .7, .7)),
    "U": (("O", .45, .84), ("A", .35, .6)),
}
BLINK_KEYS = (0, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1)
LOOK, LOOK_FAR = .24, .42  # share of the eye the upper lid comes down by when the eyes look down, by 1 and all the way
RAISE, PRESS = .12, .05  # share of the eye the upper lid goes up when they look all the way up and the lower one down
ASIDE, FAR = 4.5, 1.6  # at most how much farther than by 1 the eyes look aside, and up and down, all the way
HELD = .65, 1.08  # share of the iris radius from its middle to a corner that runs to a point, and to a blunt one
RIGID = .82  # share of the height of the eye, from the lower lid up, that comes down without being stretched
HAIRS = .45  # height the upper lashes and the crease keep over the line when the eye is shut
FOLD = 17  # columns the lines of an eye are measured at
SWAP = ((.38, .56), (.5, .66)), ((.76, .86), (.85, .94))  # blink where the shut picture comes and the open one goes: without and with a fold
CORNER = .22  # where the lifted mouth line crosses the resting one, as the square of the way to the corner


def smooth(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


def _clamp(x, low=0.0, high=1.0):
    return min(high, max(low, x))


def _mix(a, b, t):
    return a + (b - a) * t


def lid_open(blink, lid=1.0):
    """Height of the open eye over its height at rest."""
    return (1 - .86 * smooth(0, .9, blink)) * (1 + (lid - 1) * (1 - smooth(0, .7, blink)))


def _line(knots, x):
    """Value at x of a line given as (first x, step, values), level beyond its ends."""
    start, step, values = knots
    n = _clamp((x - start) / step, 0, len(values) - 1)
    i = min(int(n), len(values) - 2)
    return _mix(values[i], values[i + 1], n - i)


class Face:
    """The validated face section of a rig description and its reference steps for one point."""

    def __init__(self, data: dict, layers: list[dict], closed):
        self.data, self.closed = data, closed
        self.eyes, self.brows = data.get("eyes") or {}, data.get("brows") or {}
        for layer in layers:
            for key, known in (("eye", self.eyes), ("brow", self.brows)):
                if layer.get(key) is not None and layer[key] not in known:
                    raise ValueError(f"Layer {layer['id']} belongs to an unknown {key} {layer[key]!r}")
            if (layer.get("eye") is None) != (layer.get("role") is None) or layer.get("role") not in (None, *ROLES):
                raise ValueError(f"Layer {layer['id']} needs an eye together with a role, one of {', '.join(ROLES)}")
        for name, eye in self.eyes.items():
            if name not in SIDES or not eye["top"] < eye["lid"] or eye["inner"] == eye["outer"]:
                raise ValueError(f"Invalid eye {name!r}")
            fold = eye.get("fold")
            if fold and (not fold["step"] > 0 or "closed" not in fold or
                         any(len(fold[key]) != 3 for key in ("open", *SHUT) if key in fold) or
                         len({len(line) for key in ("open", *SHUT) if key in fold for line in fold[key]}) != 1 or
                         len(fold["open"][0]) < 2):
                raise ValueError(f"Invalid fold of eye {name!r}")
        if not set(self.brows) <= set(SIDES) or any(b["inner"] == b["outer"] for b in self.brows.values()):
            raise ValueError("Invalid brows")

    def axes(self, layers: list[dict]) -> list[str]:
        """The axes that move something in this figure."""
        roles = {(layer.get("eye"), layer.get("role")) for layer in layers if layer.get("eye")}
        swings = any(layer.get("swing") for layer in layers)
        used = {"breath": bool(self.data.get("breath")), "smile": bool(self.data.get("smile") and self.closed),
                "blush": any(layer.get("blush") for layer in layers), "joy": any(role == "joy" for _, role in roles),
                "blink_l": any(eye == "L" for eye, _ in roles), "blink_r": any(eye == "R" for eye, _ in roles)}
        for names, there in ((("lid", "slant", "gaze_x", "gaze_y"), roles), (("sway_x", "sway_y"), swings and self.data.get("sway")),
                             (("wind_sin", "wind_cos"), swings and self.data.get("wind")),
                             (("brow_in", "brow_out", "brow_mid", "brow_knit"), any(layer.get("brow") for layer in layers))):
            used.update(dict.fromkeys(names, bool(there)))
        return [name for name in AXES if used[name]]

    # Reference steps. Each takes a point and the axis values and returns the moved point.

    def _lower(self, eye, y, share):
        """Bring the open eye down to a share of its height. The lash line keeps its thickness on the way."""
        height, depth = eye["lid"] - eye["top"], eye["lid"] - y
        if depth <= 0 or share == 1:
            return y
        edge = min(eye["reach"], RIGID * height, .93 * height / share)
        if depth < edge:
            return eye["lid"] - depth * share
        return eye["lid"] - edge * share - (depth - edge) * (height - edge * share) / max(1.0, height - edge)

    def fold(self, side, eye, x, y, pose):
        """Bring the lash line of the open eye down onto the line of the shut one, and the opening to nothing.

        Between the lines nothing is squeezed that shows: the white closes over the iris, which stays round. The
        lashes over the line lie down with it, and what is below the lower lid only moves close to it.
        """
        lines, share = eye.get("fold"), smooth(0, .9, pose.get("blink_" + side.lower(), 0.0))
        if not lines or not share:
            return x, y
        top, low, lid = (_line((lines["x"], lines["step"], line), x) for line in lines["open"])

        def goal(name):
            over, under, reach = (_line((lines["x"], lines["step"], line), x) for line in lines[name])
            if y < top:
                return over - (top - y) * HAIRS
            if y < low:
                return _mix(over, under, (y - top) / (low - top))
            if y < lid:
                return under
            return y + (under - lid) * (1 - smooth(0, reach, y - lid))
        end = goal("closed")
        if "joy" in lines and pose.get("joy"):
            end = _mix(end, goal("joy"), pose["joy"])
        return x, _mix(y, end, share)

    def look(self, side, eye, x, y, pose):
        """The lids go with a look up or down. Beyond a glance they leave that to a blink that closes the eye."""
        gaze = pose.get("gaze_y", 0.0)
        far = _clamp(abs(gaze) - 1) * (1 - smooth(0, .7, pose.get("blink_" + side.lower(), 0.0)))
        if gaze <= 0:
            return x, self._lower(eye, y, 1 + RAISE * far)
        height = eye["lid"] - eye["top"]
        press = PRESS * height * far * (1 - smooth(0, height / 3, abs(y - eye["lid"])))
        return x, self._lower(eye, y, 1 - LOOK * min(1.0, gaze) - (LOOK_FAR - LOOK) * far) + press

    def slant(self, eye, x, y, pose):
        across = _clamp((x - eye["inner"]) / (eye["outer"] - eye["inner"]))
        return x, self._lower(eye, y, 1 - pose.get("slant", 0.0) * (1 - across))

    def lid(self, side, eye, x, y, pose):
        blink, lid = pose.get("blink_" + side.lower(), 0.0), pose.get("lid", 1.0)
        # Where the lash line folds down, only the lids of an expression are left to do here.
        return x, self._lower(eye, y, lid_open(blink, lid) / (lid_open(blink) if eye.get("fold") else 1))

    def gaze(self, eye, x, y, pose):
        """Up to 1 the iris moves by the glance of the eye. Beyond that it goes on to the edge of the eye, reached at
        the end of the axis, on an ellipse, so that a look into a corner does not leave the opening."""
        across, up, down = eye["gaze"]
        far = eye.get("far") or (-across, across, -up, down)
        gx, gy = pose.get("gaze_x", 0.0), pose.get("gaze_y", 0.0)
        near = [_clamp(gx, -1, 1) * across, _clamp(gy, -1, 1) * (down if gy > 0 else up)]
        end = [near[0] + _clamp((abs(gx) - 1) / 2) * (far[gx > 0] - near[0]),
               near[1] + _clamp(abs(gy) - 1) * (far[3] - down if gy > 0 else far[2] + up)]
        size = far[gx > 0] or 1, far[2 + (gy > 0)] or 1
        u, v = near[0] / size[0], near[1] / size[1]
        a, b = (end[0] - near[0]) / size[0], (end[1] - near[1]) / size[1]
        share, room, all_ = 1.0, 1 - u * u - v * v, a * a + b * b
        if all_ and (u + a) ** 2 + (v + b) ** 2 > 1:
            half = u * a + v * b
            share = _clamp((math.sqrt(half * half + all_ * room) - half) / all_) if room > 0 else 0.0
        return x + near[0] + share * (end[0] - near[0]), y + near[1] + share * (end[1] - near[1])

    def brow_lift(self, brow, x, y, pose):
        u = _clamp((x - brow["inner"]) / (brow["outer"] - brow["inner"]))
        return x, y - self.data["brow"] * _mix(pose.get("brow_in", 0.0), pose.get("brow_out", 0.0), u)

    def brow_shape(self, brow, x, y, pose):
        u = _clamp((x - brow["inner"]) / (brow["outer"] - brow["inner"]))
        gain = self.data["brow"]
        return (x + gain * pose.get("brow_knit", 0.0) * (1 - u) * math.copysign(1, brow["inner"] - brow["outer"]),
                y - gain * pose.get("brow_mid", 0.0) * 4 * u * (1 - u))

    def corner(self, source, x, y, pose, lower):
        """Lift the ends of a mouth picture. Taken before the picture is fitted, so the fit's height is undone.

        Rounded lips hardly have corners to lift: a picture much narrower than the closed mouth keeps its shape.
        """
        u = _clamp((x - (source[0] + source[2]) / 2) / ((source[2] - source[0]) / 2), -1.25, 1.25)
        high = max(.35, (self.closed[3] + lower - self.closed[1]) / (source[3] - source[1]))
        ends = smooth(.55, .8, (source[2] - source[0]) / (self.closed[2] - self.closed[0]))
        return x, y - self.data["smile"] * pose.get("smile", 0.0) * ends * (u * u - CORNER) / high

    def sway(self, share, x, y, pose):
        """Hair that trails the head or moves in the wind. share is 0 at the root."""
        if share <= 0:
            return x, y
        side, down = self.data.get("sway") or (0, 0)
        return x + side * share * pose.get("sway_x", 0.0), y + down * share * pose.get("sway_y", 0.0)

    def wind(self, share, x, y, pose):
        """A wave that runs down the hair. The host turns wind_sin and wind_cos through its phase."""
        if share <= 0 or not self.data.get("wind"):
            return x, y
        side, down, along, across = self.data["wind"]
        s, c = pose.get("wind_sin", 0.0), pose.get("wind_cos", 0.0)
        first, second = along * y + across * x, 2.5 * across * x
        return (x + side * share * (s * math.cos(first) + c * math.sin(first)),
                y + down * share * (s * math.cos(second) + c * math.sin(second)))

    def breathe(self, x, y, pose):
        breath = self.data.get("breath")
        if not breath or not pose.get("breath"):
            return x, y
        (low, high), end = breath["line"], breath["end"]
        share = (1 - .35 * smooth(low, high, y)) * (1 - smooth(_mix(low, end, .5), end, y))
        return x, y + breath["move"] * pose["breath"] * share

    def settle(self, layer, x, y, pose):
        """The steps of an eye or a brow, in the order the stages have."""
        side = layer.get("eye")
        if side is not None:
            eye = self.eyes[side]
            if layer["role"] == "iris":
                return self.gaze(eye, x, y, pose)
            if layer["role"] not in SHUT:
                x, y = self.fold(side, eye, x, y, pose)
                x, y = self.look(side, eye, x, y, pose)
                x, y = self.slant(eye, x, y, pose)
                x, y = self.lid(side, eye, x, y, pose)
        side = layer.get("brow")
        if side is not None:
            x, y = self.brow_lift(self.brows[side], x, y, pose)
            x, y = self.brow_shape(self.brows[side], x, y, pose)
        return x, y

    # The same steps as grid deformers. grid(name, axis, area, keys, offset, size, second) samples one.

    def stages(self, layer: dict, grid) -> list:
        """Deformers of an eye or brow layer, first step first."""
        name, made = layer["id"], []

        def step(move, first, second=None):
            """Offsets of a reference step, keyed on one axis or two."""
            def offset(x, y, k, other=None):
                pose = {first: k} if second is None else {first: k, second: other}
                nx, ny = move(x, y, pose)
                return nx - x, ny - y
            return offset
        side = layer.get("eye")
        if side is not None and layer["role"] not in SHUT:
            eye = self.eyes[side]
            low, high = sorted((eye["inner"], eye["outer"]))
            area = (low, eye["top"], high - low, eye["lid"] - eye["top"])
            if layer["role"] == "iris":
                made.append(grid(f"{name}_gaze", "gaze_x", area, (-3, -2.5, -2, -1.5, -1, 0, 1, 1.5, 2, 2.5, 3), step(
                    lambda x, y, p: self.gaze(eye, x, y, p), "gaze_x", "gaze_y"), (2, 2), second=("gaze_y", (-2, -1.5, -1, 0, 1, 1.5, 2))))
            else:
                blink = "blink_" + side.lower()
                if eye.get("fold"):
                    lines = eye["fold"]
                    count = len(lines["open"][0])
                    top = min(eye["top"], layer["box"][1])
                    low = max(max(lines["open"][2]) + max(max(line[2]) for key, line in lines.items() if key in SHUT), eye["lid"])
                    made.append(grid(f"{name}_fold", blink, (lines["x"], top, lines["step"] * (count - 1), low - top), (0, .15, .3, .45, .6, .75, .9, 1), step(
                        lambda x, y, p: self.fold(side, eye, x, y, p), blink, "joy"), (count, 32),
                        second=("joy", (0, 1)) if "joy" in lines else None))
                lower = (*area[:3], 4 / 3 * area[3])
                made.append(grid(f"{name}_look", "gaze_y", lower, (-2, -1.5, -1, 0, .5, 1, 1.5, 2), step(
                    lambda x, y, p: self.look(side, eye, x, y, p), "gaze_y", blink), (2, 32), second=(blink, (0, .35, .7, 1))))
                made.append(grid(f"{name}_slant", "slant", area, (0, .13, .27, .4), step(
                    lambda x, y, p: self.slant(eye, x, y, p), "slant"), (9, 24)))
                made.append(grid(f"{name}_lid", blink, area, BLINK_KEYS, step(
                    lambda x, y, p: self.lid(side, eye, x, y, p), blink, "lid"), (2, 32), second=("lid", (.5, .7, .85, 1))))
        side = layer.get("brow")
        if side is not None:
            brow = self.brows[side]
            low, high = sorted((brow["inner"], brow["outer"]))
            area = (low, layer["box"][1], high - low, layer["box"][3])
            keys = (-1.5, 0, 1.5)
            made.append(grid(f"{name}_lift", "brow_in", area, keys, step(
                lambda x, y, p: self.brow_lift(brow, x, y, p), "brow_in", "brow_out"), (2, 2), second=("brow_out", keys)))
            made.append(grid(f"{name}_shape", "brow_mid", area, keys, step(
                lambda x, y, p: self.brow_shape(brow, x, y, p), "brow_mid", "brow_knit"), (17, 2), second=("brow_knit", keys)))
        return made


def fades(layer: dict, eye: dict | None = None) -> tuple[str | None, list]:
    """Opacity axis and keys of an eye picture, whose eye is given, or of the blush."""
    if layer.get("blush"):
        return "blush", [(0, 0), (1, 1)]
    if layer.get("eye") is None:
        return None, []
    shut = layer["role"] in SHUT
    low, high = SWAP[bool(eye and eye.get("fold"))][0 if shut else 1]
    keys = [0, *(round(low + (high - low) * i / 6, 4) for i in range(7)), 1]
    return "blink_" + layer["eye"].lower(), [
        (k, round(smooth(low, high, k) if shut else 1 - smooth(low, high, k), 4)) for k in keys]


def glow(width: int, height: int, paint: dict) -> bytes:
    """A soft round patch of one colour, straight RGBA8."""
    red, green, blue = paint["color"]
    out = bytearray(bytes((red, green, blue, 0)) * (width * height))
    for y in range(height):
        v = (2 * y + 1) / height - 1
        for x in range(width):
            u = (2 * x + 1) / width - 1
            out[4 * (y * width + x) + 3] = round(255 * paint["opacity"] * (1 - smooth(0, 1, math.hypot(u, v))))
    return bytes(out)


def _stroke_top(lash, opening: list) -> float | None:
    """Upper edge of the solid lash line over the middle of the eye: the line itself, not single hairs above it.

    lash is the picture as (width, height, RGBA) with its left and top edge, opening the box of the white below it.
    """
    (width, height, rgba), left, top = lash
    x, y, w = round(opening[0]), round(opening[1]), opening[2]
    tops = []
    for column in range(max(0, round(x + .2 * w) - left), min(width, round(x + .8 * w) - left)):
        alpha = rgba[4 * column + 3::4 * width]
        # The line may end a little above the highest point of the opening or reach into it.
        start = next((r for r in range(max(0, y - top - 6), min(height, y - top + 40)) if alpha[r] > 128), None)
        if start is None:
            continue
        while start and (alpha[start - 1] > 128 or start > 1 and alpha[start - 2] > 128):
            start -= 1
        tops.append(top + start)
    return sorted(tops)[len(tops) // 10] if tops else None


def _smoothed(points: list, at: list) -> list[float] | None:
    """A smooth curve through (x, y, weight), read at the given x. Single lashes that stick out do not pull it."""
    if len(points) < 12:
        return None
    low, high = min(p[0] for p in points), max(p[0] for p in points)
    scaled = [(2 * (x - low) / (high - low) - 1, y, w) for x, y, w in points]
    size, trust, factors = 5, [1.0] * len(points), []
    for _ in range(8):
        rows = [[1e-6 * (i == j) for j in range(size)] + [0.0] for i in range(size)]
        for (u, y, w), t in zip(scaled, trust):
            powers = [u ** i for i in range(size)]
            for i in range(size):
                for j in range(size):
                    rows[i][j] += w * t * powers[i] * powers[j]
                rows[i][size] += w * t * powers[i] * y
        for i in range(size):
            pivot = max(range(i, size), key=lambda j: abs(rows[j][i]))
            rows[i], rows[pivot] = rows[pivot], rows[i]
            for j in range(size):
                if j != i:
                    gain = rows[j][i] / rows[i][i]
                    rows[j] = [a - gain * b for a, b in zip(rows[j], rows[i])]
        factors = [rows[i][size] / rows[i][i] for i in range(size)]
        off = [abs(y - sum(f * u ** i for i, f in enumerate(factors))) for u, y, _ in scaled]
        spread = max(.75, 2 * sorted(off)[len(off) // 2])
        trust = [1 / (1 + (v / spread) ** 2) for v in off]
    return [sum(f * u ** i for i, f in enumerate(factors))
            for u in (_clamp(2 * (x - low) / (high - low) - 1, -1, 1) for x in at)]


def _band(picture, ink, above=None) -> list:
    """(x, top, bottom) of the thickest dark run of every column that has one, in canvas pixels."""
    (width, height, rgba), left, top = picture
    made = []
    for column in range(width):
        best, start = (0, 0), None
        until = height if above is None else min(height, max(0, math.ceil(above(left + column) - top)))
        for row in range(until + 1):
            dark = row < until and ink(rgba, 4 * (row * width + column))
            if dark and start is None:
                start = row
            elif not dark and start is not None:
                best, start = max(best, (row - start, start)), None
        if best[0] > 1:
            made.append((left + column + .5, top + best[1], top + sum(best)))
    return made


def _fold(pictures: dict) -> dict | None:
    """The lash line of the open eye and of the shut pictures, for Face.fold.

    pictures holds white, lash, closed and maybe joy as (width, height, RGBA) with the left and top edge. Every line
    is a top edge, a bottom edge and, for the open eye, the lower lid, for a shut one how far below the lid still moves.
    """
    def light(rgba, i):
        return .3 * rgba[i] + .59 * rgba[i + 1] + .11 * rgba[i + 2]
    (width, height, rgba), left, top = pictures["white"]
    lids = {}
    for column in range(width):
        solid = [row for row in range(height) if rgba[4 * (row * width + column) + 3] > 128]
        if solid:
            lids[left + column] = top + solid[0], top + solid[-1] + 1
    if len(lids) < 12:
        return None
    first, last = min(lids), max(lids)

    def middle(x):
        high, low = lids.get(min(last, max(first, round(x))), (top, top + height))
        return .45 * high + .55 * low
    lines = {"open": _band(pictures["lash"], lambda p, i: p[i + 3] > 160, middle)}
    for name in SHUT:
        if name in pictures:
            data = pictures[name][0][2]
            skin = sorted(light(data, i) for i in range(0, len(data), 28) if data[i + 3] > 250)
            if len(skin) < 50:
                continue
            cut = .5 * (skin[len(skin) // 2] + skin[len(skin) // 100])
            lines[name] = _band(pictures[name], lambda p, i: p[i + 3] > 250 and light(p, i) < cut)
    if "closed" not in lines or any(len(line) < .5 * len(lids) for line in lines.values()):
        return None
    start, end = lines["open"][0][0], lines["open"][-1][0]
    at = [start + (end - start) * i / (FOLD - 1) for i in range(FOLD)]
    made = {"x": round(start, 3), "step": round((end - start) / (FOLD - 1), 4)}
    for name, line in lines.items():
        # Thick runs are the line itself, thin ones the lashes beyond its ends.
        edges = [_smoothed([(p[0], p[k], min(8, p[2] - p[1])) for p in line], at) for k in (1, 2)]
        if None in edges:
            return None
        middles = [((a + b) / 2, max(1.0, (b - a) / 2)) for a, b in zip(*edges)]
        made[name] = [[m - h for m, h in middles], [m + h for m, h in middles]]
    under = []
    for x, low in zip(at, made["open"][1]):
        near = [lids[c][1] for c in range(round(x - made["step"]), round(x + made["step"]) + 1) if c in lids]
        under.append(max([low + 1, *near]))
    made["open"].append(under)
    for name in SHUT:
        if name in made:
            # Far enough that the skin below is never turned over.
            made[name].append([max(.3 * (last - first), 2 * abs(b - lid)) for b, lid in zip(made[name][1], under)])
    return {key: value if key in ("x", "step") else [[round(v, 2) for v in line] for line in value]
            for key, value in made.items()}


def describe(stats: dict, box: dict[str, list], canvas, *, near: int, hang: dict, neck, a: float, read=None):
    """The face section, fields to add to layers and the painted layers, from the measured face.

    near is the index of the eye on the side of the visible ear and a half the width of the head. read gives the
    picture of a layer as (width, height, RGBA); with it the lids make room for a thick lash line.
    """
    eyes, unit = stats["eyes"], stats["eyes"][0]["r"] / 30
    face, fields, painted = {"eyes": {}, "brows": {}, "brow": 16 * unit}, {}, []

    def far(index, across, up, down):
        """How far the iris goes to the left, right, up and down: to the corners of the eye, and up and down only
        while the lids, raised or not, leave the middle of the pupil to be seen."""
        eye, name = eyes[index], "white" + SIDES[index]
        (x, y, w, h), r = box[name], eye["r"]

        def edge(left):
            """How near the middle of the iris comes to a corner. One that runs to a point takes some of the iris in as
            long as the pupil is seen beside the lashes; at a blunt end it would look cut off."""
            if not read:
                return .85 * r
            width, height, rgba = read(name)
            columns = range(width) if left else range(width - 1, -1, -1)
            shown = rgba[3::4]
            blunt = sum(a > 128 for a in shown[columns[min(5, width - 1)]::width]) / height
            lash, (lx, ly) = read("lash" + SIDES[index]) if "lash" + SIDES[index] in box else None, (
                round(p - q) for p, q in zip((x, y), box.get("lash" + SIDES[index], (x, y))))

            def opening(column):
                rows = [row for row in range(height) if shown[row * width + column] > 128]
                if lash and 0 <= column + lx < lash[0]:
                    rows = [row for row in rows if not 0 <= row + ly < lash[1]
                            or lash[2][4 * ((row + ly) * lash[0] + column + lx) + 3] < 128]
                return len(rows)
            clear = next((i for i, column in enumerate(columns) if i > 1.2 * r or opening(column) >= .5 * r), 0)
            return max(r * _mix(*HELD, smooth(.15, .5, blunt)), clear + .2 * r)
        room = eye["cy"] - .15 * r - (y - RAISE * h), y + h - eye["cy"] - .15 * r
        return [round(v, 3) for v in (
            min(-across, max(-ASIDE * across, x - eye["cx"] + edge(True))),
            max(across, min(ASIDE * across, x + w - eye["cx"] - edge(False))),
            -max(up, min(FAR * up, room[0])), max(down, min(FAR * down, room[1])))]

    for index, side in ((near, SIDES[near]), (1 - near, SIDES[1 - near])):
        eye, r = eyes[index], eyes[index]["r"]
        if "white" + side in box:
            x, _, w, _ = box["white" + side]
            tops = [box[name + side][1] for name in ("lash", "white") if name + side in box]
            reach = 14 * r / 33 * (1 if index == near else .85)
            high = r * eye.get("tall", 1)
            lid, top, whole = eye["cy"] + .72 * high, min(tops), 2.5 * high
            stroke = None
            if read and "lash" + side in box:
                stroke = _stroke_top((read("lash" + side), *map(round, box["lash" + side][:2])), box["white" + side])
            if stroke is not None:
                # What comes down with its thickness kept is RIGID of the height, so the whole line has to fit in.
                top, whole = min(top, math.floor(lid - (lid - stroke + 2) / RIGID)), max(whole, lid - stroke + 2)
            face["eyes"][side] = {
                "lid": round(lid, 3), "top": top, "reach": whole,
                "inner": x + w if side == "L" else x, "outer": x if side == "L" else x + w,
                "gaze": [round(v, 3) for v in (reach, 7.5 * r / 33, 12 * r / 33)],
                "far": far(index, reach, 7.5 * r / 33, 12 * r / 33)}
            if read and all(name + side in box for name in ("lash", "closed")):
                fold = _fold({name: (read(name + side), *map(round, box[name + side][:2]))
                              for name in ("white", "lash", *SHUT) if name + side in box})
                if fold:
                    face["eyes"][side]["fold"] = fold
            for role in ROLES:
                if role + side in box:
                    fields[role + side] = {"eye": side, "role": role}
            if "face" in box:
                # On the cheek below the eye. The small eyes of a lifelike face lie farther from it than
                # their own size tells, and a larger glow is fainter.
                _, y0, _, y1 = stats["mouth"]
                size = max(r, .3 / 1.95 * ((y0 + y1) / 2 - eye["cy"]))
                wide, high = (3.6 if side == "R" else 4.6) * size, 2.7 * size
                left, top = eye["cx"] + (.35 if side == "R" else -.35) * size - wide / 2, eye["cy"] + 1.95 * size - high / 2
                painted.append({"id": "blush" + side, "kind": "head", "blush": True, "mask": {"layer": "face", "cut": .5},
                                "box": [round(left), round(top), round(wide), round(high)],
                                "paint": {"shape": "glow", "color": [222, 98, 84], "opacity": round(.42 * r / size, 3)}})
        if "brow" + side in box:
            x, _, w, _ = box["brow" + side]
            face["brows"][side] = {"inner": x + w if side == "L" else x, "outer": x if side == "L" else x + w}
            fields["brow" + side] = {"brow": side}
    closed = stats["mouths"]["M"]
    face["smile"] = round(.1 * (closed[2] - closed[0]), 3)
    scale = a / 255
    face["breath"] = {"move": round(1.6 * scale, 3), "line": [neck[0], neck[1] + 250 * scale], "end": canvas[1]}
    face["sway"] = [round(30 * scale, 3), round(14 * scale, 3)]
    face["wind"] = [round(9 * scale, 3), round(2.5 * scale, 3), round(.006 / scale, 6), round(.004 / scale, 6)]
    for name, (_, length) in hang.items():
        if name in box:
            fields[name] = {"swing": .5 if name == "fly" else
                            round(min(1.0, length / (520 * scale)), 4) if name in ("back", "nape") else 1}
    return face, fields, painted


def shapes(stats: dict, there) -> dict:
    """The mouth shapes this figure can make: picture and mouth box as offsets from the closed mouth.

    full is the box of the shape said fully and low the one it starts from: rounded lips stay narrow however
    little they open, every other shape opens from the closed mouth.
    """
    drawn, closed = stats["mouths"], stats["mouths"]["M"]
    result = {"M": {"show": None, "full": [0, 0, 0, 0], "low": [0, 0, 0, 0]}}
    for name, choices in SHAPES.items():
        found = next((c for c in choices if c[0] in there), None)
        if not found:
            continue
        picture, opening, width = found
        goal = drawn[picture]

        def box(high, wide=width, goal=goal, share=1 if picture == "O" else opening):
            made = [closed[i] + (goal[i] - closed[i]) * share for i in range(4)]
            made[3] = made[1] + (made[3] - made[1]) * high
            middle, half = (made[0] + made[2]) / 2, (made[2] - made[0]) / 2 * wide
            made[0], made[2] = middle - half, middle + half
            return [round(made[i] - closed[i], 3) for i in range(4)]
        full = box(.55 + .45 * opening if picture == "O" else 1)
        result[name] = {"show": picture.lower(), "full": full, "low": box(.55) if picture == "O" else [0, 0, 0, 0]}
    return result
