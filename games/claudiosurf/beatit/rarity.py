"""What a colour is worth: the rarer an instrument is in a song, the more points its blocks give, and the warmer its colour.

An instrument with half as many boxes as the most common one is worth twice as much. The scale goes pink, blue, green,
yellow, red, so the same instrument can have another colour in another song, but red always means rare and valuable.
"""
import collections

from . import chart
from .stack import GREY, STONE, WHITE

SCALE = ((240, 128, 196), (52, 116, 255), (60, 208, 112), (248, 212, 78), (240, 62, 52))         # common to rare
CALLED = ("pink", "blue", "green", "yellow", "red")
STEPS = (1.4, 1.9, 2.6, 3.6)                                 # from which worth a colour is blue, green, yellow, red
MOST = 5.0


class Palette:
    """Colours and worth of one song's instruments."""

    def __init__(self, song):
        boxes = collections.Counter({t: 0 for t in chart.playable(song)})
        boxes.update(b.track for b in chart.mixture(song))
        self.order = [t for t, _ in boxes.most_common()]     # common to rare
        most = max(boxes.values(), default=1)
        self.tenths = {t: round(10 * min(MOST, most / max(1, boxes[t]))) for t in self.order}    # tenths, so that points stay whole
        for before, t in zip(self.order, self.order[1:]):
            self.tenths[t] = max(self.tenths[t], self.tenths[before] + 1)         # a warmer colour is always worth more
        steps, last = [], -1
        for t in self.order:                                 # every instrument has a colour of its own
            last = max(last + 1, sum(self.tenths[t] >= 10 * s for s in STEPS))
            steps.append(last)
        for k in range(len(steps)):
            steps[k] = min(steps[k], len(SCALE) - len(steps) + k)
        self.colours = {t: SCALE[step] for t, step in zip(self.order, steps)} | {WHITE: (255, 255, 255), GREY: (104, 110, 120), STONE: (158, 166, 180)}
        self.stones = {t: tuple(0.8 * v for v in rgb) if t != WHITE else rgb for t, rgb in self.colours.items()}    # stacked blocks

    def worth(self, track):
        return f"×{self.tenths[track] / 10:g}"
