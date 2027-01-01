"""The hot potato: always exactly one, passed on, breaking blocks, exploding. And the reverb: where, how it sounds, who starts it."""
import pathlib
import random
import sys

import numpy as np

sys.path.insert(0, str(next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())))
from beatit import chart, game, sdl, slow, vector
from beatit.crew import Seat
from beatit.potato import FUSE, SOON
from beatit.sdl import Event, Key
from beatit.sound import RATE, Band

# How the reverb sounds: a click rings on, the rest of the song stays as it is
click = np.zeros((40 * RATE, 2), np.int16)
click[12 * RATE:12 * RATE + 300] = 24000
hum = (np.sin(2 * np.pi * 330 * np.arange(40 * RATE) / RATE) * 9000).astype(np.int16)
tracks = {"drums": click, "bass": np.stack([hum, hum], 1)}
echo = slow.Echo(10.0, 9.0)
pieces = echo.pieces(tracks)
loud = lambda sound: float(np.sqrt(np.mean(sound.astype(float) ** 2)))
rings = [loud(pieces["drums"][int(s * RATE):int((s + 0.2) * RATE)]) for s in (1.7, 2.1, 2.6, 3.2)]
assert rings[0] < 1 < rings[1] and rings[1] > rings[2] > rings[3] > 1, rings
assert 0.8 < loud(pieces["bass"][RATE:7 * RATE]) / loud(tracks["bass"]) < 1.8
for name, piece in pieces.items():
    assert len(piece) == round(echo.end * RATE) - 10 * RATE
    assert np.abs(piece[:400].astype(int) - tracks[name][10 * RATE:10 * RATE + 400]).max() < 400 and np.abs(piece[-200:].astype(int) - tracks[name][round(echo.end * RATE) - 200:round(echo.end * RATE)]).max() < 400, "no jump at the seams"
band = Band(tracks)
band.detour(echo, pieces)
bend = slow.Bend(26.0, None, slow.FASTER)
band.detour(bend, bend.pieces(tracks))
assert np.array_equal(band._read("bass", 0, 10 * RATE), tracks["bass"][:10 * RATE]) and np.array_equal(band._read("bass", round(echo.end * RATE), 25 * RATE), tracks["bass"][round(echo.end * RATE):25 * RATE])
assert abs(band.length - 40 - bend.extra) < 1e-6
band.close()
clock = slow.Clock()
clock.add(echo)
assert clock.song(15.0) == 15.0 and clock.rate(15.0) == 1 and clock.weight(15.0) == clock.weight(15.0, False) == 0 and clock.echo(15.0) == 1 and clock.echo(30.0) == 0

sdl.start("ClaudioSurf check")
app = game.App(canvas=vector.Canvas("ClaudioSurf check", 1280, 720, driver=b"software"))
app.save, app.lanes, app.colours, app.style, app.iron = lambda: None, 3, 3, "Band", False
app.settings, app.scores.runs = {"delay": 0}, {}

many = 0
for entry in app.shelf.entries.values():
    for count, versus, seed in ((1, False, 1), (3, False, 2), (3, True, 3)):
        seats = [Seat(k % 2 == 1, k) for k in range(count)]
        for seat in seats:
            seat.bundle = tuple(entry.playable[:3])
        parts, luck = chart.build(entry.song, seats, versus), random.Random(seed)
        chart.add_specials(entry.song, parts, seats, versus, luck)
        others = slow.add_blocks(entry.song, parts, seats, versus)
        made = slow.add_echoes(entry.song, parts, seats, versus, 0.0, luck, others)
        many += len(made)
        for one in made:
            assert all([b.time for b in p.boxes if b.track == chart.ECHO] == sorted(m.block for m in made) for p in parts)
            assert one.block <= one.start - slow.LAG and one.end < entry.seconds + slow.TAIL
            for other in [*others, *made]:
                assert other is one or other.start is None or one.end < other.block or other.end < one.block, "never two at once"
assert many > 1.0 * 3 * len(app.shelf.entries) * 0.7, many


class Quiet:
    latency = delay = position = 0
    tracks = {}

    def __init__(self):
        self.t, self.detours = -1.0, []

    def now(self):
        return self.t

    def feed(self): ...
    def detour(self, plan, pieces): self.detours.append(plan)
    def close(self): ...


def frame(*events, show=True):
    app.frame(events, 1 / 30)
    if show:
        app.c.show()


def table(count, seed=1):
    app.settings["seed"] = seed
    app.crew.seats.clear()
    app.go(game.Join(app, entry))
    for k in range(count):
        frame(Event("button", 10 + k, button=1))
    app.go(game.Play(app, entry))
    p = app.screen
    p.band = Quiet()
    p.sounds = []
    p.effects = type("E", (), {"play": lambda self, key, *a: p.sounds.append(key[0]), "tick": lambda *a: None, "hush": lambda *a: None, "soften": lambda *a: None, "close": lambda *a: None})()
    return p


entry = max(app.shelf.entries.values(), key=lambda e: e.seconds)
# The modes, one after the other
app.versus = app.potato = False
app.go(game.Join(app, entry))
modes = []
for _ in range(5):
    modes.append((app.versus, app.style, app.potato))
    frame(Event("key", 0, key=Key.TAB))
assert modes == [(False, "Band", False), (False, "Boss", False), (True, "Band", False), (True, "Band", True), (False, "Band", False)]
app.versus = app.potato = True
app.style = "Band"
assert table(1).potato is None and table(2).potato
app.potato = False
assert table(2).potato is None

# One player is enough for the reverb
app.versus = False
p = table(3)
plan = p.plans[2]
for k, part in enumerate(p.parts):
    waves = next(b for b in part.boxes if b.track == chart.ECHO and b.time == plan.block)
    p.first[k] = part.boxes.index(waves)
    app.crew.seats[k].x = waves.x if k == 1 else (waves.x + 0.4) % 1
for n in range(-4, 30):
    p.now = plan.block + n / 60
    p.advance(p.now, 1 / 60)
assert p.band.detours == [plan] and p.slow.echo(plan.start + 3) == 1 and "echo" in p.sounds

# Whole songs with the potato
entry = min((e for e in app.shelf.entries.values() if e.seconds > 60 and len(e.playable) >= 3), key=lambda e: e.seconds)
app.versus = app.potato = True
passed = burnt = booms = 0
for count, iron, seed in ((2, False, 1), (3, False, 2), (4, True, 3)):
    app.iron = iron
    p = table(count, seed)
    hot, seen, last = p.potato, [], None
    arrive, explode, holders = hot.arrive, hot.explode, []

    def watch(over, late, now):
        global passed, burnt
        k, box = hot.player, hot.box
        score, top, tally = p.tallies[k].score, p.wall.top(k, box.column), p.tallies[k]
        before = tally.caught, tally.passed
        arrive(over, late, now)
        if hot.box is box:
            return
        assert p.tallies[k].score == score and (tally.caught, tally.passed) == before and box.state == "gone"
        if over:
            passed += 1
            assert hot.player != k, "it goes to somebody else"
        else:
            burnt += 1
            assert hot.player == k and p.wall.top(k, box.column) is not top or top is None

    def bang(now):
        global booms
        k = hot.player
        others = [[list(pile) for pile in p.wall.piles(n)] for n in range(count)]
        explode(now)
        booms += 1
        assert not any(p.wall.piles(k)) and p.wall.times(k) == 1 and hot.player != k and p.hands[k] is None
        assert all([list(pile) for pile in p.wall.piles(n)] == others[n] for n in range(count) if n != k), "only one stack goes"
        assert FUSE[0] <= hot.until - now <= FUSE[1]

    hot.arrive, hot.explode, n, who = watch, bang, 0, random.Random(seed)
    lacks = 0
    while app.screen is p:
        p.band.t += 1 / 30
        for k, seat in enumerate(app.crew.seats):
            boxes, i = p.parts[k].boxes, p.first[k]
            if i < len(boxes):
                good = who.random() < 0.6 if boxes[i] is not last else good
                last = boxes[i]
                seat.x = min(max(boxes[i].x + (0 if (i % 3 if boxes[i] is hot.box else good or i % 4) else 0.34), seat.margin), 1 - seat.margin)
        frame(show=n % 7 == 0)
        n += 1
        if app.screen is p and 0 < p.now < p.end - 6:
            lacks += hot.box is None
            holders.append(hot.player)
            if n % 6:
                continue
            hidden = [(k, i) for k, look in enumerate(p.looks) for i, b in enumerate(p.parts[k].boxes) if b.state == "coming" and look["alpha"][i] == 0]
            assert hidden == ([(hot.player, p.parts[hot.player].boxes.index(hot.box))] if hot.box else []), "exactly one block is the potato"
    assert lacks == 0, "always one on the screen"
    assert set(holders) == set(range(count)) and app.scores.top(entry.folder.name)[0]["mode"].startswith("Hot potato")
assert passed > 20 and burnt > 5 and booms > 5, (passed, burnt, booms)
print(f"hot potato: passed on {passed} times, {burnt} blocks or empty lanes hit, {booms} explosions, always exactly one. Reverb: {many} blocks in {3 * len(app.shelf.entries)} games, and it sounds and ends as it should")
