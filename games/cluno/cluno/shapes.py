"""The simplest shapes: lists of points in design units. Pure maths."""
import math


def line(*v):
    out = []
    for i in range(len(v) - 1):
        (a, b), (c, d) = v[i], v[i + 1]
        n = max(1, round(math.hypot(c - a, d - b) / 9))
        out += [(a + (c - a) * k / n, b + (d - b) * k / n) for k in range(1 if i else 0, n + 1)]
    return out


def curve(*v):
    out = []
    for i in range(len(v) - 1):
        p0, p1, p2 = v[max(i - 1, 0)], v[i], v[i + 1]
        p3 = v[min(i + 2, len(v) - 1)]
        for k in range(1 if i else 0, 9):
            t = k / 8
            out.append(tuple(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                                   + (3 * b - a - 3 * c + d) * t ** 3)
                             for a, b, c, d in zip(p0, p1, p2, p3)))
    return out


def oval(x, y, r, ry=None, a0=-1.5, a1=4.95):
    ry = r if ry is None else ry
    n = max(26, round(r / 3))
    return [(x + r * math.cos(a0 + (a1 - a0) * k / n), y + ry * math.sin(a0 + (a1 - a0) * k / n))
            for k in range(n + 1)]


def box(w, h, r=None):
    a, b = w / 2, h / 2
    r = min(9, w / 7, h / 4) if r is None else r
    return line((-a + r, -b), (a - r, -b), (a, -b + r), (a, b - r), (a - r, b), (-a + r, b),
                (-a, b - r), (-a, -b + r), (-a + r, -b), (-a + r + 4, -b))


def rounded(rx, ry, n):
    """Between an oval (n = 1) and a rectangle (n near 0)."""
    def f(v):
        return math.copysign(abs(v) ** n, v)
    return [(rx * f(math.cos(a)), ry * f(math.sin(a))) for a in (-1.5 + i * 6.45 / 44 for i in range(45))]
