"""Slides, waves, half blocks, the flag and the deep voice: the charts, whole songs with somebody who follows them, and the
statistics that come of it. With a folder as argument it also saves pictures there."""
import collections
import pathlib
import random
import sys

import numpy as np

sys.path.insert(0, str(next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())))
from beatit import chart, effects, figures, game, ribbons, sdl, stats, vector
from beatit.crew import Seat
from beatit.sound import RATE, Band
from beatit.stack import GREY, STONE, WHITE, Wall

# The flag: every colour of the player in order, upwards or downwards
ABC = ("a", "b", "c", "d")


def flagged(*tracks, order=ABC, units=None):
    wall = Wall([1], {"a": 10, "d": 40}, orders=[order])
    for n, track in enumerate(tracks):
        wall.drop(0, 0, track, units[n] if units else 1, 0.0)
    events = wall.finish(1.0)
    return sum(e[0] == "flag" for e in events), next((e for e in events if e[0] == "clear"), None), len(wall.lanes[0])


assert flagged(*"abcd")[0] == flagged(*"dcba")[0] == flagged(*"aabbcd")[0] == flagged("a", WHITE, "c", "d")[0] == flagged("c", *"abcd")[0] == 1
assert not any(flagged(*t)[0] for t in ("abc", "abdc", "acbd", "abccb")) and not flagged("a", "b", GREY, "c", "d")[0] and not flagged("a", "b", STONE, "c", "d")[0]
assert flagged(*"ab", order=("a", "b"))[0] == 0, "two colours are no flag"
_, clear, left = flagged("c", *"abcd")
_, red, _ = flagged(*"dddd")
assert clear[1] == red[1] == "d" and clear[4] == red[4] and left == 1, "as many points as the same group in the rarest colour"

# The words, and the sound of a ribbon
for word in ("nice", "sweet", "excellent"):
    sound = effects.voice(word)
    assert 1.5 < len(sound) / 44100 < 3 and 0.5 < np.abs(sound).max() < 1 and np.abs(sound[-200:]).max() < 0.02
assert np.abs(effects.ribbon("vocals", ((0.0, 60), (0.5, 64), (1.1, 57)), 2.0, 0)).max() < 1

# On a sound card: a ribbon gets softer when the ship is off it, and a new sound on the same voice does not
sdl.start("ClaudioSurf check")
band = Band({"drums": np.zeros((RATE, 2), np.int16)})
if band.device:
    real = effects.Effects(band, 0.7)
    held = real.play(("ribbon", "vocals", ((0.0, 60), (0.5, 64)), 2.0, 0.7))
    real.soften(held, 0.12)
    real.tick(0.01, 0.5)
    assert real.soft == {held: 0.12}
    real.play(("voice", "excellent"))
    while real.play(("tick",)) != held: ...
    assert not real.soft
    real.close()
band.close()

app = game.App(canvas=vector.Canvas("ClaudioSurf check", 1600, 900, driver=b"software"))
app.save, app.lanes, app.colours, app.style, app.iron, app.potato = lambda: None, 5, 4, "Band", False, False
app.settings, app.scores.runs, app.history.games = {"delay": 0}, {}, []

# The charts
kinds, halves, short = collections.Counter(), 0, 0
for entry in app.shelf.entries.values():
    for seed, (versus, hands) in enumerate((v, h) for v in (False, True) for h in ((0,), (0, 0), (0, 1), (1, 1), (0, 0, 0))):
        for level in (1, 2, 4):
            app.versus, app.settings["seed"] = versus, seed
            app.crew.seats[:] = [Seat(bool(h), k) for k, h in enumerate(hands)]
            for seat in app.crew.seats:
                seat.bundle, seat.level = tuple(entry.playable[:4]), level
            parts = (p := game.Play(app, entry)).parts
            p.leave()
            for part, seat in zip(parts, app.crew.seats):
                times = [b.time for b in part.boxes]
                assert times == sorted(times)
                hops = seat.keyboard or versus and any(hands)
                for b, after in zip(part.boxes, [*part.boxes[1:], None]):
                    assert b.w / 2 - 1e-6 <= b.x <= 1 - b.w / 2 + 1e-6
                    if b.path:
                        kinds[b.path.kind] += 1
                        assert not (hops and b.path.kind == "wave") and b.track not in (*chart.SPECIAL, WHITE, STONE, "drums") and not b.mate and b.units == 3
                        assert after is None or after.time > b.time + b.hold, "nothing else falls beside it"
                        assert b.path.x.min() > 0.02 and b.path.x.max() < 0.98 and abs(b.path.x[0] - b.x) < 1e-6
                        lanes = np.floor(b.path.x * part.columns).astype(int)
                        if b.path.kind == "slide":
                            pace = np.abs(np.diff(b.path.x)[:-1] * part.columns / np.diff(b.path.t)[:-1]).max()
                            assert pace < 1.55 / ribbons.STEP[level - 1], "gentle enough to follow"
                        assert lanes[-1] == b.column and (len(set(lanes)) == 1 if b.path.kind == "wave" else len(set(lanes)) > 1)
                    if b.half:
                        halves += 1
                        assert not hops and not b.hold and not b.mate and level > 1 and int(b.x * part.columns) == b.column
                    short += not b.hold and level == 4 and not hops
            if versus:
                same = [[(b.time, b.hold, b.track, b.half, b.path.kind if b.path else "") for b in p.boxes] for p in parts]
                assert all(sorted(s, key=str) == sorted(same[0], key=str) for s in same), "versus: the same for all"
assert kinds["slide"] > 100 and kinds["wave"] > 60 and halves > 200, (kinds, halves)


class Quiet:
    latency = delay = position = 0
    tracks = {}
    running, ahead, t = True, 0.0, -1.0

    def now(self): return self.t
    def feed(self): ...
    def close(self): ...
    def detour(self, *a): ...


def whole(entry, seats, steer, versus=False, seed=1, shots=(), fps=60, level=4):
    """Plays a song. steer(k, seat, box, play, now): where the ship of player k goes."""
    app.versus, app.settings["seed"] = versus, seed
    app.crew.seats[:] = [Seat(bool(h), k) for k, h in enumerate(seats)]
    for k, seat in enumerate(app.crew.seats):
        seat.bundle, seat.level, seat.name, seat.character = tuple(entry.playable[:4]), level, ("Ana", "Leo", "Eva")[k], 0
    app.go(game.Play(app, entry))
    p = app.screen
    while not hasattr(p, "_tracks") and not p.problem:
        pass
    p.band, p.bend, p.said_words = Quiet(), lambda *a: None, []
    p.effects = type("E", (), {"play": lambda self, key, *a: p.said_words.append(key[1]) if key[0] == "voice" else 7, **{n: lambda *a: None for n in ("tick", "hush", "soften", "close")}})()
    shots = sorted(shots)
    now = -1.0
    while app.screen is p and now < entry.seconds + 2:
        now += 1 / fps
        p.band.t = now
        for k, seat in enumerate(p.seats):
            box = next((b for b in p.parts[k].boxes[p.first[k]:p.first[k] + 8] if b.state in ("coming", "holding") and b.time + b.hold > now - 0.03 and not (b.mate and b.mate.column < b.column)), None)
            if box:
                steer(k, seat, box, p, now)
        app.frame((), 1 / fps) if fps < 60 or shots and now > shots[0][0] - 0.3 else quick(p, now, 1 / fps)
        if shots and now >= shots[0][0]:
            name = shots.pop(0)[1]
            app.c.show()
            save(name)
    return p


def quick(p, now, seconds):
    """A frame without drawing."""
    p.now = now
    if now > p.song["seconds"] + 0.8:
        p.finish()
    else:
        p.advance(now, seconds)


def save(name):
    if len(sys.argv) > 1:
        from PIL import Image
        Image.fromarray(sdl.screenshot(app.c.renderer)[:, :, :3]).save(pathlib.Path(sys.argv[1]) / f"{name}.png")


def exact(k, seat, box, p, now):
    seat.x = box.path.at(max(now, box.time)) if box.path else box.x


entry = max((e for e in app.shelf.entries.values() if len(e.playable) >= 4), key=lambda e: e.seconds)
p = whole(entry, (0,), exact)
one = app.history.games[-1]["players"][0]["stats"]
assert one["slide"][0] / one["slide"][1] > 0.95 and one["wave"][0] / one["wave"][1] > 0.95 and one["half"][0] == one["half"][1] > 3, one
assert app.history.games[-1]["players"][0]["from"]["ribbons"] > 0
units = [b for b in p.parts[0].boxes if b.path]
assert all(b.state == "caught" for b in units)

# Somebody who stays in the middle of the lane gets no half block and little of a wave; who comes late gets a part
whole(entry, (0,), lambda k, seat, box, p, now: setattr(seat, "x", (box.column + 0.5) / p.parts[k].columns))
lazy = app.history.games[-1]["players"][0]["stats"]
assert lazy["half"][0] == 0 < lazy["half"][1] and lazy["wave"][0] / lazy["wave"][1] < 0.6 and lazy["slide"][0] / lazy["slide"][1] < 0.75, lazy
whole(entry, (0,), lambda k, seat, box, p, now: setattr(seat, "x", exact(k, seat, box, p, now) or seat.x if not box.path or now > box.time + 0.4 * box.hold else 0.99))
late = app.history.games[-1]["players"][0]["stats"]
assert 0.3 < late["slide"][0] / late["slide"][1] < 0.72, late


# A keyboard can follow slides
def hop(k, seat, box, p, now):
    n = p.parts[k].columns
    want = int((box.path.at(max(now, box.time)) if box.path else box.x) * n)
    at = int(seat.x * n)
    if want != at and now - getattr(seat, "since", -9) > 0.08:
        seat.x, seat.since = (at + (1 if want > at else -1) + 0.5) / n, now


whole(entry, (1,), hop)
keys = app.history.games[-1]["players"][0]["stats"]
assert keys["slide"][0] / keys["slide"][1] > 0.85 and keys["wave"][1] == keys["half"][1] == 0, keys


# Two people who miss about as much as the players of the first real games did (they caught 40 to 60% on Expert)
def human(wrong, luck):
    plan = {}

    def steer(k, seat, box, p, now):
        if (k, id(box)) not in plan:
            plan[k, id(box)] = luck.gauss(0, 0.012) if luck.random() > wrong[k] else luck.choice((-0.25, 0.25))
        goal = min(max((box.path.at(max(now, box.time)) if box.path else box.x) + plan[k, id(box)], 0.05), 0.95)
        seat.x += (goal - seat.x) * 0.35
    return steer


said = []
for seed in range(3):
    p = whole(entry, (0, 0), human((0.35, 0.5), random.Random(seed)), True, seed)
    said.append((round(entry.seconds), dict(collections.Counter(p.said_words)), [round(q["caught"] / q["passed"], 2) for q in app.history.games[-1]["players"]]))
last = app.history.games[-1]
runs = app.history.runs("Ana")
texts = {f.name: f.text(runs) for _, group in stats.FIGURES for f in group}
assert texts["Won"] != "-" and "-" not in (texts["Time on slides"], texts["Average multiplier"], texts["Longest streak"])
old = {k: v for k, v in last["players"][0].items() if k not in ("stats", "tones", "flags", "left")}
assert all(f.text([(last, old)]) for _, group in stats.FIGURES for f in group), "games from before still work"
assert stats.rivals(app.history.games, "ana")[0]["games"] == 3 and stats.songs(runs)[0]["games"] == len(runs)

# The results and the profiles, all pages
app.frame((), 1 / 30)
app.c.show()
for n in range(4):
    save(f"results{n}")
    app.screen.turn()
    app.frame((), 1 / 30)
    app.c.show()
app.go(game.Players(app))
for name in (None, "Ana"):
    app.screen.pick(app.screen.names.index(name))
    for tab in range(4):
        app.screen.tab = tab
        app.frame((), 1 / 30)
        app.c.show()
        save(f"players-{name or 'all'}{tab}")
app.history.games = [{**last, "players": [old]}]
app.go(game.Players(app))
for tab in range(4):
    app.screen.tab = tab
    app.frame((), 1 / 30)
print(f"{sum(kinds.values())} ribbons and {halves} half blocks in their place, followed whole, in part and by keyboard; flags count; statistics on every page")
print("words of praise for two players:", said)
