"""Every character in the real game: does the ability do what it says, cost what it says, and nothing else?"""
import pathlib
import sys

import numpy as np

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())
sys.path.insert(0, str(ROOT))
from beatit import chart, game, sdl, vector
from beatit.characters import CHARACTERS
from beatit.chart import Box
from beatit.sdl import Event
from beatit.stack import GREY, ROWS, STONE, Wall

LEFT, RIGHT = 1, 3
NAMES = [c.name for c in CHARACTERS]
sdl.start("ClaudioSurf check")
app = game.App(canvas=vector.Canvas("ClaudioSurf check", 1280, 720, driver=b"software"))
app.save, app.settings["delay"], app.lanes, app.colours = lambda: None, 0, 3, 3
entry = max(app.shelf.entries.values(), key=lambda e: len(e.playable))
ORDER = entry.palette.order


class Quiet:
    latency = delay = speed = 0
    target = {}

    def close(self):
        pass


class Table:
    """A game without its song: the test hands out the boxes."""

    def __init__(self, *names, versus=False):
        app.crew.seats.clear()
        app.versus = versus
        app.go(game.Join(app, entry))
        for k in range(len(names)):
            app.frame([Event("button", 10 + k, button=1), Event("button up", 10 + k, button=1)], 1 / 60)
        for seat, name in zip(app.crew.seats, names):
            seat.character, seat.bundle, seat.x = NAMES.index(name), tuple(ORDER[:3]), 0.5
        app.go(game.Play(app, entry))
        self.p = app.screen
        self.p.band, self.p.now = Quiet(), 10.0
        for part, look in zip(self.p.parts, self.p.looks):
            part.boxes.clear()

    def hold(self, k, button, down=True):
        self.p.handle(Event("button" if down else "button up", 10 + k, button=button))
        self.wait(0.0 if down else 0.2)

    def click(self, k, button):
        self.hold(k, button)
        self.hold(k, button, False)

    def wait(self, seconds):
        self.p.now += seconds

    def catch(self, k, track, lane=1, units=1):
        p = self.p
        box = Box(p.now, {1: 0.0, 2: 0.3, 3: 0.6}[units], track, lane, 1.0, 60, (lane + 0.5) / 3, 0.2)
        p.parts[k].boxes[:] = [box]
        p.first[k] = 0
        p.looks[k]["rgb"], p.looks[k]["alpha"], p.looks[k]["holding"] = [(1, 1, 1)], [1.0], [False]
        p.catch(k, 0, box, p.now)
        if units > 1:
            self.wait(box.hold)
            p.land(k, 0, box, units, p.now)
        self.wait(0.2)
        p.let_fall(k, p.now)

    def piles(self, k):
        return [[(b.track, b.units) for b in pile] for pile in self.p.wall.piles(k)]


a, b, c = ORDER[:3]

t = Table("Claudio")
t.hold(0, RIGHT)
t.catch(0, a)
assert t.piles(0) == [[], [(a, 1)], []] and t.p.tallies[0].uses == 0 and not t.p.abilities[0].circle and CHARACTERS[0].share == 0.25

t = Table("Danielote")
t.hold(0, RIGHT)
t.catch(0, a)
t.catch(0, a, lane=2)
assert t.piles(0) == [[], [], [(a, 1), (a, 1)]] and t.p.tallies[0].uses == 1
for n in range(3):
    t.catch(0, (b, c, b)[n], lane=0)
assert t.piles(0)[1] == [(b, 1), (c, 1), (b, 1)] and t.p.tallies[0].uses == 4 and not t.p.abilities[0].circles, "as often as he likes"
assert not t.p.abilities[0].take(chart.Box(1, 0, a, 0, 1), -1), 'at the edge it stays'

t = Table("Bigote")
me = t.p.abilities[0]
t.hold(0, LEFT)
t.catch(0, a, units=3)
assert t.piles(0) == [[], [], []] and me.kept == (a, 3) and me.ready == 0
t.catch(0, b)                                                  # the moustache is full: this one falls as always
assert t.piles(0) == [[], [(b, 1)], []] and me.kept == (a, 3)
t.hold(0, LEFT, False)


def worn(moment):
    """The colour and the glow of the ship as it is drawn."""
    found, lines, strokes = [], app.c.lines, len(CHARACTERS[NAMES.index("Bigote")].strokes)
    app.c.lines = lambda s, width, colour, *rest, **more: (found.append((np.ravel(colour), more["glow"])) if len(s) == strokes and width == 2.6 * app.c.u else None, lines(s, width, colour, *rest, **more))
    app.c.begin()
    t.p._region(0, t.p.seats[0], moment, float(t.p.fall(moment)), 400, 300, 600, 1)
    app.c.end()
    app.c.show()
    app.c.lines = lines
    return found[0]


t.p.tallies[0].colour = np.array(entry.palette.colours[b], np.float32)
after = 2 * np.pi / 7 * np.ceil(entry.seconds + 20)                            # long after the song, where nothing falls
low, high = worn(after - np.pi / 14), worn(after + np.pi / 14)                  # the weakest and the strongest moment of a beat
assert np.allclose(low[0], entry.palette.colours[a]) and high[1] > 3 * low[1], "he wears the colour of the block he saves, and pulsates"
app.crew.seats[0].x = 0.9
t.click(0, RIGHT)
t.p.tallies[0].colour = np.array(entry.palette.colours[b], np.float32)
assert np.allclose(worn(after)[0], entry.palette.colours[b]), "and his last colour again when it is gone"
assert t.piles(0) == [[], [(b, 1)], [(a, 3)]] and me.kept is None and me.ready == 1
t.click(0, RIGHT)
t.hold(0, RIGHT)
t.catch(0, c)
assert t.piles(0) == [[], [(b, 1), (c, 1)], [(a, 3)]], "the right button keeps nothing"

t = Table("Zazota")
me = t.p.abilities[0]
t.click(0, RIGHT)
assert not t.p.tallies[0].uses, "an empty lane: nothing happens"
t.catch(0, a)
t.click(0, RIGHT)
assert t.piles(0)[1] == [(b, 1)]
t.click(0, LEFT)
assert t.piles(0)[1] == [(a, 1)] and t.p.tallies[0].uses == 2, "left goes back, at once: no cooldown"
assert not me.circle
t = Table("Zazota")
for lane, track in ((0, a), (0, a), (1, a), (1, b)):
    t.catch(0, track, lane=lane)
assert not t.p.wall.groups
t.click(0, LEFT)
assert [sum(x.units for x in g) for g in t.p.wall.groups] == [4], "repainting makes a group"

fill = lambda t, k, lane=1: [t.catch(k, (a, b)[n % 2], lane=lane) for n in range(ROWS)]
t = Table("Lolilla")
me = t.p.abilities[0]
t.click(0, RIGHT)
assert me.ready == 1, "an empty column costs nothing"
for lane, track, units in ((1, a, 1), (1, b, 2), (2, c, 1)):
    t.catch(0, track, lane=lane, units=units)
t.click(0, RIGHT)
assert t.piles(0) == [[], [(c, 1)], [(a, 1), (b, 2)]] and me.ready == 0, "the two columns change places"
assert [x.x for x in t.p.wall.piles(0)[2]] == [-1, -1] and [x.x for x in t.p.wall.piles(0)[1]] == [1]
t.p.wall.tick(t.p.now, 0.05)
assert -1 < t.p.wall.piles(0)[2][0].x < 0
t.p.wall.tick(t.p.now, 0.5)
assert all(x.x == 0 for pile in t.p.wall.piles(0) for x in pile)
for n in range(4):
    assert abs(me.ready - n / 4) < 1e-9
    t.click(0, LEFT)
    assert t.piles(0)[2] == [(a, 1), (b, 2)]
    t.catch(0, (a, b)[n % 2], lane=0)
app.crew.seats[0].x = 0.9
t.click(0, RIGHT)
assert me.ready == 1, "at the edge there is nowhere to go"
t.click(0, LEFT)
assert t.piles(0)[1:] == [[(a, 1), (b, 2)], [(c, 1)]] and t.p.tallies[0].uses == 2
t = Table("Lolilla")
fill(t, 0)
t.catch(0, c)
t.p.settle(t.p.wall.tick(t.p.now, 0), t.p.now)
assert t.p.tallies[0].lost == 1 and CHARACTERS[NAMES.index("Lolilla")].share == 0
t = Table("Lolilla")                                           # a column next to its colour makes a group
for lane, track in ((0, a), (0, a), (1, b), (2, a), (2, a)):
    t.catch(0, track, lane=lane)
app.crew.seats[0].x = 0.1
assert not t.p.wall.groups
t.click(0, RIGHT)
assert [sum(x.units for x in g) for g in t.p.wall.groups] == [4]

halves = lambda t, k=0: [[b.half for b in pile] for pile in t.p.wall.piles(k)]
t = Table("Pepote")
assert not t.p.abilities[0].circles, "no cooldown"
t.catch(0, a)
assert t.piles(0) == [[], [(a, 1)], []] and halves(t)[1] == [False], "without a button nothing is split"
t.hold(0, LEFT)
t.catch(0, a)
assert t.piles(0) == [[(a, 1)], [(a, 1)], [(a, 1)]] and halves(t) == [[True], [False], [True]], "a short one becomes two halves"
t.catch(0, b, units=3)
assert t.piles(0) == [[(a, 1), (b, 2)], [(a, 1)], [(a, 1), (b, 1)]] and not halves(t)[0][1], "left: the larger part goes left"
t.hold(0, LEFT, False)
t.hold(0, RIGHT)
t.catch(0, c, units=3)
assert t.piles(0)[0][-1] == (c, 1) and t.piles(0)[2][-1] == (c, 2) and t.p.tallies[0].uses == 3
t = Table("Pepote")
t.hold(0, RIGHT)
t.catch(0, a, lane=0, units=2)
t.catch(0, b, lane=2)
assert t.piles(0) == [[(a, 1)], [(a, 1), (b, 1)], [(b, 1)]], "at the edge one part stays"
t.catch(0, STONE)
assert t.piles(0)[1][-1] == (STONE, 1), "a stone cannot be split"

halved, whole = Wall([4]), Wall([4])                           # halves are worth half: as much as one block of half the size
for lane in range(4):
    halved.drop(0, lane, a, 1, 0.0, half=True)
    whole.drop(0, lane, a, 1, 0.0)
points = [next(e for e in w.tick(5.0, 1) if e[0] == "clear")[4][0][1] for w in (halved, whole)]
assert points[1] == 4 * points[0] == 20 * 4 * 4, points

t = Table("La Chesi")
me = t.p.abilities[0]
t.click(0, LEFT)
assert not t.p.tallies[0].uses, "nothing to knock over"
t.catch(0, a)
t.catch(0, b)
t.click(0, RIGHT)
assert t.piles(0) == [[], [(a, 1)], [(b, 1)]] and t.p.tallies[0].uses == 1 and t.p.wall.piles(0)[2][0].row == 0
app.crew.seats[0].x = 0.9
t.click(0, RIGHT)
assert t.piles(0)[2] == [(b, 1)], "at the edge nothing falls out of the region"
t.catch(0, a)
assert not me.wobbles
t.catch(0, c)
assert me.wobbles, "she wobbles before one slips"
t.catch(0, c)
assert t.piles(0)[1] == [(a, 1), (a, 1), (c, 1)] and (c, 1) in t.piles(0)[0] + t.piles(0)[2] and not me.wobbles and me.count == 0
t = Table("La Chesi")
for lane in (0, 2):
    for n in range(ROWS):
        t.p.wall.drop(0, lane, (a, b)[n % 2], 1, t.p.now)
for n in range(t.p.abilities[0].SLIPS):
    t.catch(0, (a, c)[n % 2])
assert not t.p.tallies[0].lost and len(t.piles(0)[1]) == t.p.abilities[0].SLIPS, "it never slips into a full lane"
app.crew.seats[0].x = 0.5
t.click(0, LEFT)
assert len(t.piles(0)[1]) == t.p.abilities[0].SLIPS, "nor falls onto one"

t = Table("Claudio")                                           # grey: joins nothing, goes with a neighbouring group, is worth nothing
wall = t.p.wall
wall.drop(0, 0, GREY, 1, 10.0)
wall.drop(0, 0, GREY, 3, 10.0)
assert not wall.groups
wall.drop(0, 1, a, 3, 10.0)
wall.drop(0, 1, a, 1, 10.0)
wall.drop(0, 2, GREY, 1, 10.0)
wall.drop(0, 2, b, 2, 10.0)
event = [e for e in wall.tick(20.0, 0) if e[0] == "clear"][0]
assert event[2] == 4 and event[4][0][0] == 4 and [[x.track for x in pile] for pile in wall.lanes] == [[], [], [b]] and wall.lanes[2][0].row == 0
app.go(game.Songs(app))
print("seven characters: every ability does what it says, loads as it says, and costs nothing when it does nothing")
