"""The two parts at another speed: slow in the hardest 2.5 seconds, fast in calm ones, the music with them. And the picture with every effect on and off."""
import pathlib
import random
import sys

import numpy as np

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())
sys.path.insert(0, str(ROOT))
from beatit import chart, game, looks, options, sdl, slow, vector
from beatit.crew import Seat
from beatit.sdl import Event, Key
from beatit.sound import RATE, Band

# The clock
s = slow.Bend(30.0)
hard = 30.0 + slow.RAMP
t = np.linspace(20, 50, 30001)
heard = np.array([x for x in np.arange(20, 50, 0.01)])
song = np.array([s.song(float(x)) for x in heard])
assert np.all(np.diff(song) > 0) and s.song(-2.0) == -2.0 and s.song(29.9) == 29.9 and abs(s.song(60.0 + s.extra) - 60) < 1e-6
at = lambda x: float(np.interp(x, song, heard))
assert abs(at(hard + 2.5) - at(hard) - 3.125) < 0.01, "2.5 seconds at 80%"
speed = np.diff(song) / 0.01
assert speed.max() < 1.005 and abs(speed.min() - 0.8) < 0.005
assert np.abs(np.diff(speed)).max() < 0.016, "no jump: at most 1.5% from one hundredth of a second to the next"
none = slow.Bend(None)
assert none.song(5) == 5 and none.weight(np.float64(3)) == 0 and none.rate(3) == 1 and none.extra == 0
clock, quick = slow.Clock(), slow.Bend(42.0, None, slow.FASTER)
clock.add(s)
clock.add(quick)
both = np.array([clock.song(float(x)) for x in np.arange(20, 60, 0.01)])
rate = np.diff(both) / 0.01
assert np.all(rate > 0) and abs(rate.max() - 1.2) < 0.005 and abs(rate.min() - 0.8) < 0.005 and np.abs(np.diff(rate)).max() < 0.016
assert quick.extra < 0 < s.extra and abs(clock.song(100.0 + clock.extra) - 100) < 1e-6 and clock.weight(44.0) == 0 and clock.weight(44.0, False) == 1

# The music, as it reaches the sound card in pieces: untouched before and after, deeper in between, and without clicks
tone = (np.sin(2 * np.pi * 1000 * np.arange(60 * RATE) / RATE) * 20000).astype(np.int16)
tracks = {"drums": np.stack([tone, tone], 1), "short": np.stack([tone, tone], 1)[:33 * RATE], "shorter": np.stack([tone, tone], 1)[:10 * RATE]}
band = Band(tracks)
band.detour(s, s.pieces(tracks))
band.detour(quick, quick.pieces(tracks))
assert abs(band.length - 60 - s.extra - quick.extra) < 1e-6
piece = RATE // 20
played = {}
for name in tracks:
    parts = [band._read(name, n * piece, (n + 1) * piece) for n in range(int(band.length * 20) + 5)]
    played[name] = np.concatenate([np.concatenate([p, np.zeros((piece - len(p), 2), np.int16)]) for p in parts])
sound, more = played["drums"], round((s.end + s.extra) * RATE) - round(s.end * RATE)
assert np.array_equal(sound[:30 * RATE], tracks["drums"][:30 * RATE])
assert np.array_equal(sound[36 * RATE:42 * RATE], tracks["drums"][36 * RATE - more:42 * RATE - more]), "as before between the two"
after = more + round((quick.end + quick.extra) * RATE) - round(quick.end * RATE)
assert abs(after / RATE - clock.extra) < 1e-3
same = lambda n: np.abs(sound[48 * RATE:55 * RATE].astype(int) - tracks["drums"][48 * RATE - n:55 * RATE - n]).max()
assert min(same(after + n) for n in (-1, 0, 1)) == 0, "and after both"
assert np.abs(np.diff(sound[29 * RATE:50 * RATE, 0].astype(int))).max() < 1.23 * 20000 * 2 * np.pi * 1000 / RATE, "it would click"
assert not played["shorter"][11 * RATE:].any() and np.abs(played["short"][int(33.05 * RATE):int(33.3 * RATE)]).max() > 0
assert not played["short"][37 * RATE:].any()


def pitch(sound):
    spectrum = np.abs(np.fft.rfft(sound[:, 0].astype(float)))
    return np.argmax(spectrum) * RATE / len(sound)


assert 793 < pitch(sound[int(31.4 * RATE):int(33.4 * RATE)]) < 807
assert 1190 < pitch(sound[int((43.2 + s.extra) * RATE):int((44.8 + s.extra) * RATE)]) < 1210
band.close()

sdl.start("ClaudioSurf check")
app = game.App(canvas=vector.Canvas("ClaudioSurf check", 1920, 1080, driver=b"software"))
app.save, app.settings["delay"], app.lanes, app.colours = lambda: None, 0, 3, 3

fast = tried = 0
# Where: one block for everybody, before the busiest 2.5 seconds where it fits
for entry in app.shelf.entries.values():
    for count, versus in ((1, False), (2, False), (3, True), (5, False)):
        for delay in (0.0, 0.3):
            seats = [Seat(k % 2 == 1, k) for k in range(count)]
            for k, seat in enumerate(seats):
                seat.level = 4 if versus else 1 + k % 4
                seat.bundle = seats[0].bundle if versus and k else chart.fresh_bundle(entry.playable, 3, [x.bundle for x in seats[:k]])
            parts = chart.build(entry.song, seats, versus)
            chart.add_specials(entry.song, parts, seats, versus, random.Random(1))
            order = slow.busiest(parts, entry.seconds)
            plan, quick = slow.add_blocks(entry.song, parts, seats, versus, delay)
            if quick.start is not None:
                assert all([b.time for b in p.boxes if b.track == chart.FAST] == [quick.block] for p in parts)
                assert quick.end + 3 < plan.block or quick.block > plan.end + 3, "apart from the slow part"
                assert quick.speed > 1 and quick.end < entry.seconds
            fast += quick.start is not None
            tried += 1
            clocks = [[b for b in p.boxes if b.track == chart.SLOW] for p in parts]
            assert all(len(c) == 1 and c[0].time == plan.block for c in clocks) and clocks[0][0].team == [c[0] for c in clocks]
            assert 0.6 + delay - 1e-9 <= plan.start - plan.block <= 2.2 + delay and plan.end < entry.seconds
            assert abs(plan.start + slow.RAMP - order[0]) < 1e-6 or order.index(plan.start + slow.RAMP) < 40
    print(f"  {entry.title[:34]:34}  clock at {int(plan.block) // 60}:{int(plan.block) % 60:02}, hardest part {int(plan.start + slow.RAMP) // 60}:{int(plan.start + slow.RAMP) % 60:02}")

assert fast > 0.7 * tried, (fast, tried)
print(f"  a fast part in {fast} of {tried} games")

# The zoom follows the drums
song = {"tracks": {"drums": {"notes": [[t, 0.1, k, 0.6, 1] for t, k in ((10.0, 0), (10.5, 1), (10.55, 0), (10.7, 2), (11.0, 0), (13.9, 0), (15.0, 0))]}}}
drums = looks.Drums(song)
assert list(drums.times) == [10.0, 10.5, 11.0, 13.9, 15.0], "no hi-hat, no rolls"
assert drums.zoom(10.5, 9.9) > 0.9 and drums.zoom(10.4, 9.9) < 0.1 and drums.zoom(10.75, 9.9) < 0.15 and drums.zoom(15.0, 9.9) == 0 == drums.zoom(9.8, 9.9)
assert drums.zoom(20.15, 20.0) > 0.9 and drums.zoom(20.4, 20.0) == 0, "without drums it zooms once"

# The options, with mouse and keyboard
entry = max(app.shelf.entries.values(), key=lambda e: len(e.playable))
app.settings = {"delay": 0}
app.options(True)


def frame(*events):
    app.frame(events, 1 / 60)
    app.c.show()


def key(k):
    frame(Event("key", 1, key=k))


names = [row.name for row in options.ROWS]
quality = options.ROWS[names.index("Quality")]
assert quality.text(app.settings) == "Normal"
for _ in range(names.index("Quality")):
    key(Key.DOWN)
key(Key.LEFT)
assert quality.text(app.settings) == "Simple" and app.settings["bloom"] == 0 and app.settings["catch"] is False
key(Key.ENTER)
assert quality.text(app.settings) == "Normal" and app.panel
key(Key.DOWN)
key(Key.RIGHT)
assert quality.text(app.settings) == "Custom" and abs(app.settings["bloom"] - 0.3) < 1e-6
for _ in range(2):
    key(Key.DOWN)
background = options.ROWS[names.index("Background")]
seen = [background.text(app.settings)]
for _ in range(5):
    key(Key.SPACE)
    seen.append(background.text(app.settings))
assert seen == ["Tunnel", "Waves", "Grid", "Off", "Stars", "Tunnel"]
left, top, wide, high = app.panel.places[names.index("Quality")]
d = app.c.density
frame(Event("button", 1, x=(left + wide / 2) / d, y=(top + high / 2) / d, button=1), Event("button up", 1, x=0, y=0, button=1))
assert quality.text(app.settings) == "Normal", "from Custom a click goes back to Normal"
x, y, w, h = app.panel.panel
assert y >= 0 and y + h <= app.c.h and app.panel.places[-1][1] + high < app.panel.button[1], "everything fits"
app.options(False)


class Quiet:
    latency = delay = position = 0

    def __init__(self):
        self.t, self.tracks, self.slowed = 0.0, {}, 0

    def detour(self, plan, pieces):
        self.slowed += 1

    def now(self):
        return self.t

    def feed(self): ...
    def pause(self): ...
    def resume(self): ...
    def close(self): ...


def table(count, versus=False):
    app.crew.seats.clear()
    app.settings, app.versus = {"delay": 0}, versus
    app.go(game.Join(app, entry))
    for k in range(count):
        frame(Event("button", 10 + k, button=1), Event("button up", 10 + k, button=1))
    app.go(game.Play(app, entry))
    app.screen.band = Quiet()
    return app.screen


for count, versus in ((1, False), (3, False), (3, True)):
    for takers in range(count + 1):
        p = table(count, versus)
        for k, part in enumerate(p.parts):
            clock = next(b for b in part.boxes if b.track == chart.SLOW)
            p.first[k] = part.boxes.index(clock)
            app.crew.seats[k].x = clock.x if k < takers else (clock.x + 0.4) % 1
        plan = p.plans[0]
        p.now = plan.block - 0.05
        while p.now < plan.block + 0.2:
            p.now += 1 / 120
            p.advance(p.now, 1 / 120)
        assert (p.slow.bends == [plan]) == (takers == count) == (p.band.slowed == 1), (count, versus, takers)
for count, versus in ((1, False), (3, False), (3, True)):          # the fast one: anybody is enough
    for takers in range(count + 1):
        p = table(count, versus)
        plan = p.plans[1]
        for k, part in enumerate(p.parts):
            arrows = next(b for b in part.boxes if b.track == chart.FAST)
            p.first[k] = part.boxes.index(arrows)
            app.crew.seats[k].x = arrows.x if k >= count - takers else (arrows.x + 0.4) % 1
        p.now = plan.block - 0.05
        while p.now < plan.block + 0.2:
            p.now += 1 / 120
            p.advance(p.now, 1 / 120)
        assert (p.slow.bends == [plan]) == (takers > 0) == (p.band.slowed == 1), (count, versus, takers)
p = table(1)
p.band.position = int((p.plans[0].start + 0.3) * RATE)
p.band.tracks = {"drums": np.zeros((int(entry.seconds * RATE), 2), np.int16)}
p.bend(p.plans[0], p.plans[0].block)
assert p.slow.bends[0].start > p.plans[0].start + 0.3, "what is handed over already stays as it is"

p = table(2)                                                      # whatever is missed, the song stays whole
for k, part in enumerate(p.parts):
    part.boxes[:] = [chart.Box(20.0, 0.0, next(iter(entry.song["tracks"])), 1, 1.0, 60, 0.5, 0.2)]
    p.first[k], p.looks[k]["alpha"] = 0, [1.0]
    p.miss(k, 0, part.boxes[0])
    part.boxes.clear()
assert not hasattr(Band, "mix") and not hasattr(p, "lit")

# A whole song is drawn with every background and quality, through the slow motion, with blocks, white ones too
for count, preset, back in ((1, 0, 1), (2, 1, 2), (4, 2, 3), (6, 1, 4), (2, 1, 0)):
    app.crew.seats.clear()
    app.settings = {"delay": 0, **looks.PRESETS[preset], "background": back}
    app.go(game.Join(app, entry))
    for k in range(count):
        frame(Event("button", 10 + k, button=1), Event("button up", 10 + k, button=1))
    app.go(game.Play(app, entry))
    p = app.screen
    p.band = Quiet()
    p.effects = type("E", (), {"play": lambda *a: None, "tick": lambda *a: None, "hush": lambda *a: None, "soften": lambda *a: None, "close": lambda *a: None, "volume": 0})()
    n, caught, slowed, moment = 0, 0, 0, -3.0
    while app.screen is p:
        p.band.t += 1 / 20
        for k, seat in enumerate(app.crew.seats):                 # a player who catches nearly everything
            boxes = p.parts[k].boxes
            if p.first[k] < len(boxes):
                seat.x = min(max(boxes[p.first[k]].x, seat.margin), 1 - seat.margin)
        frame() if n % 7 == 0 else app.frame((), 1 / 20)
        if app.screen is p:
            assert p.now <= p.band.t + 1e-6
            slowed += p.slow.weight(p.now) > 0.99
        n += 1
    assert p.band.slowed == sum(q.start is not None for q in p.plans) and abs(p.band.t - p.now - p.slow.extra) < 0.1, "the song ended later"
    assert slowed > 45 and all(t.caught > 0.9 * t.passed for t in app.screen.tallies), [(t.caught, t.passed) for t in app.screen.tallies]
    frame()
print("slow motion, the fast part and the effects follow their rules")
