"""Plays whole songs in the real game, drawing included, with one to five neighbours who steer badly and push at random.
Do groups cross the borders, do the points add up, and does nothing break on the way to the results?"""
import collections
import pathlib
import random
import sys

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())
sys.path.insert(0, str(ROOT))
from beatit import badges, game, options, sdl, vector
from beatit.characters import CHARACTERS
from beatit.sdl import Event, Key

random.seed(2)
sdl.start("ClaudioSurf check")
app = game.App(canvas=vector.Canvas("ClaudioSurf check", 640, 360, driver=b"software"))
app.save, app.settings["delay"] = lambda: None, 0
draw = app.frame
app.frame = lambda events, seconds: (draw(events, seconds), app.c.show())        # SDL collects frames that are never shown


class Quiet:
    """Stands in for the sound card, with a clock that the test moves."""
    latency = delay = speed = time = position = 0
    tracks = {}

    def __init__(self):
        self.target = {}

    def now(self):
        return self.time

    def nothing(self, *_):
        pass

    feed = mix = close = pause = resume = set_gain = detour = nothing


class Silent:
    def play(self, *_):
        return None

    hush = soften = tick = close = play
    volume = 1


earned, happened, used = set(), collections.Counter(), collections.Counter()
entries = sorted(app.shelf.entries.values(), key=lambda e: e.seconds)[:2]
for entry in entries:
    for count, versus, lanes in ((1, False, 3), (2, False, 3), (2, True, 4), (3, False, 2), (3, True, 3), (5, False, 5), (6, True, 3)):
        app.crew.seats.clear()
        app.versus, app.lanes, app.colours = versus, lanes, 3
        app.style = "Boss" if count in (2, 5) and not versus else "Band"
        app.settings["seed"] = count
        app.go(game.Join(app, entry))
        for k in range(count):
            app.frame([Event("button", 100 + k, button=1) if k % 2 == 0 else Event("key", 200 + k, key=Key.A)], 1 / 60)
        app.frame([], 1 / 60)
        for seat in app.crew.seats:
            seat.character = random.randrange(len(CHARACTERS))
            seat.level = 4 if versus else random.randint(1, 4)
        app.go(game.Play(app, entry))
        p = app.screen
        p.band, p.effects, points = Quiet(), Silent(), [0] * count
        settle = p.settle

        def count_points(events, now):
            for event in events:
                happened[event[0]] += 1
                if event[0] == "clear":
                    for k, (_, share) in event[4].items():
                        points[k] += share
            settle(events, now)

        special = p.special

        def count_gold(k, *rest):                                      # golden blocks bring points without going to the stack
            before = p.tallies[k].score - p.tallies[k].doubled
            special(k, *rest)
            points[k] += p.tallies[k].score - p.tallies[k].doubled - before

        def also(does, source):                                       # and so do ribbons and half blocks
            def done(k, *rest):
                tally, (before, doubled) = p.tallies[k], (p.tallies[k].sources[source], p.now < p.tallies[k].until)
                result = does(k, *rest)
                points[k] += (tally.sources[source] - before) / (1 + doubled)
                return result
            return done

        p.settle, p.special = count_points, count_gold
        p.follow, p.catch = also(p.follow, "ribbons"), also(p.catch, "half blocks")
        while app.screen is p:
            p.band.time += 1 / 30
            for k, seat in enumerate(p.seats):
                box = next((b for b in p.parts[k].boxes[p.first[k]:] if b.time > p.now - 0.05), None)
                if box and random.random() < 0.5:
                    seat.column, seat.x = box.column, box.x
                if random.random() < 0.1:
                    seat._pushes = random.choice(([], [-1], [1]))
                    if seat._pushes:
                        p.abilities[k].press(seat._pushes[0])
                        p.late(k)
            if p.band.time > 10 and random.random() < 0.01:           # the options in the middle of the song
                app.frame([Event("key", 1, key=Key.O)], 1 / 30)
                assert app.panel and p.paused
                app.frame([Event("key", 1, key=random.choice((Key.DOWN, Key.RIGHT, Key.LEFT))) for _ in range(9)], 1 / 30)
                app.frame([Event("key", 1, key=Key.ESCAPE)], 1 / 30)
                app.frame([Event("key", 1, key=Key.ENTER)], 1 / 30)
                assert not app.panel and not p.paused
            app.frame([], 1 / 30)
        joined = [t.joined for t in p.tallies]
        for k, tally in enumerate(p.tallies):
            assert (badges.BADGES[0] in tally.badges) == (tally.empty == lanes and tally.caught > 0), "the badge for a clean region"
            assert sum(tally.units.values()) == tally.cleared and tally.giant <= tally.largest and sum(tally.got.values()) == tally.caught
            assert all(tally.got[t] <= tally.seen[t] for t in tally.seen)
            used[CHARACTERS[tally.character].name] += tally.uses
            earned.update(b.name for b in tally.badges)
            before = tally.score / (1 + sum(b.share for b in tally.badges) + badges.LEVELS[tally.level - 1].share + CHARACTERS[tally.character].share)
            rest = before - tally.doubled - points[k] - 1000 * tally.empty * p.wall.times(k)            # 10 for every unit caught, times its colour
            assert 10 * tally.caught - 1 <= rest <= 150 * tally.caught + 1, "points that nobody earned"
        assert count > 1 or not any(joined)
        app.frame([], 1 / 60)                                         # the results
        print(f"  {entry.title[:30]}: {count} {'versus' if versus else 'co-op'}, {lanes} lanes: joint groups {joined}")
        app.go(game.Songs(app))
print("badges on the way:", ", ".join(sorted(earned)))
print("lanes:", dict(happened), " abilities used:", dict(used))
print("whole songs with one to five neighbours: the points add up and nothing breaks")

# The options with a mouse
app.settings.update(master=1.0, music=1.0, effects=0.7)
app.options(True)
app.frame([], 1 / 60)
for k, row in enumerate(options.ROWS[:3]):
    left, top, wide, high = app.panel.places[k]
    at = lambda share: {"x": (left + share * wide) / app.c.density, "y": (top + high / 2) / app.c.density}
    app.frame([Event("button", 1, button=1, **at(0.9)), Event("move", 1, **at(0.5)), Event("button up", 1, button=1, **at(0.5)), Event("move", 1, **at(0.1))], 1 / 60)
    assert app.settings[row.key] == 0.5, (row.key, app.settings[row.key])
assert abs(app.gain("music") - 0.8 * 0.25) < 1e-9 and abs(app.gain("effects") - 0.25) < 1e-9
app.frame([Event("button", 1, button=1, x=2, y=2)], 1 / 60)
assert not app.panel, "a click outside closes the options"
print("the options work with a mouse")
