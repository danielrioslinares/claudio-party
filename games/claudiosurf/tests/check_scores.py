"""Golden blocks, effects as loud as the song, high scores, phantoms, the bars in the map, and the cursors on the results."""
import pathlib
import random
import sys
import tempfile

import numpy as np

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())
sys.path.insert(0, str(ROOT))
from beatit import chart, game, sdl, vector
from beatit.crew import Seat
from beatit.effects import LEAST, LOUD, Level
from beatit.scores import KEPT, SLOTS, Scores
from beatit.sdl import Event, Key
from beatit.sound import RATE

# The list of runs
path = pathlib.Path(tempfile.mkdtemp()) / "scores.json"
scores, flat = Scores(path), [10] * SLOTS
assert scores.phantom("a", 2, 3) is None and scores.top("a") == [] and scores.add("a", "Ana", "Claudio", 2, 3, 0, flat, "Band") is None
assert scores.add("a", "Ana", "Claudio", 2, 3, 500, flat, "Band") and scores.add("a", "Ana", "Pepote", 2, 3, 400, flat, "Band") is None
assert scores.add("a", "Ana", "Pepote", 2, 3, 900.7, flat, "Band")["score"] == 900 and len(scores.top("a")) == 1, "one run per name"
scores.add("a", "Ñoño", "Claudio", 4, 3, 5000, flat, "Versus")
assert scores.phantom("a", 2, 3)["name"] == "Ana" and scores.phantom("a", 4, 3)["name"] == "Ñoño" and scores.phantom("a", 4, 5) is None
for n in range(30):
    scores.add("b", f"N{n}", "Claudio", 1, 3, 100 + n, flat, "Band")
assert len(scores.runs["b"]) == KEPT and scores.add("b", "late", "Claudio", 1, 3, 50, flat, "Band") is None
scores.save()
assert Scores(path).runs == scores.runs and not scores.changed
path.write_text("{ broken", "utf-8")
assert Scores(path).runs == {}

# How loud the song is
t = np.arange(12 * RATE) / RATE
wave = np.sin(2 * np.pi * 220 * t) * np.where(t < 4, 0.9, np.where(t < 8, 0.09, 0))
half = np.stack([wave, wave], 1) / 2 * 32767
level = Level({"a": half.astype(np.int16), "b": half.astype(np.int16)[:9 * RATE]})
assert level.at(2) == 1 and abs(level.at(6) - 0.09 / np.sqrt(2) / LOUD) < 0.02 and abs(level.at(11) - LEAST) < 1e-6 and level.at(-3) > 0 and level.at(99) > 0

sdl.start("ClaudioSurf check")
app = game.App(canvas=vector.Canvas("ClaudioSurf check", 1600, 900, driver=b"software"))
app.save, app.lanes, app.colours, app.versus, app.style, app.iron = lambda: None, 3, 3, False, "Band", False
app.settings, app.scores = {"delay": 0, "seed": 1}, Scores(path)
entry = max(app.shelf.entries.values(), key=lambda e: len(e.playable))

# Golden blocks: narrow, for everybody at once, and never on top of something else
for one in app.shelf.entries.values():
    for count, versus in ((1, False), (3, False), (3, True)):
        seats = [Seat(k % 2 == 1, k) for k in range(count)]
        for seat in seats:
            seat.bundle = tuple(one.playable[:3])
        parts, luck = chart.build(one.song, seats, versus), random.Random(4)
        chart.add_specials(one.song, parts, seats, versus, luck)
        chart.add_golden(one.song, parts, seats, versus, luck)
        gold = [[b for b in p.boxes if b.track == chart.GOLDEN] for p in parts]
        assert gold[0] and all([b.time for b in g] == [b.time for b in gold[0]] for g in gold)
        for part in parts:
            for b in part.boxes:
                if b.track == chart.GOLDEN:
                    assert abs(b.w * part.columns - 0.215) < 1e-9
                    assert all(o is b or abs(o.time - b.time) >= 0.36 - 1e-9 for o in part.boxes)


class Quiet:
    latency = delay = position = 0
    tracks = {}
    t = -1.0

    def now(self):
        return self.t

    def feed(self): ...
    def detour(self, *_): ...
    def close(self): ...


def frame(*events):
    app.frame(events, 1 / 30)
    app.c.show()


def table(count):
    app.crew.seats.clear()
    app.go(game.Join(app, entry))
    for k in range(count):
        frame(Event("button", 10 + k, button=1))
    app.go(game.Play(app, entry))
    app.screen.band = Quiet()
    app.screen.effects = type("E", (), {name: lambda *a: None for name in ("play", "tick", "hush", "soften", "close")})()
    return app.screen


p = table(2)
for k, part in enumerate(p.parts):
    gold = next(b for b in part.boxes if b.track == chart.GOLDEN)
    p.first[k] = part.boxes.index(gold)
    app.crew.seats[k].x = gold.x + (0.3 / 3 if k else 0.0)                 # the second one is under an ordinary block, but not under this one
p.wall.run[0] = 4
for n in range(-6, 20):
    p.now = gold.time + n / 60
    p.advance(p.now, 1 / 60)
assert [t.score for t in p.tallies] == [2 * game.GOLDEN_WORTH, 0] and not any(p.wall.piles(0)) and p.tallies[1].passed == 0, "missing it costs nothing"
assert p.tallies[0].parts.sum() == p.tallies[0].score and np.argmax(p.tallies[0].parts) == int(gold.time / entry.seconds * SLOTS)

# Two whole songs: the second one is played against the first
for turn in range(2):
    p = table(2)
    app.crew.seats[0].name = "Ana"
    assert [bool(x) for x in p.phantoms] == [turn == 1] * 2
    n = 0
    while app.screen is p:
        p.band.t += 1 / 20
        for k, seat in enumerate(app.crew.seats):
            boxes, i = p.parts[k].boxes, p.first[k]
            if i < len(boxes) and (k == 0 or i % 3):
                seat.x = min(max(boxes[i].x, seat.margin), 1 - seat.margin)
        frame() if n % 9 == 0 else app.frame((), 1 / 20)
        n += 1
    for t in p.tallies:
        assert t.parts.sum() > 0 and t.parts.sum() <= t.score
    runs = app.scores.top(entry.folder.name)
    assert {r["name"] for r in runs} == {"Ana", "P2"} and runs[0]["score"] >= runs[-1]["score"]

# The results: every player has a cursor, which goes everywhere
r = app.screen
assert isinstance(r, game.Results) and r.captures
frame()
said, text = [], app.c.text
app.c.text = lambda words, *rest, **more: (said.append(str(words)), text(words, *rest, **more))[1]
for k, icon in ((0, r.icons[4]), (1, r.icons[20])):
    x, y = r.at[k]
    frame(Event("move", 10 + k, dx=(icon[0] + icon[2] / 2 - x) / app.c.density, dy=(icon[1] + icon[3] / 2 - y) / app.c.density))
said.clear()
frame()
assert r.icons[4][4].what in said and r.icons[20][4].what in said, "both read at the same time"
before = list(r.at)
frame(Event("move", 77, dx=50, dy=50), Event("move", 11, dx=9999, dy=9999))
assert r.at[0] == before[0] and r.at[1][0] < app.c.w and r.at[1][1] < app.c.h, "each only with their own mouse"
app.c.text = text
r.since -= 5
x, y, w, h = r.buttons[0].box
frame(Event("move", 10, dx=(x + w / 2 - r.at[0][0]) / app.c.density, dy=(y + h / 2 - r.at[0][1]) / app.c.density))
frame(Event("button", 10, button=1))
assert isinstance(app.screen, game.Join), "a click on Play again"

app.crew.seats.clear()                                                    # a keyboard goes from badge to badge
app.go(game.Join(app, entry))
for key in (Key.A, Key.LEFT):
    frame(Event("key", 3, key=key))
app.go(game.Play(app, entry))
seats, tallies = app.screen.seats, app.screen.tallies
app.go(game.Results(app, entry, seats, tallies, False, "Band"))
r = app.screen
frame()
on = lambda k: next((n for n, i in enumerate(r.icons) if i[0] <= r.at[k][0] < i[0] + i[2] and i[1] <= r.at[k][1] < i[1] + i[3]), None)
assert on(0) is None
frame(Event("key", 3, key=Key.D))
first = on(0)
frame(Event("key", 3, key=Key.D))
assert first is not None and on(0) == first // 14 * 14 + (first + 1) % 14 and on(1) is None
frame(Event("key", 3, key=Key.W))
assert on(0) == (first // 14 * 14 + (first + 1) % 14 + 14) % 28
print("golden blocks, high scores, phantoms and the cursors on the results follow their rules")
