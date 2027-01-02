"""Drawing engine. A drawing is a list of small actions (dicts) that every computer replays identically."""
import math, random
from functools import lru_cache
import numpy as np
import pygame as pg

CW, CH = 1200, 822
MAX_LAYERS = 5
FREEHAND = ("pencil", "brush", "marker", "spray", "calli", "high", "eraser")
SHAPES = ("line", "curve", "rect", "ell", "poly", "star")
STAMPS = ("circle", "square", "triangle", "diamond", "star5", "arrow", "heart", "cloud", "flower", "sun", "moon", "drop")
OPS = ("stroke", "shape", "stamp", "text", "fill", "rep", "grad", "sel", "recolor", "del", "move",
       "ladd", "ldel", "lup", "lop", "lvis", "wipe")
SYMS = ("none", "v", "h", "4", "6")
WHITE = (255, 255, 255)


# ---------------------------------------------------------------- validation (actions arrive from the network)
def _num(v, lo=-5000, hi=5000):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and lo <= v <= hi


def _col(c):
    return isinstance(c, list) and len(c) == 3 and all(isinstance(v, int) and 0 <= v <= 255 for v in c)


def _pts(p, n=20000):
    return isinstance(p, list) and len(p) <= n and all(isinstance(q, list) and len(q) == 2 and _num(q[0]) and _num(q[1]) for q in p)


def valid(o, text_ok=True):
    """True when an action is well formed and safe to draw."""
    if not isinstance(o, dict) or o.get("t") not in OPS:
        return False
    if o["t"] == "text" and not text_ok:
        return False
    limits = {"s": (1, 200), "a": (0, 255), "x": (-5000, 5000), "y": (-5000, 5000), "dx": (-5000, 5000), "dy": (-5000, 5000),
              "tol": (0, 100), "l": (0, 10000), "seed": (0, 2**31), "fill": (0, 2), "v": (0, 255), "d": (-1, 1)}
    for k, v in o.items():
        if k in limits and not _num(v, *limits[k]):
            return False
        if k in ("c", "c2") and not _col(v):
            return False
        if k == "pts" and not _pts(v):
            return False
        if k == "str" and not (isinstance(v, str) and len(v) <= 80):
            return False
    t = o["t"]
    need = {"stroke": ("tool", "pts", "c", "s", "a"), "shape": ("kind", "pts", "c", "c2", "s", "a", "fill"),
            "stamp": ("kind", "x", "y", "s", "c", "a"), "text": ("str", "x", "y", "s", "c"), "fill": ("x", "y", "c", "tol", "a"),
            "rep": ("x", "y", "c", "tol"), "grad": ("pts", "c", "c2"), "sel": ("kind",), "recolor": ("c",),
            "move": ("dx", "dy"), "lup": ("d",), "lop": ("v",)}.get(t, ())
    if any(k not in o for k in need):
        return False
    if t == "stroke":
        return o["tool"] in FREEHAND and len(o["pts"]) > 0
    if t == "shape":
        return o["kind"] in SHAPES and 2 <= len(o["pts"]) <= 200
    if t == "stamp":
        return o["kind"] in STAMPS
    if t == "grad":
        return len(o["pts"]) == 2
    if t == "sel":
        k = o["kind"]
        if k in ("rect", "lasso"):
            return "pts" in o and len(o["pts"]) >= 2
        if k in ("wand", "color"):
            return all(q in o for q in ("x", "y", "tol"))
        return k in ("none", "invert", "all")
    return True


# ---------------------------------------------------------------- helpers
def new_surface(c=(255, 255, 255, 0)):
    s = pg.Surface((CW, CH), pg.SRCALPHA, 32)
    s.fill(c)
    return s


def _to_surface(cov, c):
    """Alpha coverage array (0..1) -> surface of one colour."""
    s = pg.Surface(cov.shape, pg.SRCALPHA, 32)
    s.fill((*c, 0))
    a = pg.surfarray.pixels_alpha(s)
    a[...] = np.clip(cov * 255 + .5, 0, 255).astype(np.uint8)
    del a
    return s


@lru_cache(1200)
def _tip(tool, size, fx, fy, c):
    r = size / 2
    n = int(math.ceil(r)) + 2
    g = np.arange(-n, n + 1, dtype=np.float32)
    x, y = np.meshgrid(g - fx / 4, g - fy / 4, indexing="ij")
    if tool == "calli":
        u, v = (x + y) * .7071, (x - y) * .7071
        d = np.sqrt((u * 4.5) ** 2 + v ** 2)
        cov = np.clip((r + .5 - d) / 2.2, 0, 1)
    elif tool == "high":
        cov = np.clip(r * .32 + .5 - np.abs(x), 0, 1) * np.clip(r + .5 - np.abs(y), 0, 1)
    elif tool == "brush":
        cov = np.clip((r + .5 - np.hypot(x, y)) / max(1, r * .28), 0, 1)
    else:
        cov = np.clip(r + .5 - np.hypot(x, y), 0, 1)
    return _to_surface(cov, c)


_grain = None


def grain():
    global _grain
    if _grain is None:
        rng = np.random.RandomState(7)
        n = rng.rand(CW, CH).astype(np.float32)
        n = (n + np.roll(n, 1, 0) + np.roll(n, 1, 1)) / 3
        _grain = _to_surface(np.clip(.35 + n * 1.05, 0, 1), WHITE)
    return _grain


def mirror(x, y, sym):
    """Every place a point is repeated for the chosen symmetry."""
    if sym == "v":
        return [(x, y), (CW - x, y)]
    if sym == "h":
        return [(x, y), (x, CH - y)]
    if sym == "4":
        return [(x, y), (CW - x, y), (x, CH - y), (CW - x, CH - y)]
    if sym == "6":
        dx, dy = x - CW / 2, y - CH / 2
        return [(CW / 2 + dx * math.cos(k * math.pi / 3) - dy * math.sin(k * math.pi / 3),
                 CH / 2 + dx * math.sin(k * math.pi / 3) + dy * math.cos(k * math.pi / 3)) for k in range(6)]
    return [(x, y)]


class Ink:
    """Paint being laid down. Grows point by point, so a live stroke and its replay give the same pixels."""

    def __init__(self, tool, size, c, sym="none", seed=0, pts=None):
        """pts: all the points it will go through, if they are known. Then only that piece of the canvas is needed, which is much faster."""
        self.tool, self.size, self.c, self.sym = tool, max(1, float(size)), tuple(c), sym
        q = pg.Rect(0, 0, CW, CH)
        if pts and sym == "none":
            m = self.size / 2 + 5
            x0, y0 = min(p[0] for p in pts) - m, min(p[1] for p in pts) - m
            q = pg.Rect(math.floor(x0), math.floor(y0), math.ceil(max(p[0] for p in pts) + m - x0) + 1, math.ceil(max(p[1] for p in pts) + m - y0) + 1).clip(q)
        self.area = q if q.w and q.h else pg.Rect(0, 0, 1, 1)
        self.buf = pg.Surface(self.area.size, pg.SRCALPHA, 32)
        self.buf.fill((*self.c, 0))
        self.box = None
        self.last = None
        self.rest = 0.0
        self.rng = random.Random(seed)

    def _grow(self, r):
        """r: what changed on the piece of canvas."""
        r = r.move(self.area.topleft)
        self.box = r if self.box is None else self.box.union(r)

    def dab(self, x, y, tool=None, size=None):
        tool = tool or self.tool
        size = size or self.size
        x, y = round(x * 4), round(y * 4)
        t = _tip(tool, size, x % 4, y % 4, self.c)
        n = t.get_width() // 2
        self._grow(self.buf.blit(t, (x // 4 - n - self.area.x, y // 4 - n - self.area.y), special_flags=pg.BLEND_RGBA_MAX))

    def _dabs(self, p):
        """Many dabs at once. p: numbers (n, 2)"""
        if self.sym != "none":
            p = np.array([q for x, y in p.tolist() for q in mirror(x, y, self.sym)])
        q = np.rint(p * 4).astype(np.int64)
        f, at = (q & 3) @ (4, 1), q >> 2
        tips = {i: _tip(self.tool, self.size, i >> 2, i & 3, self.c) for i in np.unique(f).tolist()}
        w = next(iter(tips.values())).get_width()
        at = at - w // 2 - self.area.topleft
        self.buf.blits([(tips[i], xy, None, pg.BLEND_RGBA_MAX) for i, xy in zip(f.tolist(), map(tuple, at.tolist()))], False)
        x, y = at.min(0).tolist()
        X, Y = at.max(0).tolist()
        self._grow(pg.Rect(x, y, X - x + w, Y - y + w).clip(self.buf.get_rect()))

    def _mist(self, x, y):
        for _ in range(int(3 + self.size * .22)):
            a, r = self.rng.random() * math.tau, self.size / 2 * math.sqrt(self.rng.random())
            d = 1.6 + self.rng.random() * 1.4
            for mx, my in mirror(x + r * math.cos(a), y + r * math.sin(a), self.sym):
                self.dab(mx, my, "marker", round(d, 1))

    def extend(self, pts):
        """Dabs at the same distance from each other, all along the way."""
        if not len(pts):
            return
        step = max(1.0, self.size * (.18 if self.tool == "spray" else .09))
        p = np.array(([] if self.last is None else [self.last]) + [tuple(q) for q in pts], np.float64)
        d = p[1:] - p[:-1]
        far = np.concatenate([[0], np.cumsum(np.sqrt(d[:, 0] * d[:, 0] + d[:, 1] * d[:, 1]))])
        n = int((far[-1] + self.rest) // step)
        s = step * np.arange(1, n + 1) - self.rest
        i = np.clip(np.searchsorted(far, s) - 1, 0, max(0, len(d) - 1))
        out = p[i] + d[i] * ((s - far[i]) / (far[i + 1] - far[i]))[:, None] if n else p[:0]
        if self.last is None:
            out = np.concatenate([p[:1], out])
        self.rest = far[-1] + self.rest - n * step
        self.last = tuple(pts[-1])
        if self.tool == "spray":
            for x, y in out.tolist():
                self._mist(x, y)
        elif len(out):
            self._dabs(out)

    def polygon(self, pts):
        for i in range(len(mirror(0, 0, self.sym))):
            q = [mirror(x, y, self.sym)[i] for x, y in pts]
            if len(q) > 2:
                self._grow(pg.draw.polygon(self.buf, (*self.c, 255), [(x - self.area.x, y - self.area.y) for x, y in q]))


def dilate(m, n=1):
    for _ in range(n):
        o = m.copy()
        o[1:] |= m[:-1]
        o[:-1] |= m[1:]
        m = o.copy()
        m[:, 1:] |= o[:, :-1]
        m[:, :-1] |= o[:, 1:]
    return m


def flood(m, x, y):
    """The connected part of mask m that contains (x, y)."""
    if hasattr(pg.draw, "flood_fill"):
        s = pg.Surface(m.shape, 0, 32)
        a = pg.surfarray.pixels2d(s)
        a[...] = m
        del a
        pg.draw.flood_fill(s, (0, 0, 255), (x, y))
        return (pg.surfarray.array2d(s) & 255) == 255
    s = _to_surface(m.astype(np.float32), WHITE)
    c = pg.mask.from_surface(s).connected_component((x, y))
    return pg.surfarray.array_alpha(c.to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0))) > 0


# ---------------------------------------------------------------- shapes
def shape_path(kind, p):
    """Points of a shape, and whether it is closed."""
    if kind == "line":
        return p[:2], False
    if kind == "curve":
        a, b = p[0], p[1]
        c = p[2] if len(p) > 2 else ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        c = (2 * c[0] - (a[0] + b[0]) / 2, 2 * c[1] - (a[1] + b[1]) / 2)
        return [((1 - t) ** 2 * a[0] + 2 * t * (1 - t) * c[0] + t * t * b[0],
                 (1 - t) ** 2 * a[1] + 2 * t * (1 - t) * c[1] + t * t * b[1]) for t in [i / 48 for i in range(49)]], False
    if kind == "poly":
        return p, True
    (x0, y0), (x1, y1) = p[0], p[1]
    if kind == "rect":
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], True
    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, abs(x1 - x0) / 2, abs(y1 - y0) / 2
    if kind == "ell":
        return [(cx + rx * math.cos(i * math.tau / 96), cy + ry * math.sin(i * math.tau / 96)) for i in range(96)], True
    return [(cx + rx * (1 if i % 2 == 0 else .42) * math.sin(i * math.pi / 5),
             cy - ry * (1 if i % 2 == 0 else .42) * math.cos(i * math.pi / 5)) for i in range(10)], True


def stamp_parts(kind):
    """Discs (x, y, r) and polygons in a -1..1 box."""
    basic = {"square": [(-.86, -.86), (.86, -.86), (.86, .86), (-.86, .86)], "triangle": [(0, -.95), (1, .8), (-1, .8)],
             "diamond": [(0, -1), (.75, 0), (0, 1), (-.75, 0)],
             "star5": [((1 if i % 2 == 0 else .42) * math.sin(i * math.pi / 5), .05 - (1 if i % 2 == 0 else .42) * math.cos(i * math.pi / 5)) for i in range(10)],
             "arrow": [(-1, -.3), (.1, -.3), (.1, -.8), (1, 0), (.1, .8), (.1, .3), (-1, .3)]}
    if kind in basic:
        return [], [basic[kind]]
    if kind == "circle":
        return [(0, 0, .95)], []
    if kind == "heart":
        return [], [[(math.sin(t) ** 3, -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)) / 16)
                     for t in [i * math.tau / 60 for i in range(60)]]]
    if kind == "cloud":
        return [(-.55, .15, .4), (.55, .15, .4), (-.12, -.15, .5), (.3, -.05, .42)], [[(-.55, .1), (.55, .1), (.55, .55), (-.55, .55)]]
    if kind == "flower":
        return [(.6 * math.cos(i * math.tau / 6), .6 * math.sin(i * math.tau / 6), .36) for i in range(6)], []
    if kind == "sun":
        return [(0, 0, .52)], [[(.62 * math.cos(a - .17), .62 * math.sin(a - .17)), (math.cos(a), math.sin(a)),
                                (.62 * math.cos(a + .17), .62 * math.sin(a + .17))] for a in [i * math.tau / 10 for i in range(10)]]
    if kind == "moon":
        out = [(math.cos(a), math.sin(a)) for a in [math.radians(50 + i * 4) for i in range(66)]]
        inn = [(.38 + .82 * math.cos(a), .82 * math.sin(a)) for a in [math.radians(290 - i * 4) for i in range(56)]]
        return [], [[(x * .95, y * .95) for x, y in out + inn]]
    return [(0, .35, .6)], [[(-.56, .15), (0, -.98), (.56, .15)]]


class Layer:
    def __init__(self, i, surf, vis=True, op=255):
        self.id, self.surf, self.vis, self.op = i, surf, vis, op

    def copy(self):
        return Layer(self.id, self.surf.copy(), self.vis, self.op)


class Doc:
    """A drawing: layers, the current selection and the history of actions."""
    SNAP = 12
    snapping = True              # off for finished drawings, which nobody will undo

    def __init__(self):
        self.ops, self.redo_ops, self.snaps = [], [], []
        self.version = 0
        self.ground = None       # what lies under the drawing: the work of somebody else, which neither undo nor "clear all" takes away
        self._blank()

    def _blank(self):
        self.layers = [l.copy() for l in self.ground[0]] if self.ground else [Layer(0, new_surface((255, 255, 255, 255)))]
        self.nid = self.ground[1] if self.ground else 1
        self.sel = None          # boolean array, or None when everything is selected
        self.selref = None       # colour the magic wand picked
        self._selsurf = None

    def settle(self):
        """All that is drawn so far becomes the ground."""
        self.ground = ([l.copy() for l in self.layers], self.nid)
        self.ops, self.redo_ops, self.snaps = [], [], []
        self.sel = self.selref = self._selsurf = None

    # -- history
    def push(self, op):
        self._run(op)
        self.ops.append(op)
        if self.snapping and len(self.ops) % self.SNAP == 0:
            self.snaps.append((len(self.ops), [l.copy() for l in self.layers], self.nid, self.sel, self.selref))
            self.snaps = self.snaps[-6:]

    def undo(self):
        if not self.ops:
            return None
        op = self.ops.pop()
        n = len(self.ops)
        self.snaps = [s for s in self.snaps if s[0] <= n]
        self._blank()
        i = 0
        if self.snaps:
            i, ls, self.nid, self.sel, self.selref = self.snaps[-1]
            self.layers = [l.copy() for l in ls]
        for o in self.ops[i:]:
            self._run(o)
        self.version += 1
        return op

    def _run(self, op):
        try:
            self.apply(op)
        except (ValueError, KeyError, TypeError, IndexError, pg.error):
            pass                 # a broken action draws nothing instead of closing the game
        self.version += 1

    def layer(self, i):
        for l in self.layers:
            if l.id == i:
                return l
        return self.layers[0]

    # -- selection
    def selsurf(self):
        if self.sel is None:
            return None
        if self._selsurf is None or self._selsurf[0] is not self.sel:
            self._selsurf = (self.sel, _to_surface(self.sel.astype(np.float32), WHITE))
        return self._selsurf[1]

    def match(self, l, x, y, tol, everywhere):
        """Pixels like the one at (x, y): touching it, or anywhere on the layer."""
        x, y = min(max(int(x), 0), CW - 1), min(max(int(y), 0), CH - 1)
        rgb = pg.surfarray.pixels3d(l.surf)
        al = pg.surfarray.pixels_alpha(l.surf)
        ref, ra = rgb[x, y].astype(np.int32), int(al[x, y])
        if ra < 8:
            m = al < 8
        else:
            d = rgb.astype(np.int32) - ref
            m = ((d * d).sum(2) <= (tol * 4.41 + .5) ** 2) & (al >= 8)
        del rgb, al
        return (m if everywhere else flood(m, x, y)), (*[int(v) for v in ref], ra)

    def _tint(self, l, m, ref, new, a=255, clip=None):
        """Turn the pixels in m from colour ref into new, following the soft edges so no halo is left."""
        if not m.any():
            return
        xs, ys = np.where(m.any(1))[0], np.where(m.any(0))[0]
        sl = (slice(max(0, xs[0] - 4), xs[-1] + 5), slice(max(0, ys[0] - 4), ys[-1] + 5))
        m = m[sl]
        rgb, al = pg.surfarray.pixels3d(l.surf)[sl], pg.surfarray.pixels_alpha(l.surf)[sl]
        new = np.array(new, np.float32)
        old = rgb.astype(np.float32)
        zone = dilate(m, 2)
        if clip is not None:
            zone &= clip[sl] | m
        if ref[3] < 8:           # empty area: slide the paint under the see-through edge
            z = zone & (al < 255)
            k = (al.astype(np.float32) / 255)[..., None]
            under = a / 255 * (1 - k)
            na = k + under
            out = (old * k + new * under) / np.maximum(na, 1e-4)
            al[z] = np.clip(na[..., 0] * 255 + .5, 0, 255).astype(np.uint8)[z]
        else:
            z = zone
            r = np.array(ref[:3], np.float32)
            d = np.sqrt(((old - r) ** 2).sum(2))
            far = d.copy()
            for ax in (0, 1):
                f = far.copy()
                for s in (1, 2, 3):
                    for q in (s, -s):
                        far = np.maximum(far, np.roll(f, q, ax))
            t = np.where(far > 40, np.clip(1 - d / np.maximum(far, 1), 0, 1), 0)
            t[(d < 24) & ~m] = 0  # same colour across a thin line: not ours
            t[m] = 1
            out = old + (t * a / 255)[..., None] * (new - r)
        rgb[z] = np.clip(out + .5, 0, 255).astype(np.uint8)[z]
        del rgb, al

    # -- laying ink on a layer
    def lay(self, l, ink, a=255, erase=False, textured=False):
        if ink.box is None:
            return
        r = ink.box.clip(ink.area)
        if not r.w or not r.h:
            return
        base = l.id == 0
        t = ink.buf.subsurface(r.move(-ink.area.x, -ink.area.y)).copy()
        if erase:
            t.fill((*WHITE, 255) if base else (0, 0, 0, 255), special_flags=pg.BLEND_RGBA_MULT)
            if base:
                t.fill((255, 255, 255, 0), special_flags=pg.BLEND_RGBA_MAX)
        if a < 255:
            t.fill((255, 255, 255, int(a)), special_flags=pg.BLEND_RGBA_MULT)
        if textured:
            t.blit(grain(), (0, 0), r, special_flags=pg.BLEND_RGBA_MULT)
        s = self.selsurf()
        if s:
            t.blit(s, (0, 0), r, special_flags=pg.BLEND_RGBA_MULT)
        l.surf.blit(t, r.topleft, special_flags=pg.BLEND_RGBA_SUB if erase and not base else 0)

    def lay_stroke(self, l, ink, op):
        tool = op["tool"]
        self.lay(l, ink, op["a"] * (.42 if tool == "high" else 1), tool == "eraser", tool == "pencil")

    # -- every action
    def apply(self, o):
        t = o["t"]
        l = self.layer(o.get("l", 0))
        if t == "stroke":
            ink = Ink(o["tool"], o["s"], o["c"], o.get("sym", "none"), o.get("seed", 0), o["pts"])
            ink.extend(o["pts"])
            self.lay_stroke(l, ink, o)
        elif t == "shape":
            p, closed = shape_path(o["kind"], o["pts"])
            sym = o.get("sym", "none")
            f = o["fill"] if closed else 0
            if f:
                ink = Ink("marker", 2, o["c"] if f == 1 else o["c2"], sym, 0, p)
                ink.polygon(p)
                ink.extend(list(p) + [p[0]])
                self.lay(l, ink, o["a"])
            if f != 1:
                ink = Ink("marker", o["s"], o["c"], sym, 0, p)
                ink.extend(list(p) + ([p[0]] if closed else []))
                self.lay(l, ink, o["a"])
        elif t == "stamp":
            k = o["s"] * 1.5
            ink = Ink("marker", 2, o["c"])
            discs, polys = stamp_parts(o["kind"])
            for mx, my in mirror(o["x"], o["y"], o.get("sym", "none")):
                for x, y, r in discs:
                    ink.dab(mx + x * k, my + y * k, "marker", round(2 * r * k, 1))
                for q in polys:
                    q = [(mx + x * k, my + y * k) for x, y in q]
                    ink.polygon(q)
                    ink.last, ink.rest = None, 0
                    ink.extend(q + [q[0]])
            self.lay(l, ink, o["a"])
        elif t == "text":
            from .ui import font_file
            im = pg.font.Font(font_file("D"), int(max(10, o["s"] * 2))).render(o["str"], True, tuple(o["c"]))
            l.surf.blit(im, (o["x"], o["y"] - im.get_height() / 2))
        elif t in ("fill", "rep"):
            m, ref = self.match(l, o["x"], o["y"], o["tol"], t == "rep")
            if self.sel is not None:
                m &= self.sel
            self._tint(l, m, ref, o["c"], o.get("a", 255), self.sel)
        elif t == "grad":
            (x0, y0), (x1, y1) = o["pts"]
            dx, dy = x1 - x0, y1 - y0
            n = max(1, dx * dx + dy * dy)
            k = (np.arange(CW, dtype=np.float32)[:, None] - x0) * dx + (np.arange(CH, dtype=np.float32)[None] - y0) * dy
            k = np.clip(k / n, 0, 1)[..., None]
            g = pg.Surface((CW, CH), pg.SRCALPHA, 32)
            a = pg.surfarray.pixels3d(g)
            a[...] = (np.array(o["c"], np.float32) * (1 - k) + np.array(o["c2"], np.float32) * k + .5).astype(np.uint8)
            del a
            al = pg.surfarray.pixels_alpha(g)
            al[...] = 255 if self.sel is None else self.sel * np.uint8(255)
            del al
            l.surf.blit(g, (0, 0))
        elif t == "sel":
            self._select(o, l)
        elif t == "recolor":
            if self.sel is not None and self.selref:
                self._tint(l, self.sel, self.selref, o["c"])
                self.selref = (*o["c"], 255)
            else:
                s = new_surface((*o["c"], 255))
                if self.selsurf():
                    s.blit(self.selsurf(), (0, 0), special_flags=pg.BLEND_RGBA_MULT)
                l.surf.blit(s, (0, 0))
        elif t == "del":
            self._cut(l)
        elif t == "move":
            dx, dy = int(o["dx"]), int(o["dy"])
            part = l.surf.copy()
            if self.selsurf():
                part.blit(self.selsurf(), (0, 0), special_flags=pg.BLEND_RGBA_MULT)
            if not o.get("copy"):
                self._cut(l)
            l.surf.blit(part, (dx, dy))
            if self.sel is not None:
                n = np.zeros_like(self.sel)
                if abs(dx) < CW and abs(dy) < CH:
                    n[max(0, dx):CW + min(0, dx), max(0, dy):CH + min(0, dy)] = \
                        self.sel[max(0, -dx):CW - max(0, dx), max(0, -dy):CH - max(0, dy)]
                self.sel = n
        elif t == "ladd" and len(self.layers) < MAX_LAYERS:
            self.layers.append(Layer(self.nid, new_surface()))
            self.nid += 1
        elif t == "ldel" and l.id != 0:
            self.layers.remove(l)
        elif t == "lup" and l.id != 0:
            i = self.layers.index(l)
            j = min(max(1, i + int(o["d"])), len(self.layers) - 1)
            self.layers.insert(j, self.layers.pop(i))
        elif t == "lop":
            l.op = int(o["v"])
        elif t == "lvis":
            l.vis = not l.vis
        elif t == "wipe":
            self._blank()

    def _cut(self, l):
        if l.id == 0:
            s = new_surface((255, 255, 255, 255))
            if self.selsurf():
                s.blit(self.selsurf(), (0, 0), special_flags=pg.BLEND_RGBA_MULT)
            l.surf.blit(s, (0, 0))
        else:
            s = new_surface((0, 0, 0, 255))
            if self.selsurf():
                s.blit(self.selsurf(), (0, 0), special_flags=pg.BLEND_RGBA_MULT)
            l.surf.blit(s, (0, 0), special_flags=pg.BLEND_RGBA_SUB)

    def _select(self, o, l):
        k = o["kind"]
        ref = None
        if k == "none" or k == "all":
            self.sel = self.selref = None
            return
        if k == "invert":
            self.sel = np.zeros((CW, CH), bool) if self.sel is None else ~self.sel
            self.selref = None
        else:
            if k in ("wand", "color"):
                m, ref = self.match(l, o["x"], o["y"], o["tol"], k == "color")
            else:
                s = pg.Surface((CW, CH), pg.SRCALPHA, 32)
                p = o["pts"]
                if k == "rect":
                    (x0, y0), (x1, y1) = p[0], p[1]
                    pg.draw.rect(s, WHITE, (min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0)))
                elif len(p) > 2:
                    pg.draw.polygon(s, WHITE, p)
                m = pg.surfarray.array_alpha(s) > 0
            how = o.get("how")
            if self.sel is not None and how == "add":
                m = m | self.sel
                ref = ref or self.selref
            elif self.sel is not None and how == "sub":
                m = self.sel & ~m
                ref = self.selref
            self.sel, self.selref = m, ref
        if not self.sel.any():
            self.sel = self.selref = None

    # -- output
    def flat(self, preview=None):
        """All visible layers together. preview = (layer id, function that paints on a copy of it)."""
        out = pg.Surface((CW, CH), 0, 32)
        out.fill(WHITE)
        for l in self.layers:
            if not l.vis:
                continue
            s = l.surf
            if preview and preview[0] == l.id:
                c = l.copy()
                preview[1](c)
                s = c.surf
            if l.op < 255:
                s = s.copy()
                s.fill((255, 255, 255, l.op), special_flags=pg.BLEND_RGBA_MULT)
            out.blit(s, (0, 0))
        return out
