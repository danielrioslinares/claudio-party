"""Draws everything the game shows: glowing lines, flat boxes, and lettering made of lines."""
import ctypes as C
import functools
import unicodedata

import numpy as np

from . import sdl

BLACK = (6, 8, 12)
WHITE = (255, 255, 255)
TEXT, QUIET, FAINT, RULE = (222, 229, 238), (138, 150, 168), (74, 86, 104), (30, 39, 52)
SHIP = (85, 246, 224)                                      # of the ship in the logo
NAMES = {"drums": "Drums", "bass": "Bass", "vocals": "Vocals", "piano": "Piano", "other": "Guitar & rest"}

# Letters on a grid 4 wide and 6 high. Each pair of digits is a point; a comma lifts the pen.
_O, _P = "103041453616050110", "06003041423303"
_GLYPHS = {
    "A": "0602204246,0444", "B": _P + ",3344453606", "C": "4130100105163645", "D": "06002042442606",
    "E": "40000646,0333", "F": "400006,0333", "G": "413010010516464323", "H": "0006,4046,0343",
    "I": "1030,2026,1636", "J": "4045361605", "K": "0006,400346", "L": "000646", "M": "0600224046",
    "N": "06004640", "O": _O, "P": _P, "Q": _O + ",2446", "R": _P + ",2346", "S": "413010010213334445361605",
    "T": "0040,2026", "U": "000516364540", "V": "002640", "W": "0016233640", "X": "0046,4006",
    "Y": "002340,2326", "Z": "00400646", "0": _O + ",3214", "1": "112026,1636", "2": "01103041420646",
    "3": "0110304142334445361605,3313", "4": "36300444", "5": "400003334445361605", "6": "4130100105163645443303",
    "7": "004016", "8": "13020110304142331304051636454433", "9": "0516364541301001021343",
    ".": "2526", ",": "2517", ":": "2223,2526", ";": "2223,2517", "!": "2023,2526", "?": "01103041422324,2526",
    "-": "1333", "–": "0343", "—": "0343", "_": "0646", "+": "0343,2125", "=": "0242,0444", "/": "0640", "\\": "0046",
    "|": "2026", "(": "30212536", ")": "10212516", "[": "30202636", "]": "10202616", "{": "30212536", "}": "10212516",
    "'": "2022", "’": "2022", "‘": "2022", '"': "1012,3032", "“": "1012,3032", "”": "1012,3032", "`": "1021",
    "*": "2125,0244,4204", "&": "460201102031320405162644", "%": "0640,0010110100,3545463635",
    "#": "1016,3036,0242,0444", "@": "4441301001051646,343212143444", "$": "413010010213334445361605,2026",
    "€": "4130100105163645,0232,0434", "<": "400346", ">": "004306", "×": "1135,3115", "°": "1030321210",
    "·": "2324", "•": "2324", "←": "0343,210325", "→": "0343,214325", "↑": "2026,022042", "↓": "2026,042644",
    "~": "03123443", "^": "022042", "¿": "45361605042322,2021", "¡": "2326,2021", "…": "0506,2526,4546",
}
_MARKS = {"\u0301": [(2, -.7, 3, -1.9)], "\u0300": [(2, -.7, 1, -1.9)], "\u0302": [(1, -.7, 2, -1.8), (2, -1.8, 3, -.7)],
          "\u0308": [(1, -1.4, 1, -.8), (3, -1.4, 3, -.8)], "\u0303": [(.6, -.9, 1.5, -1.5), (1.5, -1.5, 2.5, -.9), (2.5, -.9, 3.4, -1.5)],
          "\u0327": [(2, 6, 2.6, 6.8), (2.6, 6.8, 1.6, 7.6)], "\u030a": [(1.4, -1.6, 2.6, -1.6), (2.6, -1.6, 2.6, -.7), (2.6, -.7, 1.4, -.7), (1.4, -.7, 1.4, -1.6)],
          "\u030c": [(1, -1.8, 2, -.7), (2, -.7, 3, -1.8)], "\u0304": [(1, -1.2, 3, -1.2)], "\u0328": [(3, 6, 2.6, 6.9), (2.6, 6.9, 3.6, 7.5)]}
_SPELLED = {"Æ": "AE", "Œ": "OE", "ß": "SS", "ẞ": "SS", "Ø": "O", "Ł": "L", "Đ": "D", "Ð": "D", "Þ": "TH", "№": "NO", "©": "(C)", "®": "(R)", "™": "TM"}
_NARROW = set("I.,:;!'’‘|()[]{}·•`¡")
GAP = 1.75                                                 # between two letters, whose own width is 4


@functools.lru_cache(maxsize=4096)
def _layout(text):
    """The strokes of a line of text in grid units, and its width."""
    strokes, x, last = [], 0.0, 0.0                    # last: where the letter that an accent belongs to begins
    text = "".join(_SPELLED.get(c, c) for c in text.upper())
    for letter in unicodedata.normalize("NFD", text):
        if letter in _MARKS:
            strokes += [(a + last, b, c + last, d) for a, b, c, d in _MARKS[letter]]
            continue
        if letter.isspace():
            x += 3.4
            continue
        if unicodedata.combining(letter):
            continue
        glyph = _GLYPHS.get(letter, "1131361611")
        shift = 1 if letter in _NARROW else 0
        last = x - shift
        for line in glyph.split(","):
            points = [(int(line[i]) + last, int(line[i + 1])) for i in range(0, len(line), 2)]
            strokes += [(*a, *b) for a, b in zip(points, points[1:])]
        x += (2 if shift else 4) + GAP
    return np.array(strokes, np.float32).reshape(-1, 4), max(0.0, x - GAP)


def text_width(text, size):
    return _layout(text)[1] * size / 6


def shorten(text, size, width):
    """Cuts a text so that it fits, with three dots at the end."""
    if text_width(text, size) <= width:
        return text
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if text_width(text[:middle].rstrip() + "…", size) <= width:
            low = middle
        else:
            high = middle - 1
    return text[:low].rstrip() + "…"


# Places on the small picture that every shape is painted with
_PLAIN = np.array([(.02, .02), (.02, .1), (.1, .02), (.1, .1)], np.float32)
_ACROSS = np.array([(.22, 0), (.22, 1), (.28, 0), (.28, 1)], np.float32)
_HALF = np.array([(.75, .008), (.75, .492), (.992, .008), (.992, .492)], np.float32)


def _icon(size=64):
    """The ship on a dark square, for the title bar and the taskbar."""
    y, x = np.mgrid[0:size, 0:size].astype(np.float32) / size * 2 - 1
    corners = np.array([(0, -0.78), (0.56, 0.74), (0, 0.33), (-0.56, 0.74)], np.float32)
    away = np.full((size, size), 9.0, np.float32)
    for a, b in zip(corners, np.roll(corners, -1, axis=0)):                    # distance to the nearest of the four lines
        along = np.clip(((x - a[0]) * (b[0] - a[0]) + (y - a[1]) * (b[1] - a[1])) / ((b - a) ** 2).sum(), 0, 1)
        away = np.minimum(away, np.hypot(x - a[0] - along * (b[0] - a[0]), y - a[1] - along * (b[1] - a[1])))
    line = np.clip(1.6 - away * size / 2 / 2.4, 0, 1)[:, :, None]
    picture = np.array(BLACK) * (1 - line) + np.array(SHIP) * line
    return np.concatenate([picture, np.full((size, size, 1), 255.0)], axis=2).astype(np.uint8)


class Canvas:
    """Collects shapes during a frame and hands them to SDL3 in one go."""

    def __init__(self, title, width=None, height=None, fullscreen=False, driver=None):
        maximised = width is None
        if maximised:                                                          # the size it gets when it is made smaller
            room = sdl.Rect(0, 0, 1920, 1040)
            sdl.GetDisplayUsableBounds(sdl.GetPrimaryDisplay(), room)
            width = max(960, int(0.84 * min(room.w, room.h * 16 / 9)))
            height = int(width * 9 / 16)
        flags = sdl.RESIZABLE | sdl.HIGH_PIXEL_DENSITY | (sdl.FULLSCREEN if fullscreen else 0) | (sdl.MAXIMIZED if maximised else 0)
        self.window = sdl.CreateWindow(title.encode(), width, height, flags)
        self.renderer = sdl.CreateRenderer(self.window, driver) if self.window else None
        if not self.renderer:
            raise RuntimeError("The window could not be opened: " + sdl.GetError().decode())
        sdl.SetWindowMinimumSize(self.window, 960, 540)
        sdl.set_icon(self.window, _icon())
        sdl.SetRenderVSync(self.renderer, 1)
        self.fullscreen = fullscreen
        size = 64
        sheet = np.zeros((size, size, 4), np.float32)
        sheet[:, 0:8] = 1                                                      # plain
        across = np.linspace(-1, 1, size)
        sheet[:, 12:20] = (np.exp(-(across * 2.0) ** 2) - np.exp(-4))[:, None, None] / (1 - np.exp(-4))   # across a line
        y, x = np.mgrid[-1:1:32j, -1:1:32j]
        sheet[:32, 32:] = np.clip(np.exp(-(x * x + y * y) * 4) - np.exp(-4), 0, 1)[:, :, None]            # a soft dot
        self.texture = sdl.CreateTexture(self.renderer, sdl.ABGR8888, 0, size, size)
        pixels = np.ascontiguousarray((np.clip(sheet, 0, 1) * 255).astype(np.uint8))
        sdl.UpdateTexture(self.texture, None, pixels.ctypes.data, size * 4)
        sdl.SetTextureBlendMode(self.texture, sdl.PREMULTIPLIED)
        sdl.SetTextureScaleMode(self.texture, 1)
        self._order = np.zeros(0, np.int32)
        self._parts = []
        self.zoom = 1.0                                                        # of everything drawn in this frame
        self._words = {}                                                       # lettering that has been drawn before
        self.begin()

    # -------------------------------------------------------------------------------- frame
    def begin(self):
        w, h, a, b = C.c_int(), C.c_int(), C.c_int(), C.c_int()
        sdl.GetRenderOutputSize(self.renderer, w, h)
        sdl.GetWindowSize(self.window, a, b)
        self.w, self.h = max(1, w.value), max(1, h.value)
        self.density = self.w / max(1, a.value)                                # mouse positions to pixels
        self.u = self.h / 1080                                                 # one "design pixel"
        self._parts.clear()
        self.zoom = 1.0

    def end(self):
        sdl.SetRenderDrawColor(self.renderer, *BLACK, 255)
        sdl.RenderClear(self.renderer)
        if self._parts:
            # Place, colour and spot on the texture side by side, so all have the same step from corner to corner:
            # SDL's software renderer (3.4) takes the colours' step for the texture too, and would read past the end
            corners = np.empty((sum(len(p[0]) for p in self._parts), 8), np.float32)
            for part, a, b in ((0, 0, 2), (1, 2, 6), (2, 6, 8)):
                np.concatenate([p[part] for p in self._parts], out=corners[:, a:b])
            if self.zoom != 1.0:
                middle = np.array([self.w / 2, self.h / 2], np.float32)
                corners[:, :2] = (corners[:, :2] - middle) * self.zoom + middle
            quads = len(corners) // 4
            if len(self._order) < quads * 6:
                first = np.arange(max(quads, 4096), dtype=np.int32)[:, None] * 4
                self._order = (first + np.array([0, 1, 2, 2, 1, 3], np.int32)).ravel()
            for a in range(0, quads, 16000):                                   # keeps every single request modest
                n = min(16000, quads - a)
                at = corners.ctypes.data + a * 4 * 32
                sdl.RenderGeometryRaw(self.renderer, self.texture, at, 32, at + 8, 32, at + 24, 32,
                                      n * 4, self._order.ctypes.data, n * 6, 4)

    def show(self):
        sdl.RenderPresent(self.renderer)

    def set_fullscreen(self, on):
        self.fullscreen = bool(on)
        sdl.SetWindowFullscreen(self.window, self.fullscreen)

    # -------------------------------------------------------------------------------- shapes
    def _add(self, corners, colour, alpha, uv, light):
        """corners: (n, 4, 2). `light` adds to what is below instead of covering it."""
        n = len(corners)
        if n == 0:
            return
        rgba = np.empty((n, 4, 4), np.float32)
        alpha = np.asarray(alpha, np.float32).reshape(-1, 1)
        rgba[:, :, :3] = (np.asarray(colour, np.float32).reshape(-1, 3) * (alpha / 255))[:, None, :]
        rgba[:, :, 3] = 0 if light else alpha
        spots = np.empty((n, 4, 2), np.float32)
        spots[:] = uv
        self._parts.append((corners.reshape(-1, 2), rgba.reshape(-1, 4), spots.reshape(-1, 2)))

    def boxes(self, x, y, w, h, colour, alpha=1.0, light=False):
        """Flat rectangles. Every argument can be one value or an array."""
        x, y, w, h = (np.asarray(v, np.float32) for v in (x, y, w, h))
        corners = np.empty((max(1, x.size, y.size, w.size, h.size) if min(x.size, y.size, w.size, h.size) else 0, 4, 2), np.float32)
        corners[:, 0, 0] = corners[:, 1, 0] = x
        corners[:, 2, 0] = corners[:, 3, 0] = x + w
        corners[:, 0, 1] = corners[:, 2, 1] = y
        corners[:, 1, 1] = corners[:, 3, 1] = y + h
        self._add(corners, colour, alpha, _PLAIN, light)

    def quads(self, corners, colour, alpha=1.0):
        """Flat shapes with any four corners: (n, 4, 2), in the order top left, bottom left, top right, bottom right."""
        self._add(np.asarray(corners, np.float32), colour, alpha, _PLAIN, False)

    def _corners(self, x, y, w, h):
        x, y, w, h = np.broadcast_arrays(*(np.atleast_1d(np.asarray(v, np.float32)) for v in (x, y, w, h)))
        return np.stack([np.stack([x, y], 1), np.stack([x, y + h], 1), np.stack([x + w, y], 1), np.stack([x + w, y + h], 1)], 1)

    def _shaded(self, corners, rgb, alpha, uv=_PLAIN, light=False):
        """Like _add, with a colour (n, 4, 3) and an alpha (n, 4) for every corner."""
        n = len(corners)
        if n == 0:
            return
        rgba = np.empty((n, 4, 4), np.float32)
        rgba[:, :, :3] = rgb * (alpha[:, :, None] / 255)
        rgba[:, :, 3] = 0 if light else alpha
        spots = np.empty((n, 4, 2), np.float32)
        spots[:] = uv
        self._parts.append((corners.reshape(-1, 2), rgba.reshape(-1, 4), spots.reshape(-1, 2)))

    def fade(self, x, y, w, h, colour, first, last, across=False):
        """Rectangles that fade from top to bottom, or from left to right."""
        corners = self._corners(x, y, w, h)
        n = len(corners)
        rgb = np.empty((n, 4, 3), np.float32)
        rgb[:] = np.asarray(colour, np.float32).reshape(-1, 1, 3)
        first, last = np.broadcast_to(np.asarray(first, np.float32), n), np.broadcast_to(np.asarray(last, np.float32), n)
        alpha = np.stack([first, first, last, last] if across else [first, last, first, last], 1)
        self._shaded(corners, rgb, alpha)

    def halo(self, x, y, w, h, colour, alpha, reach):
        """Soft light around rectangles: it goes under them."""
        x, y, w, h = np.broadcast_arrays(*(np.atleast_1d(np.asarray(v, np.float32)) for v in (x, y, w, h)))
        n = len(x)
        if n == 0:
            return
        colour = np.broadcast_to(np.asarray(colour, np.float32).reshape(-1, 3), (n, 3))
        alpha = np.broadcast_to(np.asarray(alpha, np.float32), n)
        r, a, m, b, t, c, d = reach, .508, .75, .992, .008, .25, .492          # places on the soft dot
        for left, wide, u0, u1 in ((x - r, r, a, m), (x, w, m, m), (x + w, r, m, b)):
            for top, high, v0, v1 in ((y - r, r, t, c), (y, h, c, c), (y + h, r, c, d)):
                self._add(self._corners(left, top, wide, high), colour, alpha, [(u0, v0), (u0, v1), (u1, v0), (u1, v1)], True)

    def rainbow(self, x, y, w, h, phase, lift=0.0, alpha=1.0):
        """Rectangles whose colour flows through the rainbow. lift: 0 to 1 towards white."""
        x, y, w, h = np.broadcast_arrays(*(np.atleast_1d(np.asarray(v, np.float32)) for v in (x, y, w, h)))
        if len(x) == 0:
            return
        pieces = 5
        cuts = np.arange(pieces + 1, dtype=np.float32) / pieces
        hue = phase + cuts * 0.8
        lift = np.broadcast_to(np.asarray(lift, np.float32), len(x))[:, None, None]
        edge = np.clip(np.abs((hue[:, None] + np.array([0, 2 / 3, 1 / 3])) % 1 * 6 - 3) - 1, 0, 1)
        colours = 255 * (0.25 + 0.75 * edge)                                   # (pieces + 1, 3)
        for k in range(pieces):
            corners = self._corners(x + w * cuts[k], y, w / pieces, h)
            rgb = np.empty((len(x), 4, 3), np.float32)
            rgb[:, :2], rgb[:, 2:] = colours[k], colours[k + 1]
            rgb += (255 - rgb) * lift
            self._shaded(corners, rgb, np.broadcast_to(np.asarray(alpha, np.float32).reshape(-1, 1), (len(x), 4)).astype(np.float32))

    def lines(self, strokes, width, colour, alpha=1.0, glow=0.0):
        """strokes: (n, 4) with both ends of every line. `glow` adds a soft halo."""
        strokes = np.asarray(strokes, np.float32).reshape(-1, 4)
        if len(strokes) == 0:
            return
        a, b = strokes[:, :2], strokes[:, 2:]
        along = b - a
        length = np.hypot(along[:, 0], along[:, 1])[:, None]
        along = np.where(length > 1e-4, along / np.maximum(length, 1e-4), np.array([1, 0], np.float32))
        side = np.empty_like(along)
        side[:, 0], side[:, 1] = -along[:, 1], along[:, 0]

        def quads(p, q, r, t):
            corners = np.empty((len(p), 4, 2), np.float32)
            corners[:, 0], corners[:, 1], corners[:, 2], corners[:, 3] = p, q, r, t
            return corners

        if glow > 0:                                                           # a halo with round ends
            reach = width * 5.0
            s, e = side * reach, along * reach
            shine = np.asarray(alpha) * 0.30 * glow
            self._add(quads(a + s, a - s, b + s, b - s), colour, shine, _ACROSS, True)
            self._add(quads(a + s, a - s, a - e + s, a - e - s), colour, shine, _HALF, True)
            self._add(quads(b + s, b - s, b + e + s, b + e - s), colour, shine, _HALF, True)
        half = width * 1.25 + 0.35
        if width > 3.5:                                                        # thick lines get round ends, so corners close
            s, e = side * half, along * half
            self._add(quads(a + s, a - s, b + s, b - s), colour, alpha, _ACROSS, False)
            self._add(quads(a + s, a - s, a - e + s, a - e - s), colour, alpha, _HALF, False)
            self._add(quads(b + s, b - s, b + e + s, b + e - s), colour, alpha, _HALF, False)
        else:
            s, e = side * half, along * width * 0.5
            self._add(quads(a - e + s, a - e - s, b + e + s, b + e - s), colour, alpha, _ACROSS, False)

    def dots(self, x, y, size, colour, alpha=1.0):
        x, y, r = np.broadcast_arrays(*(np.atleast_1d(np.asarray(v, np.float32)) for v in (x, y, size)))
        corners = np.stack([np.stack([x - r, y - r], 1), np.stack([x - r, y + r], 1), np.stack([x + r, y - r], 1), np.stack([x + r, y + r], 1)], 1)
        self._add(corners, colour, alpha, [(.508, .008), (.508, .492), (.992, .008), (.992, .492)], True)

    def text(self, text, x, y, size, colour=TEXT, align="left", alpha=1.0, width=None, glow=0.0, weight=1.0, squeeze=1.0):
        """Lettering whose capitals are `size` pixels high, with (x, y) at the top of the letters.
        A text wider than `width` is made smaller, down to `squeeze` times its size, and then cut."""
        text = str(text)
        if width is not None:
            size *= max(squeeze, min(1.0, width / max(1.0, text_width(text, size))))
            text = shorten(text, size, width + 0.5)
        strokes, wide = _layout(text)
        scale = size / 6
        left = x - wide * scale * {"left": 0, "centre": 0.5, "right": 1}[align]
        if len(strokes):
            key = (text, size, tuple(colour), alpha, glow, weight)
            word = self._words.get(key)
            if word is None:
                if len(self._words) > 3000:
                    self._words.clear()
                others, self._parts = self._parts, []
                self.lines(strokes * scale, max(1.0, size * 0.085) * weight, colour, alpha, glow)
                word = self._words[key] = tuple(np.concatenate(p) for p in zip(*self._parts))
                self._parts = others
            self._parts.append((word[0] + np.array([left, y], np.float32), word[1], word[2]))
        return wide * scale
