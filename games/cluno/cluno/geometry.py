"""Filled shapes and thick lines as triangles, the only thing SDL can fill.
Pure maths: no SDL here. Every function returns a flat list x0, y0, x1, y1, ... with 3 points per triangle."""
import math
from bisect import bisect_left


def fill_triangles(pts):
    """Any closed shape, hollows and self-overlaps included (nonzero winding rule).

    The shape is cut into horizontal bands, one between each two neighbouring corner heights.
    Inside a band every edge is a straight line, so what lies between two edges is a trapezoid."""
    ys = sorted({y for _, y in pts})
    bands = [[] for _ in ys]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        if y0 == y1:
            continue
        turn = 1
        if y0 > y1:
            x0, y0, x1, y1, turn = x1, y1, x0, y0, -1
        slope = (x1 - x0) / (y1 - y0)
        for i in range(bisect_left(ys, y0), bisect_left(ys, y1)):
            a, b = x0 + (ys[i] - y0) * slope, x0 + (ys[i + 1] - y0) * slope
            bands[i].append((a + b, a, b, turn))
    out = []
    for i, edges in enumerate(bands):
        edges.sort()
        inside = 0
        for _, a, b, turn in edges:
            if not inside:
                left = a, b
            inside += turn
            if not inside:
                t, u = ys[i], ys[i + 1]
                out += (left[0], t, a, t, b, u, left[0], t, b, u, left[1], u)
    return out


def circle_triangles(x, y, r):
    n = 4 * max(2, min(10, round(math.sqrt(r) * .75) + 1))
    ring = [(x + r * math.cos(2 * math.pi * i / n), y + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
    out = []
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
        out += (x, y, ax, ay, bx, by)
    return out


def stroke_triangles(pts, width):
    """A thick line with round ends and round corners."""
    r, out, before = width / 2, [], None
    pts = [p for i, p in enumerate(pts) if not i or math.dist(p, pts[i - 1]) > .01]
    if not pts:
        return out
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        d = math.hypot(x1 - x0, y1 - y0)
        nx, ny = (y0 - y1) / d * r, (x1 - x0) / d * r
        out += (x0 + nx, y0 + ny, x1 + nx, y1 + ny, x1 - nx, y1 - ny,
                x0 + nx, y0 + ny, x1 - nx, y1 - ny, x0 - nx, y0 - ny)
        if before:
            px, py = before
            if px * nx + py * ny > .93 * r * r:         # nearly straight: a wedge fills the crack
                out += (x0 + px, y0 + py, x0 + nx, y0 + ny, x0 - nx, y0 - ny,
                        x0 + px, y0 + py, x0 - px, y0 - py, x0 - nx, y0 - ny)
            else:
                out += circle_triangles(x0, y0, r)
        before = nx, ny
    return out + circle_triangles(*pts[0], r) + circle_triangles(*pts[-1], r)
