"""Window style and widgets. Everything is laid out on a 1280 x 800 table and scaled to the real window."""
import base64, math, os
from functools import lru_cache
import pygame as pg
from common.profile import SIDE

W, H = 1280, 800
MAT, GRID, SHADE = (27, 92, 86), (45, 113, 106), (17, 66, 62)
INK, PAPER, CARD, LINE, MUT = (33, 36, 58), (255, 255, 255), (244, 246, 241), (205, 213, 206), (92, 102, 110)
YEL, COR, BLU, GRN, SKY = (255, 201, 60), (240, 84, 79), (52, 120, 220), (47, 158, 98), (120, 200, 255)
PEOPLE = [COR, YEL, GRN, BLU, (150, 95, 210), (255, 138, 61), (94, 200, 200), (240, 130, 180)]
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
FILES = {"D": "Fredoka.ttf", "N": "Nunito-Bold.ttf", "B": "Nunito-Black.ttf"}


def font_file(k):
    return os.path.join(HERE, FILES[k])


@lru_cache(200)
def _font(k, px):
    return pg.font.Font(font_file(k), px)


@lru_cache(1500)
def _words(t, k, px, c):
    return _font(k, px).render(t, True, c)


@lru_cache(700)
def _rr(w, h, r, c, b):
    """Rounded box with smooth corners."""
    k = 3
    s = pg.Surface((w * k, h * k), pg.SRCALPHA, 32)
    s.fill((*c, 0))
    pg.draw.rect(s, c, s.get_rect(), b * k, r * k)
    return pg.transform.smoothscale(s, (w, h))


def dark(c, k=.74):
    return tuple(int(v * k) for v in c)


def on(c):
    """Readable text colour on a background."""
    return INK if c[0] * .3 + c[1] * .59 + c[2] * .11 > 150 else PAPER


def _jump(v, at, step):
    """Where Ctrl with an arrow goes: the start of this or the last word, or of the next one."""
    if step < 0:
        while at and v[at - 1] == " ":
            at -= 1
        while at and v[at - 1] != " ":
            at -= 1
    else:
        at = _word_end(v, at)
        while at < len(v) and v[at] == " ":
            at += 1
    return at


def _word_end(v, at):
    while at < len(v) and v[at] != " ":
        at += 1
    return at


class UI:
    def __init__(self, scr):
        self.focus = self.active = self.enter = None
        self.m = (0, 0)
        self.down = self.up = self.held = self.rdown = self.twice = False
        self.wheel, self.keys, self.typed, self.events = 0, [], "", []
        self.hot = self.beam = False
        self.edit = None         # the field in use: where the cursor is, and where the selection began
        self.tip = None
        self.block = None        # area covered by a pop-up: widgets under it ignore the mouse
        self.resize(scr)

    def resize(self, scr):
        self.scr = scr
        w, h = scr.get_size()
        self.S = max(.4, min(w / W, h / H))
        self.ox, self.oy = (w - W * self.S) / 2, (h - H * self.S) / 2
        _rr.cache_clear()
        _words.cache_clear()
        _icon.cache_clear()
        self.bg = pg.Surface((w, h))
        self.bg.fill(MAT)
        s = self.S
        for i in range(-40, 120):
            big = i % 5 == 0
            x, y = int(self.ox + i * 20 * s), int(self.oy + i * 20 * s)
            pg.draw.line(self.bg, GRID, (x, 0), (x, h), 2 if big else 1)
            pg.draw.line(self.bg, GRID, (0, y), (w, y), 2 if big else 1)

    def v(self, p):
        return (p[0] - self.ox) / self.S, (p[1] - self.oy) / self.S

    def begin(self, events):
        self.events = events
        self.down = self.up = self.rdown = self.hot = self.beam = False
        self.wheel, self.keys, self.typed, self.enter, self.tip = 0, [], "", None, None
        self.m = self.v(pg.mouse.get_pos())
        for e in events:
            if e.type == pg.MOUSEBUTTONDOWN:
                self.m = self.v(e.pos)
                if e.button == 1:
                    self.down = self.held = True
                elif e.button == 3:
                    self.rdown = True
            elif e.type == pg.MOUSEBUTTONUP and e.button == 1:
                self.m = self.v(e.pos)
                self.up, self.held = True, False
            elif e.type == pg.MOUSEMOTION:
                self.m = self.v(e.pos)
            elif e.type == pg.MOUSEWHEEL:
                self.wheel += e.y
            elif e.type == pg.KEYDOWN:
                self.keys.append(e)
            elif e.type == pg.TEXTINPUT:
                self.typed += e.text
        self.clicked_field = False
        self.scr.blit(self.bg, (0, 0))

    def end(self):
        if self.down and not self.clicked_field:
            self.focus = None
        if self.up or not self.held:
            self.active = None
        if self.tip:
            t, x, y = self.tip
            w = self.width(t, 13) + 18
            x = min(x, W - w - 6)
            self.box(x, y, w, 26, INK, 7)
            self.text(t, x + 9, y + 13, 13, PAPER)
        cur = pg.SYSTEM_CURSOR_IBEAM if self.beam else pg.SYSTEM_CURSOR_HAND if self.hot else pg.SYSTEM_CURSOR_ARROW
        if getattr(self, "_cur", None) != cur:
            self._cur = cur
            try:
                pg.mouse.set_cursor(cur)
            except pg.error:
                pass

    # ------------------------------------------------------------ drawing
    def rect(self, x, y, w, h):
        s = self.S
        X, Y = round(self.ox + x * s), round(self.oy + y * s)
        return pg.Rect(X, Y, max(1, round(self.ox + (x + w) * s) - X), max(1, round(self.oy + (y + h) * s) - Y))

    def box(self, x, y, w, h, c, r=10, b=0):
        q = self.rect(x, y, w, h)
        if r == 0 and b == 0:
            self.scr.fill(c, q)
        else:
            self.scr.blit(_rr(q.w, q.h, round(r * self.S), tuple(c), max(1, round(b * self.S)) if b else 0), q)

    def card(self, x, y, w, h, c=CARD, r=12):
        self.box(x + 3, y + 4, w, h, SHADE, r)
        self.box(x, y, w, h, c, r)

    def width(self, t, size=15, k="N"):
        return _font(k, max(6, round(size * self.S))).size(t)[0] / self.S

    def text(self, t, x, y, size=15, c=INK, k="N", a="l", maxw=None):
        """Draws one line centred on y; shrinks it if it is wider than maxw. Returns its width."""
        t = str(t)
        if maxw:
            while size > 9 and self.width(t, size, k) > maxw:
                size -= 1
            while len(t) > 1 and self.width(t, size, k) > maxw:
                t = t[:-2] + "…"
        im = _words(t, k, max(6, round(size * self.S)), tuple(c))
        w = im.get_width()
        X = self.ox + x * self.S - (w / 2 if a == "c" else w if a == "r" else 0)
        self.scr.blit(im, (X, self.oy + y * self.S - im.get_height() / 2))
        return w / self.S

    def para(self, t, x, y, w, size=15, c=INK, k="N", a="l", lead=1.3, lines=6):
        """Wrapped text from the top y. Returns the y below it."""
        out, cur = [], ""
        for word in str(t).split():
            n = (cur + " " + word).strip()
            if cur and self.width(n, size, k) > w:
                out.append(cur)
                cur = word
            else:
                cur = n
        out.append(cur)
        for i, l in enumerate(out[:lines]):
            self.text(l, x + (w / 2 if a == "c" else 0), y + size * lead * (i + .5), size, c, k, a, w)
        return y + size * lead * min(len(out), lines)

    def disc(self, x, y, r, c, b=0):
        d = 2 * r
        self.box(x - r, y - r, d, d, c, r, b)

    def face(self, x, y, r, i, dim=False):
        c = PEOPLE[i % 8]
        q = self.rect(x - r, y - r, 2 * r, 2 * r)
        im = _face(q.w, (170, 178, 176) if dim else c)
        self.scr.blit(im, q)

    def photo(self, x, y, r, i, raw, dim=False):
        """A profile picture in a ring of the player's colour. raw: the dots as base64, see common/profile.py"""
        q = self.rect(x - r, y - r, 2 * r, 2 * r)
        self.scr.blit(_photo(q.w, (170, 178, 176) if dim else PEOPLE[i % 8], raw), q)

    def icon(self, n, x, y, w, c=INK):
        q = self.rect(x, y, w, w)
        self.scr.blit(_icon(n, q.w, tuple(c)), q)

    # ------------------------------------------------------------ widgets
    def over(self, x, y, w, h):
        if self.block and self._in(*self.block) and not getattr(self, "_popup", False):
            return False
        return self._in(x, y, w, h)

    def _in(self, x, y, w, h):
        return x <= self.m[0] < x + w and y <= self.m[1] < y + h

    def click(self, x, y, w, h):
        o = self.over(x, y, w, h)
        self.hot = self.hot or o
        return o and self.down

    def button(self, t, x, y, w, h, c=YEL, size=18, off=False, tc=None):
        o = not off and self.over(x, y, w, h)
        press = 3 if o and self.held else 0
        if off:
            self.box(x, y + 2, w, h, (222, 227, 222), 10)
            self.text(t, x + w / 2, y + 2 + h / 2, size, (150, 158, 156), "D", "c", w - 12)
            return False
        self.box(x, y + 4, w, h, dark(c), 10)
        self.box(x, y + press, w, h, tuple(min(255, v + 10) for v in c) if o else c, 10)
        self.text(t, x + w / 2, y + press + h / 2, size, tc or on(c), "D", "c", w - 12)
        self.hot = self.hot or o
        return o and self.down

    def slider(self, i, x, y, w, v, lo, hi):
        """Returns the new value."""
        if self.over(x - 8, y - 10, w + 16, 20):
            self.hot = True
            if self.down:
                self.active = i
        if self.active == i:
            v = lo + (hi - lo) * min(1, max(0, (self.m[0] - x) / w))
        f = (v - lo) / (hi - lo)
        self.box(x, y - 3, w, 6, LINE, 3)
        self.box(x, y - 3, max(6, w * f), 6, INK, 3)
        self.disc(x + w * f, y, 7, INK)
        return v

    def field(self, i, x, y, w, v, n=24, ph="", label=None, h=38, size=16, secret=False, digits=False):
        """Text box. self.enter == i when Enter was pressed in it."""
        if label:
            self.text(label, x, y - 12, 13, MUT)
        if self.click(x, y, w, h):
            self.focus, self.clicked_field = i, True
        f = self.focus == i
        inner = w - 26
        wide = lambda k: self.width("•" * k if secret else v[:k], size) if k else 0
        if f:
            d = self.edit
            if d is None or d["i"] != i or d["v"] != v:          # another field, or its text was changed from outside
                d = self.edit = dict(i=i, v=v, at=len(v), mark=len(v), off=0, last=pg.time.get_ticks(), click=(0, -9), drag=False)
            old = d["at"], v
            v = self._type(d, v, n, secret, digits)
            if self.over(x, y, w, h):
                self.beam = True
            if self.clicked_field and self.down or d["drag"]:
                X = self.m[0] - x - 12 + d["off"]
                at = min(range(len(v) + 1), key=lambda k: abs(wide(k) - X))
                now = pg.time.get_ticks()
                if not self.down:
                    d["at"] = at
                elif d["click"][1] == at and 0 < now - d["click"][0] < 400:       # twice: the whole word
                    d["mark"], d["at"], d["drag"] = (0 if secret else _jump(v, min(at + 1, len(v)), -1)), (len(v) if secret else _word_end(v, at)), False
                else:
                    d["at"], d["drag"] = at, True
                    if not pg.key.get_mods() & pg.KMOD_SHIFT:
                        d["mark"] = at
                    d["click"] = (now, at)
                d["drag"] = d["drag"] and self.held
            if old != (d["at"], v):
                d["last"] = pg.time.get_ticks()
            d["v"] = v
            c = wide(d["at"])
            d["off"] = max(0, min(max(c - inner, min(d["off"], c)), wide(len(v)) - inner))
        elif self.edit and self.edit["i"] == i:
            self.edit = None
        self.box(x, y, w, h, PAPER, 8)
        self.box(x, y, w, h, BLU if f else LINE, 8, 2)
        off = self.edit["off"] if f else 0
        clip = self.scr.get_clip()
        self.scr.set_clip(self.rect(x + 10, y + 2, w - 20, h - 4).clip(clip))
        if f and self.edit["at"] != self.edit["mark"]:
            a, b = (wide(k) for k in sorted((self.edit["at"], self.edit["mark"])))
            self.box(x + 12 - off + a, y + h * .18, b - a, h * .64, (178, 208, 250), 0)
        self.text(("•" * len(v) if secret else v) or ph, x + 12 - off, y + h / 2, size, INK if v else (128, 137, 140))
        if f and (pg.time.get_ticks() - self.edit["last"]) % 1000 < 550:
            self.box(x + 12 - off + wide(self.edit["at"]), y + h * .22, 2, h * .56, INK, 0)
        self.scr.set_clip(clip)
        return v

    def _type(self, d, v, n, secret, digits):
        """Keys and letters for the field in use, in the order they came. Returns the new text."""
        def put(s):
            nonlocal v
            a, b = sorted((d["at"], d["mark"]))
            if digits:
                s = "".join(c for c in s if c.isdigit())
            s = s[:max(0, n - len(v) + b - a)]
            v = v[:a] + s + v[b:]
            d["at"] = d["mark"] = a + len(s)

        def copy():
            a, b = sorted((d["at"], d["mark"]))
            if a == b or secret:
                return False
            try:
                pg.scrap.put_text(v[a:b])
                return True
            except pg.error:
                return False
        for e in self.events:
            if e.type == pg.TEXTINPUT:
                put(e.text)
            if e.type != pg.KEYDOWN:
                continue
            ctrl = e.mod & (pg.KMOD_CTRL | pg.KMOD_META) and not e.mod & pg.KMOD_ALT       # AltGr arrives as Ctrl and Alt
            shift = e.mod & pg.KMOD_SHIFT
            step = {pg.K_LEFT: -1, pg.K_BACKSPACE: -1, pg.K_RIGHT: 1, pg.K_DELETE: 1}.get(e.key)
            if e.key in (pg.K_RETURN, pg.K_KP_ENTER):
                self.enter = d["i"]
            elif step and (not e.key == pg.K_DELETE or not shift):
                to = (0 if step < 0 else len(v)) if ctrl and secret else _jump(v, d["at"], step) if ctrl else min(len(v), max(0, d["at"] + step))
                if e.key in (pg.K_BACKSPACE, pg.K_DELETE):
                    if d["at"] == d["mark"]:
                        d["mark"] = to
                    put("")
                elif shift:
                    d["at"] = to
                elif d["at"] != d["mark"] and not ctrl:
                    d["at"] = d["mark"] = (min if step < 0 else max)(d["at"], d["mark"])
                else:
                    d["at"] = d["mark"] = to
            elif e.key in (pg.K_HOME, pg.K_UP, pg.K_END, pg.K_DOWN):
                d["at"] = 0 if e.key in (pg.K_HOME, pg.K_UP) else len(v)
                if not shift:
                    d["mark"] = d["at"]
            elif ctrl and e.key == pg.K_a:
                d["mark"], d["at"] = 0, len(v)
            elif ctrl and e.key == pg.K_c:
                copy()
            elif ctrl and e.key == pg.K_x:
                if copy():
                    put("")
            elif ctrl and e.key == pg.K_v:
                try:
                    put(" ".join((pg.scrap.get_text() or "").split()))
                except pg.error:
                    pass
        return v

    def lang(self, x, y, cur):
        self.box(x, y, 84, 30, CARD, 8)
        self.box(x + 3 + (0 if cur == "es" else 39), y + 3, 39, 24, INK, 6)
        for k, dx in (("es", 22), ("en", 62)):
            self.text(k.upper(), x + dx, y + 15, 13, PAPER if cur == k else MUT, "B", "c")
            if self.click(x + dx - 20, y, 40, 30):
                cur = k
        return cur


@lru_cache(64)
def _photo(d, c, raw):
    k = 4
    s, hole = (pg.Surface((d * k, d * k), pg.SRCALPHA, 32) for _ in range(2))
    im = pg.image.frombytes(base64.b64decode(raw), (SIDE, SIDE), "RGB").convert_alpha()
    inner = d * k / 2 * .88
    pg.draw.circle(hole, (255, 255, 255, 255), (d * k / 2, d * k / 2), inner)
    im = pg.transform.smoothscale(im, (d * k, d * k))
    im.blit(hole, (0, 0), special_flags=pg.BLEND_RGBA_MIN)
    s.fill((*c, 0))
    pg.draw.circle(s, c, (d * k / 2, d * k / 2), d * k / 2)
    s.blit(im, (0, 0))
    return pg.transform.smoothscale(s, (d, d))


@lru_cache(64)
def _face(d, c):
    k = 4
    s = pg.Surface((d * k, d * k), pg.SRCALPHA, 32)
    s.fill((*c, 0))
    r = d * k / 2
    pg.draw.circle(s, c, (r, r), r)
    for sx in (-1, 1):
        pg.draw.circle(s, INK, (r + sx * r * .33, r * .86), r * .12)
    for i in range(41):
        a = math.radians(25 + i * 3.25)
        pg.draw.circle(s, INK, (r + r * .42 * math.cos(a), r * 1.08 + r * .36 * math.sin(a)), max(1, r * .05))
    return pg.transform.smoothscale(s, (d, d))


@lru_cache(400)
def _icon(n, px, c):
    """Tool icons, drawn as code on a 40 x 40 grid."""
    k = 8
    s = pg.Surface((40 * k, 40 * k), pg.SRCALPHA, 32)
    s.fill((*c, 0))
    z = lambda p: [((x + 20) * k, (y + 20) * k) for x, y in p]

    def path(p, col=c, w=2, close=False):
        q = z(p + [p[0]] if close else p)
        for a, b in zip(q, q[1:]):
            d = max(1, int(math.dist(a, b) / 3))
            for i in range(d + 1):
                pg.draw.circle(s, col, (a[0] + (b[0] - a[0]) * i / d, a[1] + (b[1] - a[1]) * i / d), w * k / 2)

    def poly(p, f, w=1.8):
        pg.draw.polygon(s, f, z(p))
        if w:
            path(p, c, w, True)

    def disc(x, y, r, f=c, b=0):
        pg.draw.circle(s, f, ((x + 20) * k, (y + 20) * k), r * k, int(b * k))

    def bar(x, y, w, h, f=c, r=0, b=0):
        pg.draw.rect(s, f, ((x + 20) * k, (y + 20) * k, w * k, h * k), int(b * k), int(r * k))
    if n == "pencil":
        poly([(-11, 11), (-9, 4), (6, -11), (11, -6), (-4, 9)], (255, 214, 102))
    elif n == "brush":
        path([(11, -11), (-1, 2)], w=4)
        poly([(-12, 11), (-8, 2), (-2, 1), (1, 5), (-3, 10)], COR)
    elif n == "marker":
        bar(-5, -13, 10, 15, BLU, 2)
        poly([(-5, 2), (5, 2), (2, 11), (-2, 11)], PAPER)
    elif n == "spray":
        bar(-3, -4, 12, 16, GRN, 3)
        bar(0, -10, 6, 5)
        for a, b in ((-7, -9), (-11, -12), (-11, -6), (-7, -4), (-13, -9)):
            disc(a, b, 1.3)
    elif n == "calli":
        poly([(-9, 11), (-5, -3), (3, -11), (11, -3), (3, 5)], PAPER)
        path([(-9, 11), (2, -1)], w=1.6)
    elif n == "high":
        bar(-12, 6, 24, 6, (255, 232, 70), 1)
        poly([(-6, 4), (-6, -4), (3, -12), (9, -6), (1, 3)], PAPER)
    elif n == "eraser":
        poly([(-11, 4), (2, -10), (11, -2), (-2, 11)], (255, 170, 180))
        path([(-5, -2), (4, 5)], w=1.6)
    elif n == "fill":
        poly([(-10, 0), (0, -10), (9, -1), (-1, 9)], PAPER)
        disc(11, 8, 3.4, BLU)
    elif n == "grad":
        for i in range(24):
            bar(-12 + i, -11, 1.3, 22, (52 + i * 8, 120 + i * 5, 220))
        bar(-12, -11, 24, 22, c, 3, 1.8)
    elif n == "pick":
        path([(-10, 10), (3, -3)], w=3.5)
        path([(0, -6), (6, 0)], w=3)
        disc(7, -7, 4.5)
    elif n == "line":
        path([(-10, 10), (10, -10)], w=2.4)
    elif n == "curve":
        path([(x * 1.1 - 11, -9 * math.sin(x * math.pi / 10)) for x in range(21)], w=2.4)
    elif n == "rect":
        bar(-12, -9, 24, 18, c, 1, 2.3)
    elif n == "ell":
        pg.draw.ellipse(s, c, (7.5 * k, 10.5 * k, 25 * k, 19 * k), int(2.3 * k))
    elif n == "poly":
        path([(-10, 9), (-8, -5), (3, -10), (11, 0), (5, 9)], w=2.2, close=True)
    elif n == "star":
        path([((12 if i % 2 == 0 else 5) * math.sin(i * math.pi / 5), 1 - (12 if i % 2 == 0 else 5) * math.cos(i * math.pi / 5)) for i in range(10)], close=True)
    elif n == "select":
        for i in range(4):
            for q in (-10, 10):
                path([(-9 + i * 5.7, q), (-7 + i * 5.7, q)])
                path([(q, -9 + i * 5.7), (q, -7 + i * 5.7)])
    elif n == "lasso":
        p = [(11 * math.cos(i * math.tau / 40), -3 + 7 * math.sin(i * math.tau / 40)) for i in range(40)]
        for i in range(0, 40, 4):
            path([p[i], p[i + 1], p[(i + 2) % 40]])
        path([(-6, 3), (-8, 7), (-4, 9), (-7, 12)], w=1.8)
    elif n in ("wand", "color"):
        if n == "color":
            for x, y, f in ((-11, -2, COR), (-3, 6, COR), (-11, 6, SKY), (-3, -2, SKY)):
                bar(x, y, 7, 7, f, 1)
            path([(1, 1), (8, -6)], w=3.4)
            disc(9, -8, 3, YEL)
        else:
            path([(-10, 11), (3, -2)], w=3.6)
        for x, y, r in (((6, -5, 5), (12, 5, 3), (-5, -10, 3)) if n == "wand" else ((2, -11, 3), (12, 2, 3))):
            path([(x - r, y), (x + r, y)], w=1.8)
            path([(x, y - r), (x, y + r)], w=1.8)
    elif n == "rep":
        disc(-6, -5, 6, COR)
        disc(6, 6, 6, BLU)
        path([(2, -9), (9, -8), (9, -2)], w=2)
        path([(6, -4), (9, -1), (12, -4)], w=2)
        path([(-2, 10), (-9, 9), (-9, 3)], w=2)
        path([(-12, 5), (-9, 2), (-6, 5)], w=2)
    elif n == "move":
        path([(-11, 0), (11, 0)])
        path([(0, -11), (0, 11)])
        for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            path([(a * 8 - b * 3, b * 8 - a * 3), (a * 12, b * 12), (a * 8 + b * 3, b * 8 + a * 3)])
    elif n == "stamp":
        disc(0, -7, 5)
        bar(-2, -5, 4, 9)
        bar(-10, 3, 20, 6, c, 2)
    elif n == "text":
        path([(-9, 11), (0, -11), (9, 11)], w=3.2)
        path([(-5.5, 4), (5.5, 4)], w=3)
    elif n in ("eye", "noeye"):
        pg.draw.ellipse(s, c, (7 * k, 12 * k, 26 * k, 16 * k), int(2.4 * k))
        disc(0, 0, 4)
        if n == "noeye":
            path([(-10, 10), (10, -10)], w=2.6)
    elif n in ("mic", "nomic"):
        bar(-4.5, -13, 9, 16, r=4.5)
        path([(8 * math.cos(a), -1 + 8 * math.sin(a)) for a in [math.radians(i * 9) for i in range(21)]], w=2.2)
        path([(0, 7), (0, 12)], w=2.2)
        path([(-5, 12), (5, 12)], w=2.2)
        if n == "nomic":
            path([(-11, 12), (11, -12)], w=2.8)
    elif n in ("sound", "nosound"):
        poly([(-12, -4), (-7, -4), (0, -10), (0, 10), (-7, 4), (-12, 4)], c)
        if n == "sound":
            for r in (6, 11):
                path([(2 + r * math.cos(a), r * math.sin(a)) for a in [math.radians(i * 9 - 45) for i in range(11)]], w=2.2)
        else:
            path([(5, -5), (13, 5)], w=2.4)
            path([(5, 5), (13, -5)], w=2.4)
    elif n in ("up", "down"):
        d = -1 if n == "up" else 1
        path([(-7, -3 * d), (0, 5 * d), (7, -3 * d)], w=3)
    elif n == "next":
        path([(-10, 0), (9, 0)], w=3)
        path([(3, -6), (10, 0), (3, 6)], w=3)
    elif n in ("undo", "redo"):
        d = 1 if n == "undo" else -1
        path([(d * (-8 + 0), -4), (d * 3, -4)] + [(d * (3 + 7 * math.cos(a)), 3 + 7 * math.sin(a)) for a in [math.radians(-90 + i * 9) for i in range(21)]] + [(d * -5, 10)], w=3.2)
        path([(d * -3, -10), (d * -10, -4), (d * -3, 2)], w=3.2)
    elif n == "x":
        path([(-7, -7), (7, 7)], w=3)
        path([(-7, 7), (7, -7)], w=3)
    elif n == "check":
        path([(-9, 1), (-3, 7), (9, -7)], w=3.6)
    elif n.startswith("sw"):     # shape filling: outline, fill, both
        if n != "sw0":
            bar(-9, -9, 18, 18, BLU, 2)
        if n != "sw1":
            bar(-9, -9, 18, 18, c, 2, 2.6)
    elif n.startswith("st_"):
        from .engine import stamp_parts
        discs, polys = stamp_parts(n[3:])
        for x, y, r in discs:
            disc(x * 13, y * 13, r * 13)
        for p in polys:
            pg.draw.polygon(s, c, z([(x * 13, y * 13) for x, y in p]))
    return pg.transform.smoothscale(s, (px, px))
