"""The paint studio: canvas, tools, colours and layers."""
import colorsys, math, random
import numpy as np
import pygame as pg
from . import engine as en
from .engine import CW, CH, FREEHAND, Doc, Ink
from .chain import kept
from .i18n import t
from .ui import CARD, COR, INK, LINE, MUT, PAPER, SKY, YEL

TOOLS = ["pencil", "brush", "marker", "spray", "calli", "high", "eraser", "fill", "grad", "pick", "line", "curve",
         "rect", "ell", "poly", "star", "select", "lasso", "wand", "color", "rep", "move", "stamp", "text"]
KEYS = dict(zip(TOOLS, "pbmakhefgilcroysqjwuxvnt"))
SIZES = dict(pencil=5, brush=14, marker=14, spray=60, calli=22, high=40, eraser=40, line=8, curve=8, rect=8, ell=8, poly=8, star=8, stamp=50, text=30)
PALETTE = [tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) for h in
           ("000000 5b5f66 a9afb5 ffffff 7a3b1e b5713a f0b98a ffe0c2 a3162a f0544f ff8a3d ffc93c "
            "fff08a 1e6b3a 2f9e62 8bd17c 0f5c73 3478dc 7ec8f5 2b2f77 965fd2 d9a7f0 c2347e ff9ec4").split()]
CLOSED = ("rect", "ell", "poly", "star")
PENS = ("pencil", "brush", "marker", "calli", "high")         # with the twist "one line"
NECK, HIPS = (500, 700), (440, 760)                             # where the parts of a monster meet


class View:
    """Shows a drawing on screen, redrawing it only when something changed."""

    def __init__(self, doc=None):
        self.doc = doc or Doc()
        self.key, self.img = None, None
        self.live = None         # someone else's stroke in progress: (action, ink)
        self.queue, self.replay, self.t0, self.total = [], 0, None, 0
        self.frames, self.shown_at = [], 0
        self.under = 0           # how many of the waiting actions belong to the ground

    FRAMES = 40

    def load(self, ops, replay=0, final=False, ground=()):
        """Show a whole drawing. With replay, it draws itself in that many seconds, counted from the first time it is on screen."""
        self.doc, self.live, self.key = Doc(), None, None
        if final:                # nothing before the last "clear all" can be seen
            ops = kept(ops)
        self.doc.snapping = not final and not ground
        self.queue, self.replay, self.t0, self.total = list(ground) + list(ops), replay if ops else 0, None, len(ops)
        self.under, self.frames = len(ground), []

    def feed(self, ms=14):
        """Work through waiting actions without freezing the window."""
        end = pg.time.get_ticks() + ms
        every = max(1, math.ceil(self.total / self.FRAMES))
        while self.queue and pg.time.get_ticks() < end:
            self.doc.push(self.queue.pop(0))
            if self.under:
                self.under -= 1
                if not self.under:
                    self.doc.settle()
                    self.doc.snapping = True
                    self.settled()
            if self.replay and ((self.total - len(self.queue)) % every == 0 or not self.queue):
                self.frames.append(pg.transform.smoothscale(self.doc.flat(), (900, 616)))

    def settled(self):
        pass

    def add(self, op):
        self.live = None
        if self.queue:
            self.queue.append(op)
        else:
            self.doc.push(op)

    def undo(self):
        if self.queue:
            self.queue.pop()
        else:
            self.doc.undo()

    def on_live(self, h, pts):
        if h:
            h = {**h, "pts": []}
            self.live = (h, Ink(h["tool"], h["s"], h["c"], h.get("sym", "none"), h.get("seed", 0)))
        if self.live:
            self.live[1].extend(pts)
            self.doc.version += 1

    def draw(self, ui, x, y, w, h, preview=None, token=None):
        self.feed(14 if not self.queue else 40)
        q = ui.rect(x, y, w, h)
        if self.live and not preview:
            op, ink = self.live
            preview = (self.doc.layer(op.get("l", 0)).id, lambda l: self.doc.lay_stroke(l, ink, op))
        now = pg.time.get_ticks()
        if self.replay:
            if self.t0 is None:
                self.t0 = now
            f = (now - self.t0) / 1000 / self.replay
            if f >= 1 and not self.queue:
                self.replay, self.frames = 0, []
        if self.replay:
            i = min(int(f * math.ceil(self.total / max(1, math.ceil(self.total / self.FRAMES)))), len(self.frames) - 1)
            key = ("replay", self.t0, i, q.size)
            if key != self.key:
                self.key = key
                self.img = pg.transform.smoothscale(self.frames[i], q.size) if i >= 0 else pg.Surface(q.size)
                if i < 0:
                    self.img.fill(PAPER)
        else:
            key = (id(self.doc), self.doc.version, q.size, token)
            if key != self.key and (not self.queue or self.img is None or self.img.get_size() != q.size or now - self.shown_at > 100):
                self.key, self.shown_at = key, now
                self.img = pg.transform.smoothscale(self.doc.flat(preview), q.size)
        ui.box(x + 3, y + 4, w, h, (17, 66, 62), 4)
        ui.scr.blit(self._seen(q.size, preview, token), q)

    def _seen(self, size, preview, token):
        return self.img


class Studio(View):
    def __init__(self, text_ok=True, on_op=None, on_undo=None, on_live=None, twist="none"):
        super().__init__()
        self.text_ok, self.cb_op, self.cb_undo, self.cb_live = text_ok, on_op, on_undo, on_live
        self.tool, self.c, self.c2 = "brush", (0, 0, 0), (255, 255, 255)
        self.sizes = dict(SIZES)
        self.alpha, self.smooth, self.tol = 255, .35, 10
        self.sym, self.fillmode, self.kind = "none", 0, "circle"
        self.how, self.straight, self.copying = "new", False, False      # mouse versions of Shift and Ctrl
        self.l = 0
        self.g = None            # gesture in progress
        self.recent = []
        self.mixer = None
        self.typing = None
        self.ants = None
        self.last_live = 0
        # the twists
        self.twist, self.hidden = twist, twist == "blind"        # hidden: the own work cannot be seen
        self.palette = PALETTE
        if twist == "three":
            self.palette = random.sample([c for c in PALETTE if sum(c) < 620], 3)
            self.c, self.c2 = self.palette[:2]
        self.area = (136, 148, 800, 548)
        self.ground = []         # actions that lie under the drawing
        self.ghost = None        # Cartoon: the last frame, pale, on top
        self.part, self.strip = None, None       # Monster: which part this is, and the picture of the one above
        self.blank = None

    def reset(self, ops=(), ground=None):
        if ground is not None:
            self.ground = list(ground) + [dict(t="sel", kind="none")] * bool(ground)
        self.load(ops, ground=self.ground)
        self.g = self.typing = self.blank = None
        self.l = 0

    def settled(self):
        self.l = self.doc.layers[-1].id

    def can(self, n):
        """Is this tool there with the twist of this round?"""
        return (self.text_ok or n != "text") and (self.twist != "line" or n in PENS) and (self.twist != "three" or n != "pick")

    def full(self):
        """Nothing more can be drawn: the one line is there, or the blind drawing has been seen."""
        return bool(self.doc.ops) if self.twist == "line" else self.twist == "blind" and not self.hidden

    def finish(self):
        """Time is over: what the hand is drawing still counts."""
        if self.g and self.g["k"] == "stroke":
            self._up()
        elif self.g and self.g["k"] == "poly":
            self._end_poly()

    # ------------------------------------------------------------ actions
    def do(self, **o):
        o.setdefault("l", self.l)
        for k in ("c", "c2"):
            if k in o:
                o[k] = list(o[k])
        if not en.valid(o, self.text_ok) or self.full():
            return
        self.doc.push(o)
        self.doc.redo_ops = []
        self._check_layer()
        if self.cb_op:
            self.cb_op(o)

    def undo(self):
        self.g = None
        if self.queue or (self.twist == "blind" and not self.hidden):
            return
        o = self.doc.undo()
        if o:
            self.doc.redo_ops.append(o)
            self._check_layer()
            if self.cb_undo:
                self.cb_undo()

    def redo(self):
        self.g = None
        if self.doc.redo_ops and not self.full():
            o = self.doc.redo_ops.pop()
            self.doc.push(o)
            self._check_layer()
            if self.cb_op:
                self.cb_op(o)

    def _check_layer(self):
        ids = [l.id for l in self.doc.layers]
        if self.l not in ids:
            self.l = ids[-1]

    def pick_colour(self, c, second=False):
        if second:
            self.c2 = tuple(c)
        else:
            self.c = tuple(c)

    # ------------------------------------------------------------ everything on screen but the layers card
    def draw_all(self, ui):
        ui.block = (430, 440, 330, 290) if self.mixer else None
        self._keys(ui)
        self._tools(ui)
        self._options(ui)
        self._palette(ui)
        self._canvas(ui, *self.area)
        if self.mixer:
            ui._popup = True
            self._mixer(ui)
            ui._popup = False

    def _keys(self, ui):
        if ui.focus is not None:
            return
        for e in ui.keys:
            ctrl = e.mod & (pg.KMOD_CTRL | pg.KMOD_META)
            if ctrl and e.key == pg.K_z:
                self.redo() if e.mod & pg.KMOD_SHIFT else self.undo()
            elif ctrl and e.key == pg.K_y:
                self.redo()
            elif ctrl and e.key == pg.K_a:
                self.do(t="sel", kind="none")
            elif ctrl and e.key == pg.K_i:
                self.do(t="sel", kind="invert")
            elif e.key == pg.K_DELETE and self.doc.sel is not None:
                self.do(t="del")
            elif e.key == pg.K_ESCAPE:
                if self.g:
                    self.g = None
                elif self.doc.sel is not None:
                    self.do(t="sel", kind="none")
            elif e.key in (pg.K_RETURN, pg.K_KP_ENTER) and self.g and self.g["k"] == "poly":
                self._end_poly()
            elif not ctrl:
                for n, k in KEYS.items():
                    if e.key == ord(k) and self.can(n):
                        self._set(n)

    def _set(self, n):
        if n != self.tool:
            self.tool, self.g, self.typing = n, None, None

    def _tools(self, ui):
        ui.card(16, 86, 104, 612)
        for i, n in enumerate(TOOLS):
            x, y = 25 + i % 2 * 45, 94 + i // 2 * 41
            off = not self.can(n)
            sel = n == self.tool
            o = ui.over(x, y, 41, 37)
            ui.box(x, y, 41, 37, YEL if sel else (235, 240, 234) if o and not off else PAPER, 8)
            ui.icon(n, x + 3, y + 1, 35, (190, 196, 194) if off else INK)
            if o:
                ui.tip = (t("t_" + n), 126, y + 6)
            if ui.click(x, y, 41, 37) and not off:
                self._set(n)
        for i in range(3):
            x = 25 + i * 30
            ui.box(x, 596, 27, 27, YEL if self.fillmode == i else PAPER, 6)
            ui.icon(f"sw{i}", x + 1, 597, 25)
            if ui.click(x, 596, 27, 27):
                self.fillmode = i
        # the two colours; click to swap
        ui.disc(84, 668, 14, INK)
        ui.disc(84, 668, 12, self.c2)
        ui.disc(54, 658, 21, CARD)
        ui.disc(54, 658, 19, INK)
        ui.disc(54, 658, 17, self.c)
        if ui.click(33, 636, 66, 48):
            self.c, self.c2 = self.c2, self.c

    def _options(self, ui):
        ui.card(136, 86, 800, 48)
        x, y, n = 152, 110, self.tool

        def slide(label, i, v, lo, hi, w=70, fmt="{:.0f}"):
            nonlocal x
            x += ui.text(t(label), x, y, 14, MUT) + 14
            v = ui.slider(i, x, y, w, v, lo, hi)
            ui.text(fmt.format(v), x + w + 12, y, 13)
            x += w + 50
            return v
        if n in self.sizes:
            # square root scale: fine control for thin lines
            r = slide("size", "size", math.sqrt(self.sizes[n]), 1, 14.14, 40 if n == "stamp" else 70, fmt="")
            self.sizes[n] = max(1, round(r * r))
            ui.text(self.sizes[n], x - 38, y, 13)
        if n in FREEHAND or n in ("line", "curve", "fill", "stamp") or n in CLOSED:
            self.alpha = round(slide("opacity", "alpha", self.alpha / 2.55, 5, 100, 40 if n == "stamp" else 70) * 2.55)
        if n in FREEHAND:
            self.smooth = slide("smooth", "smooth", self.smooth * 100, 0, 90) / 100
        if n in ("fill", "wand", "color", "rep"):
            self.tol = round(slide("tol", "tol", self.tol, 0, 60))
        if n == "stamp":
            for k in en.STAMPS:
                ui.box(x, y - 14, 27, 28, YEL if k == self.kind else PAPER, 6)
                ui.icon("st_" + k, x + 2, y - 12, 23)
                if ui.click(x, y - 14, 27, 28):
                    self.kind = k
                x += 29
            x += 8
        if n in ("wand", "color", "select", "lasso"):
            for k, s in (("new", "="), ("add", "+"), ("sub", "−")):
                ui.box(x, y - 14, 28, 28, YEL if self.how == k else PAPER, 6)
                ui.text(s, x + 14, y - 1, 19, INK, "B", "c")
                if ui.over(x, y - 14, 28, 28):
                    ui.tip = (t("m_" + k), x, y + 28)
                if ui.click(x, y - 14, 28, 28):
                    self.how = k
                x += 31
            x += 8
        if n == "move":
            x = self._toggle(ui, "m_copy", x, y, "copying")
        if n in FREEHAND or n in en.SHAPES or n == "stamp":
            if x < 850:
                if n != "stamp":
                    x += ui.text(t("symm"), x, y, 14, MUT) + 8
                elif ui.over(x, y - 13, 84, 26):
                    ui.tip = (t("symm"), x, y + 28)
                w = min(84, 924 - x)
                ui.box(x, y - 13, w, 26, PAPER if self.sym == "none" else YEL, 6)
                ui.text(t("y_" + self.sym), x + w / 2, y, 13, INK, "N", "c", w - 6)
                if ui.click(x, y - 13, w, 26):
                    self.sym = en.SYMS[(en.SYMS.index(self.sym) + 1) % len(en.SYMS)]
                x += w + 16
            if n in ("line", "curve", "rect", "ell", "star"):
                x = self._toggle(ui, "m_straight", x, y, "straight")
        if n in ("select", "lasso", "wand", "color", "move", "rep", "grad", "text"):
            if self.doc.sel is not None and n not in ("text", "rep"):
                for k, f in (("recolor", dict(t="recolor", c=self.c)), ("delsel", dict(t="del")), ("invert", dict(t="sel", kind="invert")), ("unsel", dict(t="sel", kind="none"))):
                    w = ui.width(t(k), 14, "D") + 24
                    if ui.button(t(k), x, y - 16, w, 28, YEL if k == "recolor" else PAPER, 14):
                        self.do(**f)
                    if k == "recolor":
                        ui.disc(x + w - 2, y - 14, 7, INK)
                        ui.disc(x + w - 2, y - 14, 5.5, self.c)
                    x += w + 10
            elif "h_" + n in ("h_wand", "h_color", "h_rep", "h_move", "h_text"):
                ui.text(t("h_wand" if n == "color" else "h_" + n), x, y, 14, MUT, maxw=924 - x)

    def _toggle(self, ui, label, x, y, attr):
        w = ui.width(t(label), 13) + 24
        ui.box(x, y - 13, w, 26, YEL if getattr(self, attr) else PAPER, 6)
        ui.text(t(label), x + w / 2, y, 13, INK, "N", "c")
        if ui.click(x, y - 13, w, 26):
            setattr(self, attr, not getattr(self, attr))
        return x + w + 14

    def _history(self, ui, n, x, off):
        """Undo and redo: arrow, name and shortcut on one big button."""
        hit = ui.button("", x, 723, 122, 50, SKY, 14, off)
        c = (150, 158, 156) if off else INK
        ui.icon(n, x + 6, 730, 36, c)
        ui.text(t(n), x + 44, 741, 14, c, "D", maxw=74)
        ui.text("Ctrl+Z" if n == "undo" else "Ctrl+Y", x + 44, 759, 11, c)
        return hit

    def _palette(self, ui):
        ui.card(16, 714, 920, 72)
        if self.twist == "three":
            for i, c in enumerate(self.palette):
                self._swatch(ui, c, 32 + i * 102, 723, 92, 52)
            ui.para(t("x_three"), 350, 731, 210, 14, MUT, lines=2)
        else:
            for i, c in enumerate(self.palette):
                x, y = 32 + i % 12 * 32, 723 + i // 12 * 28
                self._swatch(ui, c, x, y, 28, 24)
            for i, c in enumerate(self.recent[:4]):
                self._swatch(ui, c, 422 + i % 2 * 26, 723 + i // 2 * 28, 23, 24)
            if ui.button(t("morecolor"), 482, 723, 80, 50, PAPER, 14):
                self.mixer = None if self.mixer else list(colorsys.rgb_to_hsv(*[v / 255 for v in self.c]))
        if self._history(ui, "undo", 574, not self.doc.ops):
            self.undo()
        if self._history(ui, "redo", 704, not self.doc.redo_ops or self.full()):
            self.redo()
        if ui.button(t("wipe"), 838, 723, 86, 50, COR, 13, not self.doc.ops, PAPER):
            if self.twist == "line":
                self.undo()
            else:
                self.do(t="wipe")
                self.l = self.doc.layers[-1].id

    def _swatch(self, ui, c, x, y, w, h):
        if c == self.c:
            ui.box(x - 2, y - 2, w + 4, h + 4, INK, 7)
            ui.box(x, y, w, h, PAPER, 5)
            ui.box(x + 1, y + 1, w - 2, h - 2, c, 5)
        else:
            ui.box(x, y, w, h, LINE, 5)
            ui.box(x + (c == (255, 255, 255)), y + (c == (255, 255, 255)), w - 2 * (c == (255, 255, 255)), h - 2 * (c == (255, 255, 255)), c, 5)
        if ui.click(x, y, w, h):
            self.pick_colour(c)
        if ui.rdown and ui.over(x, y, w, h):
            self.pick_colour(c, True)

    def _mixer(self, ui):
        x, y = 430, 440
        ui.card(x, y, 330, 266, PAPER)
        h, s, v = self.mixer
        q = ui.rect(x + 16, y + 16, 200, 180)
        if getattr(self, "_sv", (None,))[0] != (round(h, 3), q.size):
            sat = np.linspace(0, 1, 64)[:, None, None]
            val = np.linspace(1, 0, 64)[None, :, None]
            base = np.array(colorsys.hsv_to_rgb(h, 1, 1))
            a = (1 - sat + sat * base) * val * 255
            self._sv = ((round(h, 3), q.size), pg.transform.smoothscale(pg.surfarray.make_surface(a.astype(np.uint8)), q.size))
            hue = np.array([[colorsys.hsv_to_rgb(i / 128, 1, 1) for i in range(128)]]) * 255
            self._hue = pg.surfarray.make_surface(np.repeat(hue, 4, 0).astype(np.uint8))
        ui.scr.blit(self._sv[1], q)
        q = ui.rect(x + 230, y + 16, 24, 180)
        ui.scr.blit(pg.transform.smoothscale(self._hue, q.size), q)
        if ui.click(x + 16, y + 16, 200, 180):
            ui.active = "sv"
        if ui.click(x + 226, y + 16, 32, 180):
            ui.active = "hue"
        fx, fy = (ui.m[0] - x - 16) / 200, (ui.m[1] - y - 16) / 180
        if ui.active == "sv":
            s, v = min(1, max(0, fx)), 1 - min(1, max(0, fy))
        if ui.active == "hue":
            h = min(.999, max(0, fy))
        self.mixer = [h, s, v]
        c = tuple(round(k * 255) for k in colorsys.hsv_to_rgb(h, s, v))
        ui.disc(x + 16 + s * 200, y + 16 + (1 - v) * 180, 7, PAPER)
        ui.disc(x + 16 + s * 200, y + 16 + (1 - v) * 180, 5, c)
        ui.box(x + 226, y + 14 + h * 180, 32, 5, INK, 2)
        ui.box(x + 270, y + 16, 44, 80, c, 8)
        ui.text("#%02x%02x%02x" % c, x + 292, y + 112, 11, MUT, "N", "c")
        if ui.button(t("usecolor"), x + 16, y + 212, 144, 36, YEL, 15):
            self.pick_colour(c)
            self.recent = ([c] + [r for r in self.recent if r != c])[:4]
            self.mixer = None
        elif ui.button(t("cancel"), x + 170, y + 212, 144, 36, CARD, 15):
            self.mixer = None

    # ------------------------------------------------------------ layers card
    def layers(self, ui, x, y, w):
        d = self.doc
        if self.twist == "line":                 # no layers, only the line
            ui.card(x, y, w, 72, YEL)
            ui.text(t("t_line1"), x + 18, y + 24, 17, INK, "D", maxw=w - 36)
            ui.text(t("x_line"), x + 18, y + 49, 13, (110, 84, 10), maxw=w - 36)
            return y + 72
        ui.card(x, y, w, 56 + 40 * len(d.layers))
        ui.text(t("layers"), x + 18, y + 25, 18, INK, "D")
        if ui.button("+", x + w - 46, y + 10, 32, 26, PAPER, 17, len(d.layers) >= en.MAX_LAYERS):
            self.do(t="ladd")
            self.l = d.layers[-1].id
        for i, l in enumerate(list(d.layers)[::-1]):
            Y = y + 46 + i * 40
            ui.box(x + 12, Y, w - 24, 36, (255, 239, 196) if l.id == self.l else PAPER, 7)
            ui.icon("eye" if l.vis else "noeye", x + 16, Y + 5, 26, INK if l.vis else MUT)
            ui.text(t("base") if l.id == 0 else f"{t('layer')} {l.id}", x + 48, Y + 18, 14, maxw=84)
            v = ui.slider(f"lop{l.id}", x + 142, Y + 18, 52, l.op, 0, 255)
            if int(v) != l.op:
                self._lop = (l.id, int(v))
                l.op = int(v)
                d.version += 1
            if getattr(self, "_lop", None) and self._lop[0] == l.id and not ui.held:
                self.do(t="lop", l=l.id, v=self._lop[1])
                self._lop = None
            if ui.click(x + 14, Y, 30, 36):
                self.do(t="lvis", l=l.id)
                break
            if l.id != 0:
                hit = None
                for j, (ic, o) in enumerate((("up", dict(t="lup", d=1)), ("down", dict(t="lup", d=-1)), ("x", dict(t="ldel")))):
                    bx = x + w - 92 + j * 26
                    ui.icon(ic, bx, Y + 6, 24, COR if ic == "x" else MUT)
                    if ui.click(bx, Y + 4, 25, 28):
                        hit = o
                if hit:
                    self.do(**hit, l=l.id)
                    break
            if ui.click(x + 46, Y, 88, 36):
                self.l = l.id
        return y + 56 + 40 * len(d.layers)

    # ------------------------------------------------------------ canvas and gestures
    def _canvas(self, ui, x, y, w, h):
        self.rect = (x, y, w, h)
        turn = (lambda v: CW - v) if self.twist == "mirror" else lambda v: v
        doc = lambda p: [round(turn((p[0] - x) / w * CW), 1), round((p[1] - y) / h * CH, 1)]
        inside = ui.over(x, y, w, h) and not self.queue and not self.full()
        if inside and ui.wheel and self.tool in self.sizes:
            s = self.sizes[self.tool]
            self.sizes[self.tool] = min(200, max(1, round(s * 1.15 ** ui.wheel) + (ui.wheel if s < 8 else 0)))
        for e in ui.events:
            if e.type == pg.MOUSEBUTTONDOWN and e.button in (1, 3) and inside:
                self._down(doc(ui.v(e.pos)), e.button == 3, getattr(e, "clicks", 1))
            elif e.type == pg.MOUSEMOTION and self.g:
                self._move(doc(ui.v(e.pos)))
            elif e.type == pg.MOUSEBUTTONUP and e.button in (1, 3) and self.g:
                self._move(doc(ui.v(e.pos)))
                self._up()
        self._send_live()
        pv, token = self._preview()
        self.draw(ui, x, y, w, h, pv, token)
        clip = ui.rect(x, y, w, h)
        self._guides(ui, clip)
        ui.scr.set_clip(clip)
        S = ui.S * w / CW
        at = lambda p: (clip.x + p[0] * S, clip.y + p[1] * S)
        if self.doc.sel is not None:
            self._draw_ants(ui, clip)
        g = self.g
        if g and g["k"] in ("select", "lasso"):
            p = g["pts"]
            q = [at(p[0]), at((p[1][0], p[0][1])), at(p[1]), at((p[0][0], p[1][1]))] if g["k"] == "select" and len(p) > 1 else [at(r) for r in p]
            if len(q) > 1:
                pg.draw.lines(ui.scr, PAPER, g["k"] == "select", q, 3)
                pg.draw.lines(ui.scr, INK, g["k"] == "select", q, 1)
        if self.sym != "none" and self.tool in FREEHAND + en.SHAPES + ("stamp",):
            for a, b in {"v": [(0, 1)], "h": [(1, 0)], "4": [(0, 1), (1, 0)], "6": [(math.cos(i * math.pi / 3), math.sin(i * math.pi / 3)) for i in range(3)]}[self.sym]:
                c = clip.center
                pg.draw.aaline(ui.scr, (150, 185, 235), (c[0] - a * 2000, c[1] - b * 2000), (c[0] + a * 2000, c[1] + b * 2000))
        if inside and self.tool in FREEHAND:
            r = max(2, self.sizes[self.tool] / 2 * S)
            p = pg.mouse.get_pos() if not ui.events else (ui.ox + ui.m[0] * ui.S, ui.oy + ui.m[1] * ui.S)
            if self.twist == "mirror":
                p = (2 * clip.centerx - p[0], p[1])
            pg.draw.aacircle(ui.scr, PAPER, p, r + 1, 1)
            pg.draw.aacircle(ui.scr, INK, p, r, 1)
        ui.scr.set_clip(None)
        if self.tool in ("poly", "curve") and inside and not g:
            ui.tip = (t("h_" + self.tool), x + 10, y + h - 34)
        if self.typing:
            p, v = self.typing
            X, Y = min(x + p[0] * w / CW, x + w - 260), y + p[1] * h / CH - 19
            if ui.focus != "cantext" and not ui.down:
                ui.focus = "cantext"
            v = ui.field("cantext", X, Y, 250, v, 80)
            self.typing = (p, v)
            if ui.enter == "cantext":
                if v.strip():
                    self.do(t="text", str=v, x=p[0], y=p[1], s=self.sizes["text"], c=self.c)
                self.typing = None
                ui.focus = None

    def _seen(self, size, preview, token):
        """What the canvas shows. With the twist "blind" only the ground and the stroke in hand."""
        if not self.hidden or self.queue:
            return self.img
        d = self.doc
        if self.blank is None:
            self.blank = Doc()
            self.blank.ground = d.ground
            self.blank._blank()
            self.veil = (None, None)
        k = (size, token)
        if self.veil[0] != k:
            if preview:
                top = self.blank.layers[-1].id
                preview = (preview[0] if any(l.id == preview[0] for l in self.blank.layers) else top, preview[1])
            self.veil = (k, pg.transform.smoothscale(self.blank.flat(preview), size))
        return self.veil[1]

    def _guides(self, ui, clip):
        """Help that is not part of the drawing: the ghost of the last frame, or where a monster goes on."""
        if self.ghost:
            k = (id(self.ghost), clip.size)
            if getattr(self, "_pale", (None,))[0] != k:
                im = pg.transform.smoothscale(self.ghost, clip.size)
                im.fill((72, 72, 72), special_flags=pg.BLEND_RGB_MULT)
                im.fill((183, 183, 183), special_flags=pg.BLEND_RGB_ADD)
                self._pale = (k, im)
            ui.scr.blit(self._pale[1], clip, special_flags=pg.BLEND_RGB_MULT)
        if self.part is None:
            return
        x, y, w, h = self.area
        S = w / CW
        if self.strip:                           # the last bit of the part above
            a, b = self.strip.get_size()
            cut = self.strip.subsurface((0, b - round(b * 44 / CH), a, round(b * 44 / CH)))
            q = ui.rect(x, y - 44 * S, w, 44 * S)
            ui.scr.blit(pg.transform.smoothscale(cut, q.size), q)
            pg.draw.line(ui.scr, LINE, q.bottomleft, q.bottomright, 1)
        marks = ([(v, y) for v in (NECK if self.part == 1 else HIPS)] if self.part else []) + ([(v, y + h) for v in (HIPS if self.part else NECK)] if self.part < 2 else [])
        for v, Y in marks:
            ui.box(x + v * S - 4, Y - 15, 8, 30, PAPER, 4)
            ui.box(x + v * S - 2.5, Y - 13.5, 5, 27, COR, 2)

    def _draw_ants(self, ui, clip):
        """Moving outline around the selection."""
        k = (id(self.doc.sel), clip.size)
        if self.ants is None or self.ants[0] != k:
            m = self.doc.sel
            e = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
            e[[0, -1]] = m[[0, -1]]
            e[:, [0, -1]] = m[:, [0, -1]]
            xs, ys = np.where(e)
            S = clip.w / CW
            px, py = np.minimum((xs * S).astype(int), clip.w - 1), np.minimum((ys * S).astype(int), clip.h - 1)
            fr = []
            for f in range(4):
                s = pg.Surface(clip.size, pg.SRCALPHA, 32)
                c = pg.surfarray.pixels3d(s)
                c[px, py] = np.where((((px + py) // 2 + f * 2) % 8 < 4)[:, None], 255, 20)
                del c
                a = pg.surfarray.pixels_alpha(s)
                a[px, py] = 255
                del a
                fr.append(s)
            self.ants = (k, fr, self.doc.sel)
        ui.scr.blit(self.ants[1][pg.time.get_ticks() // 130 % 4], clip)

    def _down(self, p, right, clicks):
        n = self.tool
        c = self.c2 if right else self.c
        mod = pg.key.get_mods()
        how = "add" if mod & pg.KMOD_SHIFT else "sub" if mod & pg.KMOD_CTRL else self.how
        if self.g and self.g["k"] == "poly":
            q = self.g["pts"]
            if clicks > 1 or right or (len(q) > 3 and math.dist(p, q[0]) < 14):
                self._end_poly()
            else:
                q.append(p)
            return
        if self.g and self.g["k"] == "bend":
            self._shape("curve", self.g["pts"], self.g["c"])
            self.g = None
            return
        if self.g or not self.can(n):
            return
        if n in FREEHAND:
            op = dict(t="stroke", tool=n, s=self.sizes[n], a=self.alpha, c=list(c), l=self.l, sym=self.sym, seed=random.randrange(2**31), pts=[p])
            ink = Ink(n, op["s"], c, self.sym, op["seed"])
            ink.extend([p])
            self.g = dict(k="stroke", op=op, ink=ink, at=p, n=0, base=p)
        elif n in ("line", "curve", "rect", "ell", "star"):
            self.g = dict(k="shape", pts=[p, p], c=c)
        elif n == "poly":
            self.g = dict(k="poly", pts=[p, p], c=c)
        elif n == "grad":
            self.g = dict(k="grad", pts=[p, p])
        elif n in ("select", "lasso"):
            self.g = dict(k=n, pts=[p], how=how)
        elif n in ("wand", "color"):
            self.do(t="sel", kind=n, x=p[0], y=p[1], tol=self.tol, how=how)
        elif n == "fill":
            self.do(t="fill", x=p[0], y=p[1], tol=self.tol, c=c, a=self.alpha)
        elif n == "rep":
            self.do(t="rep", x=p[0], y=p[1], tol=self.tol, c=c)
        elif n == "pick":
            q = self.doc.flat().get_at((min(CW - 1, max(0, int(p[0]))), min(CH - 1, max(0, int(p[1])))))
            self.pick_colour(tuple(q)[:3], right)
        elif n == "stamp":
            self.do(t="stamp", kind=self.kind, x=p[0], y=p[1], s=self.sizes[n], c=c, a=self.alpha, sym=self.sym)
        elif n == "move":
            self.g = dict(k="move", pts=[p, p], copy=bool(mod & pg.KMOD_CTRL) or self.copying)
        elif n == "text":
            self.typing = (p, "")

    def _move(self, p):
        g = self.g
        k = g["k"]
        shift = pg.key.get_mods() & pg.KMOD_SHIFT or (self.straight and k == "shape")
        if k == "stroke":
            if shift:            # straight along the main direction
                b = g["base"]
                p = [p[0], b[1]] if abs(p[0] - b[0]) > abs(p[1] - b[1]) else [b[0], p[1]]
            f = 1 - self.smooth
            a = g["at"]
            q = [round(a[0] + (p[0] - a[0]) * f, 1), round(a[1] + (p[1] - a[1]) * f, 1)]
            g["aim"] = p
            if math.dist(q, a) >= .8 and len(g["op"]["pts"]) < 19000:
                g["at"] = q
                g["op"]["pts"].append(q)
                g["ink"].extend([q])
        elif k in ("shape", "grad"):
            a = g["pts"][0]
            if shift:
                dx, dy = p[0] - a[0], p[1] - a[1]
                if self.tool in ("line", "curve", "grad"):
                    r, an = math.hypot(dx, dy), round(math.atan2(dy, dx) / (math.pi / 12)) * math.pi / 12
                    p = [round(a[0] + r * math.cos(an), 1), round(a[1] + r * math.sin(an), 1)]
                else:
                    r = max(abs(dx), abs(dy))
                    p = [a[0] + math.copysign(r, dx), a[1] + math.copysign(r, dy)]
            g["pts"][1] = p
        elif k == "poly":
            g["pts"][-1] = p
        elif k == "bend":
            g["pts"][2] = p
        elif k == "move":
            g["pts"][1] = p
        elif k == "select":
            g["pts"] = [g["pts"][0], p]
        elif k == "lasso" and len(g["pts"]) < 5000 and math.dist(p, g["pts"][-1]) > 3:
            g["pts"].append(p)

    def _up(self):
        g = self.g
        k = g["k"]
        if k in ("poly", "bend"):
            return
        if k == "stroke":
            aim = g.get("aim")
            if aim and math.dist(aim, g["at"]) > 1:      # finish where the mouse is, despite smoothing
                g["op"]["pts"].append(aim)
            op = g["op"]
            self.g = None
            self.do(**op)
            return
        a, b = g["pts"][0], g["pts"][-1]
        far = math.dist(a, b) > 3
        self.g = None
        if k == "shape" and far:
            if self.tool == "curve":
                self.g = dict(k="bend", pts=[a, b, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]], c=g["c"])
            else:
                self._shape(self.tool, [a, b], g["c"])
        elif k == "grad" and far:
            self.do(t="grad", pts=[a, b], c=self.c, c2=self.c2)
        elif k == "select":
            if far:
                self.do(t="sel", kind="rect", pts=[a, b], how=g["how"])
            elif self.doc.sel is not None:
                self.do(t="sel", kind="none")
        elif k == "lasso" and len(g["pts"]) > 3:
            self.do(t="sel", kind="lasso", pts=g["pts"], how=g["how"])
        elif k == "move" and far:
            self.do(t="move", dx=round(b[0] - a[0]), dy=round(b[1] - a[1]), copy=g["copy"])

    def _shape_op(self, kind, pts, c):
        second = self.c2 if c == self.c else self.c
        return dict(t="shape", kind=kind, pts=pts, c=list(c), c2=list(second), s=self.sizes[kind], a=self.alpha, fill=self.fillmode, l=self.l, sym=self.sym)

    def _shape(self, kind, pts, c):
        self.do(**self._shape_op(kind, pts, c))

    def _end_poly(self):
        g, self.g = self.g, None
        p = [q for i, q in enumerate(g["pts"]) if i == 0 or math.dist(q, g["pts"][i - 1]) > 2]
        if len(p) > 2:
            self._shape("poly", p[:200], g["c"])

    def _preview(self):
        """How the unfinished gesture looks: (layer, painter) and a token that changes with it."""
        g = self.g
        if not g:
            return None, None
        k = g["k"]
        if k == "stroke":
            return (self.l, lambda l: self.doc.lay_stroke(l, g["ink"], g["op"])), ("s", id(g), len(g["op"]["pts"]))
        op = None
        if k in ("shape", "bend", "poly"):
            op = self._shape_op({"shape": self.tool, "bend": "curve", "poly": "poly"}[k], g["pts"], g["c"])
        elif k == "grad":
            op = dict(t="grad", pts=g["pts"], c=list(self.c), c2=list(self.c2), l=self.l)
        elif k == "move":
            (a, b), op = g["pts"], None
            op = dict(t="move", dx=round(b[0] - a[0]), dy=round(b[1] - a[1]), copy=g["copy"], l=self.l)
        if not op:
            return None, None

        def paint(l):
            d = Doc.__new__(Doc)
            d.layers, d.sel, d.selref, d._selsurf, d.nid = [l], self.doc.sel, self.doc.selref, self.doc._selsurf, 0
            try:
                d.apply(op)
            except (ValueError, pg.error):
                pass
        return (self.l, paint), (k, str(g["pts"]), self.sizes.get(self.tool), self.fillmode)

    def _send_live(self):
        g = self.g
        if not self.cb_live or not g or g["k"] != "stroke":
            return
        now, pts = pg.time.get_ticks(), g["op"]["pts"]
        if now - self.last_live < 60 or len(pts) == g["n"]:
            return
        h = {k: v for k, v in g["op"].items() if k != "pts"} if g["n"] == 0 else None
        self.cb_live(h, pts[g["n"]:g["n"] + 1500])
        g["n"] = min(len(pts), g["n"] + 1500)
        self.last_live = now


class Shared(Studio):
    """The mole: one canvas for everybody. Whoever has the turn draws one stroke, always with the same pen."""

    def __init__(self, on_op=None, on_live=None):
        super().__init__(False, None, None, on_live)
        self.send_op, self.sent = on_op, False

    def do(self, **o):
        o["c"] = list(o["c"])
        ink = Ink(o["tool"], o["s"], o["c"], "none", 0)
        ink.extend(o["pts"])
        self.live, self.sent = (o, ink), True    # it stays on screen until the host sends it back to everybody
        self.doc.version += 1
        self.send_op(o)

    def turn(self, ui, x, y, w, h, pen):
        """The canvas with the own pen in hand."""
        self.tool, self.c, self.alpha, self.sizes["brush"], self.sym = "brush", tuple(pen), 255, 14, "none"
        if self.sent:
            self.draw(ui, x, y, w, h)
        else:
            self._canvas(ui, x, y, w, h)
