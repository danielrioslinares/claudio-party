"""Everything hand-drawn. Each picture is drawn twice with slightly different
wobble; swapping the two makes the paper look alive.

Shapes are lists of points in "design" units (the window is 1440 x 900 of them)."""
import math
import os

from .cast import CAST, star
from .geometry import fill_triangles, stroke_triangles
from .sdl import Pic
from .shapes import box, curve, line, oval, rounded

FONT = os.path.join(os.path.dirname(__file__), "assets", "GochiHand-Regular.ttf")
MOVE = 0.5                               # how much the two drawings differ: 0 is still, 1 is wild

DAY = dict(paper="#f7fafc", rule="#c3d9ec", margin="#f2a0a0", ink="#1d3a9e", card="#ffffff",
           red="#ff9a9a", blue="#9accff", gold="#ffe45c", green="#a4e8a4", wild="#d9c2ff",
           orange="#ffcf9e", pink="#ff9ec4", felt="#cdeed9", redink="#c62828", blueink="#1f7fd1",
           goldink="#c98a00", hi="#ffe45c", onhi="#1d3a9e", peach="#ffdcc2", brown="#cf9a6b", grey="#d5dbe8", coal="#454d73")
NIGHT = dict(paper="#161a2b", rule="#272e4a", margin="#6e3546", ink="#e6ecff", card="#20263d",
             red="#ab3a49", blue="#2c62ad", gold="#8d6a12", green="#2b7749", wild="#6a4db0",
             orange="#a35a26", pink="#a83d72", felt="#1d3a38", redink="#ff8585", blueink="#6cc0ff",
             goldink="#ffd23f", hi="#ffd23f", onhi="#161a2b", peach="#8f6149", brown="#5d3b26", grey="#5a6486", coal="#0b0e18")
SUITS = ("red", "blue", "gold", "green", "wild")


# ---------------------------------------------------------------- shapes
def symbol(s, r, x=0, y=0):
    p = {"red": [(0, -r), (r, r * .8), (-r, r * .8), (0, -r)],
         "gold": [(-r * .85, -r * .85), (r * .85, -r * .85), (r * .85, r * .85), (-r * .85, r * .85), (-r * .85, -r * .85)],
         "green": [(0, -r * 1.15), (r, 0), (0, r * 1.15), (-r, 0), (0, -r * 1.15)],
         "wild": [(0, -r * 1.2), (r * .35, -r * .35), (r * 1.2, 0), (r * .35, r * .35), (0, r * 1.2),
                  (-r * .35, r * .35), (-r * 1.2, 0), (-r * .35, -r * .35), (0, -r * 1.2)]}.get(s)
    return line(*[(a + x, b + y) for a, b in p]) if p else oval(x, y, r)


def scribble(w, h, step=9):
    pts, y, g = [(-w / 2 + 8, -h / 2 + 12)], -h / 2 + 12, 1
    while y < h / 2 - 13:
        y += step
        pts.append((g * (w / 2 - 8), y))
        g = -g
    return line(*pts)


def wobble(pts, seed, amp, frame=0):
    """Shaky hand. The second drawing (frame 1) goes only part of the way to a different shake."""
    if frame:
        a, b = wobble(pts, seed, amp), wobble(pts, seed + 1.37, amp)
        return [(x + (u - x) * MOVE, y + (v - y) * MOVE) for (x, y), (u, v) in zip(a, b)]
    s = math.sin
    return [(x + amp * (s(x * .061 + seed * 7.1 + y * .023) + s(y * .087 + seed * 3.3)) / 1.5,
             y + amp * (s(y * .053 + seed * 5.7 + x * .029) + s(x * .079 + seed * 2.1)) / 1.5) for x, y in pts]


FRINGE = curve((-34, -10), (-24, -40), (4, -47), (28, -37), (35, -10), (22, -16), (12, -26), (2, -14), (-10, -25), (-20, -13), (-34, -10))
BOWL = curve((-34, -8), (-30, -32), (0, -43), (30, -32), (34, -8), (18, -20), (0, -24), (-18, -20), (-34, -8))

# Every list below has as many entries as looks.PARTS says.
HEADS = (oval(0, 0, 35), oval(0, 1, 31, 38), oval(0, 2, 40, 32), rounded(34, 34, .55),
         curve((0, -35), (22, -29), (31, -8), (27, 14), (12, 32), (0, 38), (-12, 32), (-27, 14), (-31, -8), (-22, -29), (0, -35), (8, -34)))
SKINS = ("card", "peach", "brown", "gold", "green", "blue", "wild", "pink", "orange")
COLOURS = ("red", "blue", "gold", "green", "wild", "orange", "pink", "brown", "card", "ink")

# an open hand, pointing up, for touching a J
PALM = curve((-10, 31), (-11, 17), (-20, 8), (-22, 0), (-17, -2), (-10, 5), (-12, -15), (-9, -21), (-5, -16), (-4, -4), (-4, -22), (0, -29), (4, -22), (4, -4),
             (6, -18), (10, -23), (12, -17), (11, -1), (14, -11), (18, -14), (19, -8), (15, 9), (12, 18), (11, 31), (-10, 31))
# the cap of a jester, for the J: (shape, colour)
CAP = ((curve((-19, 0), (-27, -18), (-42, -16), (-36, -30), (-14, -30), (0, -2), (-19, 0)), "gold"),
       (curve((19, 0), (27, -18), (42, -16), (36, -30), (14, -30), (0, -2), (19, 0)), "blue"),
       (curve((-17, 0), (-15, -24), (0, -45), (15, -24), (17, 0), (0, -5), (-17, 0)), "pink"),
       (oval(-43, -12, 5), "card"), (oval(43, -12, 5), "card"), (oval(0, -48, 5), "card"))

# the night, for the card that turns the lights off
MOON = oval(-3, 0, 23, 23, .8, 5.5) + oval(7, -3, 19, 19, 5.25, 1.05)
NIGHT_SKY = ((oval(0, 0, 38), "coal"), (MOON + MOON[:2], "gold"), (star(17, -12, 6), "gold"), (star(19, 11, 4.5), "gold"))

# eyes: (white of the eyes, lines over them)
EYES = (((oval(-12, -1, 8), oval(12, -1, 8)), ()),
        ((oval(-13, -1, 11), oval(13, -1, 11)), ()),
        ((oval(-11, -1, 6), oval(11, -1, 6)), ()),
        ((oval(-12, -1, 9), oval(12, -1, 9)), (line((-22, -5), (-3, -5)), line((3, -5), (22, -5)))),
        ((oval(-12, -1, 8), oval(12, -1, 8)), (line((-18, -7), (-23, -12)), line((-13, -9), (-15, -15)), line((18, -7), (23, -12)), line((13, -9), (15, -15)))),
        ((oval(-12, 0, 8), oval(12, 0, 8)), (line((-23, -14), (-5, -7)), line((23, -14), (5, -7)))),
        ((oval(-13, -1, 11), oval(12, 0, 6)), ()),
        ((oval(-12, 0, 8), oval(12, 0, 8)), (curve((-20, -13), (-12, -18), (-4, -14)), curve((4, -14), (12, -18), (20, -13)))))
# mouth: (lines, solid shapes)
MOUTHS = ((((curve((-10, 16), (0, 21), (12, 14))),), ()),
          ((line((-10, 18), (10, 17)),), ()),
          ((curve((-9, 17), (2, 20), (11, 12)),), ()),
          ((), (curve((-13, 13), (0, 15), (13, 13), (9, 23), (0, 27), (-9, 23), (-13, 13)),)),
          ((curve((-12, 15), (0, 19), (12, 14)), curve((1, 18), (2, 27), (7, 27), (9, 17))), ()),
          ((oval(1, 19, 5, 6),), ()),
          ((curve((-13, 13), (0, 15), (13, 13), (9, 22), (0, 25), (-9, 22), (-13, 13)), curve((-11, 18), (0, 20), (11, 18)), line((-4, 14), (-4, 24)), line((4, 14), (4, 24))), ()),
          ((curve((-12, 19), (-6, 14), (0, 19), (6, 14), (12, 19)),), ()))
# hair: (behind the head, in front)
HAIR = (((), ()),
        ((), (FRINGE,)),
        ((), (BOWL,)),
        ((), (line((-34, -6), (-30, -34), (-21, -20), (-15, -44), (-7, -24), (0, -47), (8, -24), (17, -44), (22, -21), (35, -30), (32, -6), (16, -20), (-16, -20), (-34, -6)),)),
        ((curve((-34, 42), (-44, 16), (-38, -14), (0, -46), (38, -14), (44, 16), (34, 42), (0, 34), (-34, 42)),), (BOWL,)),
        ((), (curve((-3, -33), (-7, -46), (-17, -50), (-14, -40), (-3, -33)), curve((1, -33), (3, -49), (15, -56), (13, -42), (1, -33)))),
        ((), tuple(oval(33 * math.cos(a), 33 * math.sin(a) - 4, 10) for a in (3.35, 3.85, 4.3, 4.71, 5.12, 5.57, 6.07))),
        ((), (curve((-8, -29), (-12, -48), (-5, -61), (6, -60), (12, -45), (9, -29), (0, -25), (-8, -29)),)),
        ((oval(0, -47, 13),), (FRINGE,)),
        ((oval(-43, 8, 10, 19), oval(43, 8, 10, 19)), (BOWL,)),
        ((), (curve((-35, -4), (-34, -30), (-14, -45), (16, -45), (36, -28), (35, -4), (30, -18), (8, -34), (-12, -20), (-26, -18), (-35, -4)),)))
# hat: (shape, colour or None for the player's)
HATS = ((),
        ((line((-28, -27), (-24, -56), (-9, -37), (1, -60), (11, -37), (26, -56), (28, -27), (-28, -27)), None),),
        ((curve((-31, -19), (-26, -40), (0, -49), (26, -40), (31, -19), (0, -22), (-31, -19)), None), (line((-42, -19), (42, -19)), "line")),
        ((curve((-30, -16), (-46, -28), (-28, -40), (-15, -55), (0, -50), (15, -55), (28, -40), (46, -28), (30, -16), (0, -25), (-30, -16)), None), (oval(0, -38, 5), "card")),
        ((curve((-35, -15), (-31, -38), (0, -51), (31, -38), (35, -15), (0, -21), (-35, -15)), None), (curve((-33, -23), (0, -30), (33, -23)), "line"), (oval(0, -55, 7), "card")),
        ((line((-26, -26), (-27, -66), (27, -66), (26, -26), (-26, -26)), None), (line((-26, -36), (26, -36)), "line"), (rounded(40, 4, .6), None)),
        ((line((-22, -28), (1, -68), (23, -28), (-22, -28)), None), (line((-14, -41), (15, -35)), "line"), (line((-7, -54), (8, -50)), "line"), (oval(1, -69, 5), "card")),
        ((curve((-27, -29), (-14, -48), (-9, -66), (10, -70), (4, -60), (16, -46), (27, -29), (0, -24), (-27, -29)), None), (oval(0, -27, 43, 6), None)),
        ((line((-33, -13), (-36, -47), (-11, -34), (-33, -13)), None), (line((33, -13), (36, -47), (11, -34), (33, -13)), None)),
        ((oval(-14, -52, 8, 21), None), (oval(14, -52, 8, 21), None), (oval(-14, -51, 3, 13), "pink"), (oval(14, -51, 3, 13), "pink")),
        ((curve((-24, -34), (-38, -46), (-26, -62), (-10, -60), (2, -70), (14, -61), (30, -62), (38, -46), (24, -34), (-24, -34)), None), (line((-25, -22), (-25, -36), (25, -36), (25, -22), (-25, -22)), None)),
        ((curve((-38, -2), (-34, -32), (0, -46), (34, -32), (38, -2)), "line"), (oval(-38, 3, 8, 13), None), (oval(38, 3, 8, 13), None)),
        ((curve((-36, -12), (0, -24), (36, -12), (34, -22), (0, -34), (-34, -22), (-36, -12)), None), (line((34, -18), (50, -26), (47, -14), (36, -16)), None)))
# extra: (shape, colour; None: just a line; "ink": solid)
EXTRAS = ((),
          ((curve((-1, 0), (-7, 9), (1, 11)), None),),
          ((oval(-13, -1, 14, 12), None), (oval(13, -1, 14, 12), None), (line((-27, -3), (-35, -7)), None), (line((27, -3), (35, -7)), None)),
          ((curve((0, 10), (-9, 7), (-20, 13), (-9, 14), (0, 12), (9, 14), (20, 13), (9, 7), (0, 10)), "ink"),),
          ((curve((-33, 8), (-20, 12), (-12, 27), (0, 24), (12, 27), (20, 12), (33, 8), (27, 32), (0, 47), (-27, 32), (-33, 8)), "hair"),),
          tuple((oval(x, y, 1.3), None) for x, y in ((-24, 9), (-19, 13), (-26, 15), (24, 9), (19, 13), (26, 15))),
          ((oval(-23, 11, 6, 4), "pink"), (oval(23, 11, 6, 4), "pink")),
          ((oval(13, -1, 14), None), (curve((26, 5), (31, 18), (28, 34)), None)),
          ((line((14, 13), (28, 5), (31, 11), (17, 19), (14, 13)), "peach"), (line((21, 9), (24, 15)), None)))


# giggle: eyes that look up, and a hand over the middle of a smile
UP_EYES = (oval(-13, -7, 9), oval(13, -7, 9))
HAND = curve((9, 51), (5, 41), (-3, 33), (-9, 21), (-8, 15), (-2, 15), (-1, 20), (-3, 11), (0, 6), (5, 8), (7, 14),
             (6, 7), (9, 3), (14, 6), (15, 14), (16, 9), (19, 6), (23, 9), (25, 23), (23, 36), (26, 45), (9, 51))


TEETH = curve((-29, 7), (-15, 9), (0, 10), (15, 9), (29, 7), (22, 24), (0, 32), (-22, 24), (-29, 7))


def emote_shapes(emote):
    """-> skin colour, ink lines, solid ink, extra lines, their colour"""
    closed = [curve((-20, -4), (-13, 3), (-6, -4)), curve((6, -4), (13, 3), (20, -4))]
    if emote == "laugh":
        return ("gold", [curve((-20, 0), (-13, -8), (-6, 0)), curve((6, 0), (13, -8), (20, 0))],
                [curve((-15, 7), (0, 9), (15, 7), (11, 21), (0, 26), (-11, 21), (-15, 7))],
                [curve((-26, 2), (-33, 10), (-28, 15), (-24, 10), (-26, 2)), curve((26, 2), (33, 10), (28, 15), (24, 10), (26, 2))], "blueink")
    if emote == "rage":
        return ("red", [line((-23, -13), (-6, -5)), line((23, -13), (6, -5)), line((-14, 20), (-8, 13), (-2, 20), (4, 13), (10, 20), (15, 13))],
                [oval(-12, 2, 4), oval(12, 2, 4)],
                [curve((-46, -22), (-54, -30), (-46, -38), (-54, -48)), curve((46, -22), (54, -30), (46, -38), (54, -48))], "redink")
    if emote == "cry":
        return ("blue", closed + [curve((-10, 23), (0, 14), (10, 23))], [],
                [line((-16, 6), (-17, 32)), line((-10, 6), (-10, 34)), line((16, 6), (17, 32)), line((10, 6), (10, 34))], "blueink")
    if emote == "shock":
        return ("card", [oval(-13, -2, 11), oval(13, -2, 11), oval(0, 21, 6, 8)], [oval(-13, -2, 2.4), oval(13, -2, 2.4)],
                [line((-45, -14), (-55, -20)), line((-46, 0), (-57, 0)), line((45, -14), (55, -20)), line((46, 0), (57, 0))], "redink")
    if emote == "cool":
        return ("green", [line((-34, -9), (34, -9)), curve((-6, 18), (6, 19), (15, 11))],
                [line((-25, -8), (-3, -8), (-6, 5), (-20, 6), (-25, -8)), line((3, -8), (25, -8), (20, 6), (6, 5), (3, -8))], [], "ink")
    if emote == "saint":
        return "card", closed + [curve((-7, 13), (0, 17), (7, 13))], [], [oval(0, -78, 26, 7)], "goldink"
    if emote == "devil":
        return ("wild", [line((-23, -12), (-5, -4)), line((23, -12), (5, -4)), curve((-17, 9), (-9, 19), (0, 22), (9, 19), (17, 9)), line((-17, 9), (17, 9)),
                         line((-9, 10), (-7, 18)), line((0, 10), (0, 21)), line((9, 10), (7, 18))],
                [oval(-12, 0, 4), oval(12, 0, 4), curve((-31, -22), (-45, -34), (-42, -55), (-33, -40), (-20, -33), (-31, -22)), curve((31, -22), (45, -34), (42, -55), (33, -40), (20, -33), (31, -22))], [], "ink")
    if emote == "teeth":                                     # not one of the nine: for somebody who is immune. In their own colour
        return (None, [line((-21, -6), (-5, -2)), line((21, -6), (5, -2)), curve((-25, 15), (0, 20), (25, 15)), *(line((x, 9), (x, 30 - abs(x) / 2)) for x in (-16, -8, 0, 8, 16))],
                [oval(-12, 1, 3.4), oval(12, 1, 3.4)], [], "ink")
    if emote == "giggle":
        return ("pink", [curve((-22, -20), (-14, -24), (-6, -21)), curve((6, -21), (14, -24), (22, -20)), curve((-24, 7), (-17, 17), (-6, 22), (6, 22), (17, 17), (24, 7)),
                         curve((-27, 9), (-24, 6), (-20, 5)), curve((27, 9), (24, 6), (20, 5))],
                [oval(-12, -10.5, 4.6), oval(14, -10.5, 4.6)], [], "ink")
    return ("blue", closed + [oval(2, 17, 4, 5)], [],                                                # sleep
            [line((28, -44), (38, -44), (28, -33), (38, -33)), line((42, -64), (55, -64), (42, -50), (55, -50))], "blueink")


# ---------------------------------------------------------------- pen
class Pen:
    """Draws sprites for the current window scale and theme, and remembers them."""

    def __init__(self, screen):
        self.screen = screen
        self.scale, self.night, self.c = 1.0, False, {}
        self.cache = {}
        self.frame = 0

    def setup(self, scale, night):
        if (scale, night) != (self.scale, self.night) or not self.c or len(self.cache) > 4000:
            self.scale, self.night = scale, night
            self.c = {k: tuple(bytes.fromhex(v[1:])) for k, v in (NIGHT if night else DAY).items()}
            self.forget()

    def forget(self):
        self.cache.clear()
        self.screen.free()

    # -- raw strokes on an oversized canvas; (cx, cy) is the design-space origin
    def stroke(self, pts, k, cx, cy, width, colour):
        self.screen.triangles(stroke_triangles([((x + cx) * k, (y + cy) * k) for x, y in pts], width * k), colour)

    def fill(self, pts, k, cx, cy, colour):
        self.screen.triangles(fill_triangles([((x + cx) * k, (y + cy) * k) for x, y in pts]), colour)

    def sprite(self, key, w, h, zoom, paint, frames=2, rim="ink"):
        """paint(k, wob) draws in design units; wob(shape, amp) adds this frame's wobble."""
        key = (key, round(zoom, 2))
        if key not in self.cache:
            seed = sum(ord(ch) * (i + 1) for i, ch in enumerate(str(key[0]))) % 97 * .37
            size = (max(1, round(w * zoom * self.scale)), max(1, round(h * zoom * self.scale)))
            times = 4
            k = size[0] * times / w
            self.cache[key] = [self.screen.picture(*size, lambda f=f: paint(k, lambda p, a: wobble(p, seed, a, f)), times, self.c[rim])
                               for f in range(frames)]
        return self.cache[key]

    # -- things
    def card(self, card, zoom=1.0):
        c, v, col = card["c"], card["v"], card.get("col") or card["c"]
        joker, dark = "j" in card, "dark" in card

        def paint(k, wob):
            cx, cy = 62, 87
            edge = wob(box(116, 166), 2)
            self.fill(edge, k, cx, cy, self.c["card"])
            self.stroke(wob(scribble(116, 166), 2), k, cx, cy, 11, self.c[c])
            self.stroke(edge, k, cx, cy, 4, self.c["ink"])
            ink = [symbol(c, 11, -38, 63)]
            if col != c:                                   # a wild card on the pile: purple, with the chosen colour inside
                blob = wob(oval(0, 0, 41), 2)
                self.fill(blob, k, cx, cy, self.c[col])
                self.stroke(blob, k, cx, cy, 4, self.c["ink"])
                ink.append(symbol(col, 11, 38, -62))
            if v == "rev":
                ink += [line((-28, -14), (22, -14)), line((8, -28), (24, -14), (8, 0)), line((28, 16), (-22, 16)), line((-8, 2), (-24, 16), (-8, 30))]
            elif v == "skip":
                ink += [oval(0, 0, 28), line((-19, 20), (19, -20))]
            for q in ink:
                self.stroke(wob(q, 1.6), k, cx, cy, 4, self.c["ink"])
            if joker:                                      # a J in a jester's cap, and the number in two corners
                for q, colour in CAP:
                    q = wob([(x * .84, y * .84 - 20) for x, y in q], 1.2)
                    self.fill(q, k, cx, cy, self.c[colour])
                    self.stroke(q, k, cx, cy, 3, self.c["ink"])
                self.screen.stamp("J", 92 * k, self.c["ink"], cx * k, (cy + 19) * k)
            for q, colour in NIGHT_SKY if dark else ():
                q = wob(q, 1)
                self.fill(q, k, cx, cy, self.c[colour])
                self.stroke(q, k, cx, cy, 3, self.c["ink"])
            if joker or dark:
                self.screen.stamp(v, 36 * k, self.c["ink"], 13 * k, 3 * k, centred=False)
                self.screen.stamp(v, 36 * k, self.c["ink"], (cx + 39) * k, (cy + 60) * k)
            elif v not in ("rev", "skip"):
                self.screen.stamp(v, (46 if len(v) > 2 else 64) * k, self.c["ink"], cx * k, cy * k)
                self.screen.stamp(v, 27 * k, self.c["ink"], 13 * k, 6 * k, centred=False)
        return self.sprite("card%s%s%s%s" % (c, v, col, "j" * joker + "dark" * dark), 124, 174, zoom, paint)

    def hand(self, look, zoom=1.0):
        """The open hand of somebody with this look."""
        skin = CAST[look]["skin"]["colour"] if isinstance(look, str) else SKINS[look[1]]
        return self.shape("palm" + skin, 52, 72, [(PALM, 0, skin, True), (PALM, 3, "ink", False)], zoom)

    def back(self, kind=0, lit=False, zoom=1.0):
        def paint(k, wob):
            cx, cy = 23, 31
            edge = wob(box(38, 54), 1.3)
            self.fill(edge, k, cx, cy, self.c["hi" if lit else "card"])
            ink = self.c["onhi" if lit else "ink"]
            for q in (line((-13, -20), (13, 20)), line((13, -20), (-13, 20)), line((-13, 0), (13, 0)), line((0, -20), (0, 20))):
                self.stroke(wob(q, 1.3), k, cx, cy, 2.2, ink)
            self.stroke(edge, k, cx, cy, 2.8, self.c["ink"])
        return self.sprite("back%d%s" % (kind % 4, lit), 46, 62, zoom, paint)

    def face(self, look, emote, zoom=1.0):
        """-> picture, and where its pupils go. look: see looks.py, or the key of somebody in cast.py"""
        if isinstance(look, str):
            return self.character(look, emote, zoom)
        head, skin, eyes, mouth, hair, hair_colour, hat, hat_colour, extra = look
        whites, over = EYES[eyes]
        ink, solid = MOUTHS[mouth]
        ink, solid, more, more_colour = list(ink) + list(over), list(solid), [], "ink"
        skin = SKINS[skin]
        if emote:
            skin, ink, solid, more, more_colour = emote_shapes(emote)
            whites = UP_EYES if emote == "giggle" else ()
        hc, tc = COLOURS[hair_colour], COLOURS[hat_colour]

        def paint(k, wob):
            cx, cy, i = 60, 96, self.c["ink"]

            def shape(q, colour, width=3.4, amp=1.8):
                q = wob(q, amp)
                self.fill(q, k, cx, cy, self.c[colour])
                self.stroke(q, k, cx, cy, width, self.c["card"] if colour == "ink" and amp > 1.5 else i)   # dark hair needs a light edge
            behind, front = HAIR[hair]
            for q in behind:
                shape(q, hc)
            shape(HEADS[head], skin)
            for q, c in EXTRAS[extra]:
                if c == "hair":
                    shape(q, hc if hc != skin else "ink")
                elif c and c != "ink":
                    shape(q, c, 2)
            for q in whites:
                shape(q, "card", 3.4, 1.2)
            for q in solid:
                shape(q, "ink", 1.6, 1.2)
            for q in ink:
                self.stroke(wob(q, 1.4), k, cx, cy, 3.4, i)
            for q, c in EXTRAS[extra]:
                if c == "ink":
                    shape(q, c, 1.6, 1.2)
                elif not c and not (emote in ("cool", "shock") and extra in (2, 7)):
                    self.stroke(wob(q, 1.4), k, cx, cy, 2.8, i)
            for q in front:
                shape(q, hc)
            for q, c in HATS[hat]:
                if c == "line":
                    self.stroke(wob(q, 1.8), k, cx, cy, 3.4, self.c["card"] if tc == "ink" else i)
                else:
                    shape(q, c or tc)
            if emote == "giggle":
                shape(HAND, skin, 3.4, 1.2)
            for q in more:
                self.stroke(wob(q, 1.6), k, cx, cy, 3.4, self.c[more_colour])
        return self.sprite("face%s%s" % (look, emote or ""), 120, 150, zoom, paint), () if emote else ((-12, -1), (12, -1))

    def character(self, key, emote, zoom):
        """One of the computer players, see cast.py."""
        s = CAST[key]["skin"]
        colour, whites, ink, solid, more, more_colour = s["colour"], s["eyes"], s["ink"], s["solid"], (), "ink"
        if emote:
            colour, ink, solid, more, more_colour = emote_shapes(emote)
            colour = colour or s["colour"]
            whites = UP_EYES if emote == "giggle" else (TEETH,) if emote == "teeth" else ()

        def paint(k, wob):
            cx, cy = 60, 96

            def put(items):
                for q, how, *rest in items:
                    q, amp = wob(q, 1.5), 1.5
                    if how == "line":
                        c, width = rest or ("ink", 3)
                        self.stroke(q, k, cx, cy, width, self.c[c])
                    elif how == "flat":
                        self.fill(q, k, cx, cy, self.c[rest[0]])
                    elif how == "tube":
                        self.stroke(q, k, cx, cy, rest[1] + 6, self.c["ink"])
                        self.stroke(q, k, cx, cy, rest[1], self.c[colour if rest[0] == s["colour"] else rest[0]])
                    else:
                        self.fill(q, k, cx, cy, self.c[colour if how == s["colour"] else how])
                        self.stroke(q, k, cx, cy, 3.2, self.c["ink"])
            put(s["behind"])
            put(((s["head"], s["colour"]), *s["under"], *((q, "card") for q in whites), *(() if emote else s["calm"]), *((q, "ink") for q in solid), *((q, "line", "ink", 3.4) for q in ink)))
            put(s["front"])
            if emote not in ("cool", "shock"):
                put(s["glasses"])
            if emote == "giggle":
                put(((HAND, s["colour"]),))
            put((q, "line", more_colour, 3.4) for q in more)
        return self.sprite("cast %s %s" % (key, emote or ""), 120, 150, zoom, paint), () if emote else s["pupils"]

    def pupil(self, zoom=1.0):
        def paint(k, wob):
            self.fill(oval(0, 0, 3.8), k, 6, 6, self.c["ink"])
        return self.sprite("pupil", 12, 12, zoom, paint, 1)

    def panel(self, w, h, colour, edge="ink", width=3):
        w, h = round(w), round(h)

        def paint(k, wob):
            q = wob(box(w - 8, h - 8, 10), 1.6)
            self.fill(q, k, w / 2, h / 2, self.c[colour])
            if edge:
                self.stroke(q, k, w / 2, h / 2, width, self.c[edge])
        return self.sprite("panel%d,%d,%s,%s" % (w, h, colour, edge), w, h, 1, paint, rim=edge or colour)

    def shape(self, name, w, h, strokes, zoom=1.0):
        """strokes: list of (points around the centre, width, colour name, filled)"""
        def paint(k, wob):
            for pts, width, colour, filled in strokes:
                q = wob(pts, 1.6)
                if filled:
                    self.fill(q, k, w / 2, h / 2, self.c[colour])
                else:
                    self.stroke(q, k, w / 2, h / 2, width, self.c[colour])
        return self.sprite(name, w, h, zoom, paint)

    def text(self, text, size, colour, tilt=0.0):
        key = ("text", text, size, colour, tilt)
        if key not in self.cache:
            p = self.screen.text(text, size * self.scale, self.c[colour])
            self.cache[key] = [Pic(p.tex, p.w, p.h, t) for t in (tilt, tilt + (MOVE if len(text) < 12 else 0))]
        return self.cache[key]

    def width(self, text, size):
        """Width of a text, in design units."""
        return self.screen.text_width(text, size * self.scale) / self.scale

    def wrap(self, text, size, width):
        out, cur = [], ""
        for word in text.split():
            t = (cur + " " + word).strip()
            if cur and self.width(t, size) > width:
                out.append(cur)
                cur = word
            else:
                cur = t
        return out + [cur] if cur else out

    def background(self, size, ox, oy, table):
        """Paper and table: two full pictures for the whole window."""
        key = ("bg", size, table)
        if key not in self.cache:
            w, h, k = size[0], size[1], self.scale
            times = 2 if max(size) * 2 <= self.screen.biggest else 1
            K, cx, cy = k * times, ox / k, oy / k

            def paint(f):
                self.screen.clear(self.c["paper"])
                x0, x1 = -cx - 5, w / k - cx + 5
                y = 60 - 36 * math.ceil((oy / k + 60) / 36)
                while y < h / k:
                    self.stroke(wobble(line((x0, y), (x1, y)), 1, 1), K, cx, cy, 2, self.c["rule"])
                    y += 36
                self.stroke(wobble(line((330, -cy - 5), (330, h / k)), 1, 1.5), K, cx, cy, 3, self.c["margin"])
                if table:
                    self.fill(wobble(oval(720, 390, 284), 3, 2.2), K, cx, cy, self.c["card"])
                    for i in range(26):
                        yy = 120 + i * 21.5
                        half = math.sqrt(max(0, 270 ** 2 - (yy - 390) ** 2))
                        if half:
                            self.stroke(wobble(line((720 - half, yy + 7), (720 + half, yy - 7)), 2, 2), K, cx, cy, 15, self.c["felt"])
                    for q, wd in ((oval(720, 390, 284), 4), (oval(722, 389, 287, 285, .4, 5.8), 2.4), (oval(720, 390, 262), 2.4)):
                        self.stroke(wobble(q, 3, 2.2, f), K, cx, cy, wd, self.c["ink"])
            self.cache[key] = [self.screen.picture(w, h, lambda f=f: paint(f), times) for f in range(2)]
        return self.cache[key]
