"""The characters: seven ships made of lines, each with a personality and an ability. How the abilities work is in
abilities.py.

A shape lives in a box from -0.74 to 0.74 and from -1 to 1, with its nose at (0, -1).
"""
import numpy as np


def _path(*points, closed=True):
    points = [*points, points[0]] if closed else points
    return [(*a, *b) for a, b in zip(points, points[1:])]


def _both(strokes):
    """The same strokes on the left and on the right."""
    return strokes + [(-a, b, -c, d) for a, b, c, d in strokes]


class Character:
    def __init__(self, name, what, strokes, share=0.0):
        """what: the personality and the ability in one line. share: extra points at the end, as a share of the score."""
        self.name, self.what, self.share = name, what, share
        self.strokes = np.array(strokes, np.float32)

    @property
    def bonus(self):
        return f"+{100 * self.share:.0f}%" if self.share else ""

    def lines(self, x, y, size, lean=0.0):
        """The strokes on the screen, with the middle of the ship at (x, y)."""
        angle = lean * 0.35
        turn = np.array([(np.cos(angle), np.sin(angle)), (-np.sin(angle), np.cos(angle))], np.float32)
        ends = (self.strokes.reshape(-1, 2) * size) @ turn + np.array([x, y], np.float32)
        return ends.reshape(-1, 4)

    def draw(self, canvas, x, y, size, colour, alpha=1.0, glow=0.0):
        canvas.lines(self.lines(x, y, size), max(1.0, 0.105 * size), colour, alpha, glow)


CHARACTERS = (
    Character("Claudio", "Plain and simple: no ability, 25% more points",
              _path((0, -1), (.74, 1), (0, .46), (-.74, 1)), share=0.25),
    Character("Danielote", "Very organised: hold left or right to push a block",
              _path((0, -1), (.32, -.42), (.32, .85), (-.32, .85), (-.32, -.42)) + _both(_path((.74, -.3), (.74, .72), closed=False) + [(.32, .2, .74, .2)])),
    Character("Bigote", "Saves snacks for later: left saves a block, right drops it",
              _path((-.3, .12), (0, -1), (.3, .12), closed=False) + _both(_path((0, .2), (.26, .02), (.5, .2), (.74, .02), (.66, .55), (.36, .72), (0, .46), closed=False))),
    Character("Zazota", "She can change colours: left or right repaints the top block",
              _path((0, -1), (.24, -.3), (.16, .8), (-.16, .8), (-.24, -.3)) + _both(_path((.2, .1), (.7, .75), (.17, .55), closed=False))),
    Character("Lolilla", "Loves to shuffle: left or right moves her column",
              _both(_path((0, -1), (.52, -.3), (.74, .2), (.66, .62), (.38, .8), (.12, .7), (0, .44), closed=False))),
    Character("Pepote", "Always right: hold left or right to halve a block",
              _both(_path((.08, -1), (.74, .7), (.4, .92), (.08, .42)))),
    Character("La Chesi", "So clumsy: left or right topples a block, some slip",
              _path((0, -1), (.46, .3), (.74, .52), (.4, .95), (.1, .5), (-.7, .78), (-.3, .05))),
)
