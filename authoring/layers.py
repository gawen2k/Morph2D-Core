"""Mesh a separate RGBA8 layer, preserving transparent holes on a pixel grid."""

from .model import Part, Point


def layer(name: str, size: tuple[int, int], rgba: bytes, origin: Point,
          pivot: Point, *, contour=False, cuts_x=(), cuts_y=()):
    """Return a Part and its texture rows. Cuts are pixel boundaries in texture space."""
    width, height = size
    if not (1 <= width <= 2048 and 1 <= height <= 2048 and len(rgba) == 4 * width * height):
        raise ValueError("Invalid RGBA dimensions")
    xs, ys = {0, width}, {0, height}
    for cuts, axis, limit in ((cuts_x, xs, width), (cuts_y, ys, height)):
        for cut in cuts:
            if type(cut) is not int or not 0 < cut < limit:
                raise ValueError("Cut outside layer")
            axis.add(cut)

    def visible(x, y):
        return rgba[4 * (y * width + x) + 3] != 0

    # Every alpha transition lies on a grid line. The resulting cells are
    # homogeneous, and their shared vertex IDs prevent seams during editing.
    if contour:
        for y in range(height):
            for x in range(width):
                if x and visible(x, y) != visible(x-1, y):
                    xs.add(x)
                if y and visible(x, y) != visible(x, y-1):
                    ys.add(y)
    xs, ys = sorted(xs), sorted(ys)
    vertices, triangles, ids = [], [], {}

    def vertex(x, y):
        if (x, y) not in ids:
            if len(vertices) >= 65536:
                raise ValueError("Layer exceeds v1 vertex limit")
            ids[x, y] = len(vertices)
            vertices.append((origin[0]+x, origin[1]+y, x/width, y/height))
        return ids[x, y]

    for y, bottom in zip(ys, ys[1:]):
        for x, right in zip(xs, xs[1:]):
            if contour and not visible(x, y):
                continue
            if len(triangles) >= 65536:
                raise ValueError("Layer exceeds v1 triangle limit")
            a, b = vertex(x, y), vertex(right, y)
            c, d = vertex(right, bottom), vertex(x, bottom)
            triangles.extend([(a, b, c), (a, c, d)])
    if not triangles:
        raise ValueError("Empty contour")
    rows = [[rgba[i:i+4].hex() for i in range(offset, offset+4*width, 4)]
            for offset in range(0, len(rgba), 4*width)]
    return Part(name, name, vertices, triangles, [], pivot), rows
