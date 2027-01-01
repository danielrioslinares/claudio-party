"""Badges: extra points at the end of a song for something special.

Each is an icon made of lines, on a square from -1 to 1. To add one, write an entry in BADGES. What a player has done is
in game.Tally. Some badges ask for half of the boxes, so that nobody earns them by doing nothing.
"""
import numpy as np

from .characters import CHARACTERS
from .rarity import CALLED, SCALE

RARE, MANY, GIANT, PURE, TEAM, LAST, ENCORE = 0.9, 5, 16, 50, 10, 5.0, 8        # the numbers in the texts below


def _path(*points, closed=False):
    points = [*points, points[0]] if closed else points
    return [(*a, *b) for a, b in zip(points, points[1:])]


def _box(left, top, right, bottom):
    return _path((left, top), (right, top), (right, bottom), (left, bottom), closed=True)


class Badge:
    def __init__(self, name, what, share, earned, strokes, colours=None):
        self.name, self.what, self.share, self.earned = name, what, share, earned      # share: of the player's score
        self.strokes, self.colours = np.array(strokes, np.float32), colours             # colours: one per stroke, or none

    @property
    def bonus(self):
        return f"+{100 * self.share:.0f}%"

    def draw(self, canvas, x, y, size, colour, alpha=1.0, glow=0.0):
        """The icon with its middle at (x, y). `size` is half its height."""
        if self.colours is not None and glow:
            colour = self.colours
        canvas.lines(self.strokes * size + np.array([x, y, x, y], np.float32), max(1.0, 0.115 * size), colour, alpha, glow)


def _tried(t):
    return t.caught > 0 and 2 * t.caught >= t.passed


BADGES = (
    Badge("Clean finish", "Your region is empty when the song ends", 0.25,
          lambda t: t.caught > 0 and t.empty == t.lanes,
          _path((-.85, -.35), (-.85, .85), (.85, .85), (.85, -.35)) + _path((0, -.95), (0, .35)) + _path((-.6, -.3), (.6, -.3)) + _path((-.3, -.6), (.3, 0)) + _path((.3, -.6), (-.3, 0))),
    Badge("Treasure hunter", f"Catch {100 * RARE:.0f}% of the boxes of your rarest colour, at least {MANY}", 0.15,
          lambda t: t.got[t.rare] >= max(MANY, RARE * t.seen[t.rare]),
          _path((-.9, -.2), (-.5, -.75), (.5, -.75), (.9, -.2), (0, .9), closed=True) + _path((-.9, -.2), (.9, -.2)) + _path((-.35, -.2), (0, .9)) + _path((.35, -.2), (0, .9))),
    Badge("Monochrome", f"Clear {PURE} units or more, all of one colour", 0.15,
          lambda t: t.colours > 1 and len(t.units) == 1 and sum(t.units.values()) >= PURE,
          _path((0, -.95), (.45, -.2), (.62, .3), (.45, .72), (0, .92), (-.45, .72), (-.62, .3), (-.45, -.2), closed=True) + _path((.3, .3), (.2, .52), (0, .62))),
    Badge("Never full", "Lose no lane, and catch at least half of the boxes", 0.10,
          lambda t: _tried(t) and t.lost == 0,
          _path((0, -.95), (.8, -.65), (.8, .1), (0, .95), (-.8, .1), (-.8, -.65), closed=True) + _path((-.35, -.05), (-.08, .28), (.4, -.35))),
    Badge("Giant", f"Clear {GIANT} units or more of your own in one group", 0.10,
          lambda t: t.giant >= GIANT,
          _box(-.85, -.85, .85, .85) + [(x, -.85, x, .85) for x in (-.28, .28)] + [(-.85, y, .85, y) for y in (-.28, .28)]),
    Badge("Chain reaction", "Two cascades in a row: blocks fall into a new group, twice", 0.10,
          lambda t: t.chain >= 2,
          _box(-.95, -.95, -.2, -.2) + _box(-.38, -.38, .38, .38) + _box(.2, .2, .95, .95)),
    Badge("why r u gay?", "You made the gay flag: one lane with all your colours in order, from pink to red or from red to pink", 0.10,
          lambda t: t.flags > 0,
          [(-.8, -.95, -.8, .95)] + [(-.5, y, .95, y) for y in (-.8, -.5, -.2, .1, .4)], np.array([(255, 255, 255), *SCALE[::-1]])),
    Badge("Good neighbours", f"Clear {TEAM} groups together with a neighbour, across the border", 0.10,
          lambda t: t.joined >= TEAM,
          _path((0, -.95), (0, -.4)) + _path((0, .5), (0, .95)) + _path((-.15, -.4), (-.95, -.4), (-.95, .5), (-.15, .5)) + _path((.15, -.4), (.95, -.4), (.95, .5), (.15, .5)) + [(-.45, .05, .45, .05)]),
    Badge("No hands", "Never use an ability, and catch at least half of the boxes. Claudio always earns it", 0.10,
          lambda t: CHARACTERS[t.character].name == "Claudio" or _tried(t) and t.uses == 0,
          _path((-.45, -.5), (-.95, 0), (-.45, .5)) + _path((.45, -.5), (.95, 0), (.45, .5)) + [(-.75, -.95, .75, .95)]),
    Badge("Encore", f"Clear {ENCORE} units or more of your own in one group in the last {LAST:.0f} seconds", 0.05,
          lambda t: t.encore >= ENCORE,
          _box(-.65, .35, 0, .9) + _path((0, .6), (0, -.9), (.7, -.55), (.7, -.1), (0, -.45))),
    Badge("Song slayer", "Beat the song in boss mode", 0.25,
          lambda t: t.victory,
          _path((-.85, -.85), (.85, .85)) + _path((.85, -.85), (-.85, .85)) + _path((-.9, .45), (-.45, .9)) + _path((.9, .45), (.45, .9))),
)


def _peaks(count):
    """One chevron per level of difficulty."""
    strokes = []
    for n in range(count):
        y = 0.5 * (count - 1) / 2 - 0.5 * n
        strokes += _path((-.7, y + .22), (0, y - .28), (.7, y + .22))
    return strokes


# Every player gets the one of their difficulty
LEVELS = tuple(Badge(name, what, share, None, _peaks(n + 1)) for n, (name, what, share) in enumerate((
    ("Easy", "Wide blocks, and few of them", 0.0),
    ("Normal", "Narrower blocks, and more of them", 0.10),
    ("Hard", "Narrow blocks, quickly one after the other", 0.25),
    ("Expert", "The narrowest blocks, and as many as there are notes", 0.50))))


class Favourite(Badge):
    """The colour that brought a player the most points. Everybody has one, and it adds nothing."""
    bonus = ""
    STAR = _path(*[(0.95 * r * np.sin(n * np.pi / 5), 0.06 - 0.95 * r * np.cos(n * np.pi / 5)) for n, r in enumerate((1, 0.42) * 5)], closed=True)

    def __init__(self, tally, palette, names):
        """names: what the instruments are called."""
        gained = {t: points for t, points in tally.gained.items() if t in palette.order and points > 0}
        self.track = max(gained, key=gained.get, default=None)
        self.points, self.rgb = gained.get(self.track, 0), palette.colours[self.track] if gained else None
        if not gained:
            super().__init__("Favourite colour: none yet", "The colour that brings you the most points", 0.0, None, self.STAR)
            return
        colour = CALLED[SCALE.index(self.rgb)]
        super().__init__(f"Favourite colour: {colour}", f"{names[self.track]}: {100 * self.points / sum(gained.values()):.0f}% of the points from your blocks, more than any other colour", 0.0, None, self.STAR)


def award(tally):
    """Gives a player's badges and their points, all counted from the score before any badge."""
    tally.badges = [b for b in BADGES if b.earned(tally)]
    tally.score = round(tally.score + (sum(b.share for b in tally.badges) + LEVELS[tally.level - 1].share + CHARACTERS[tally.character].share) * tally.score)
