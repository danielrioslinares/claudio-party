"""The preparation screen with several mice and keyboards at once: does everybody choose only for themselves, can a cursor
leave its region, and what does the map of the song look like?"""
import pathlib
import random
import sys

import numpy as np

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())
sys.path.insert(0, str(ROOT))
from beatit import badges, chart, game, sdl, vector
from beatit.characters import CHARACTERS
from beatit.crew import Seat
from beatit.sdl import Event, Key

random.seed(5)
sdl.start("ClaudioSurf check")
app = game.App(canvas=vector.Canvas("ClaudioSurf check", 1280, 720, driver=b"software"))
app.save, app.settings["delay"] = lambda: None, 0
entry = max(app.shelf.entries.values(), key=lambda e: len(e.playable))
seats = app.crew.seats

# Without a choice from before, everybody plays all instruments, whatever the mode
for app.versus in (True, False):
    for one in app.shelf.entries.values():
        app.go(game.Join(app, one))
        for device in (7, 8, 9):
            app.frame([Event("button", device, button=1)], 1 / 60)
        assert len(seats) == 3 and all(set(s.bundle) == set(one.playable) for s in seats), "all instruments are on at first"
        seats.clear()
app.colours = 3


def frame(*events):
    app.frame(events, 1 / 60)
    app.c.show()


def state(seat):
    return seat.character, seat.level, seat.bundle, seat.speed


def click(seat, what, value, button=1):
    """Moves the mouse of this player onto something and clicks."""
    screen, k = app.screen, seats.index(seat)
    spot = next(s for s in screen.spots if s.seat is seat and s.what == what and s.value == value)
    (x, y), d = screen.tip(k), app.c.density
    frame(Event("move", seat.device, dx=(spot.x + spot.w / 2 - x) / d / seat.speed, dy=(spot.y + spot.h / 2 - y) / d / seat.speed))
    x, y = screen.tip(k)
    assert spot.x <= x < spot.x + spot.w and spot.y <= y < spot.y + spot.h, f"the cursor does not reach {what} {value}"
    frame(Event("button", seat.device, button=button))


clicks = 0
for versus in (False, True):
    for count in (1, 2, 3, 6, 10):
        seats.clear()
        app.versus = versus
        app.go(game.Join(app, entry))
        for k in range(count):
            frame(Event("button", 100 + k, button=1) if k % 3 < 2 else Event("key", 200 + k, key=Key.A))
        frame()
        assert len(seats) == count and len({s.character for s in seats[:6]}) == min(count, 6), "newcomers get different characters"
        for seat in seats:
            others = [state(s) for s in seats if s is not seat]
            if seat.keyboard:
                for key in (Key.D, Key.S, Key.D, Key.S, Key.D, Key.S, Key.S):
                    frame(Event("key", seat.device, key=key))
                assert seat.row == 0
            else:
                for n in range(len(CHARACTERS)):
                    click(seat, "character", n)
                    assert seat.character == n
                for level in (4, 1, 3):
                    click(seat, "level", level, button=random.choice((1, 3)))
                    assert seat.level == level
                for track in entry.playable:
                    before = set(seat.bundle)
                    click(seat, "track", track)
                    assert set(seat.bundle) == (before ^ {track} or before) and seat.bundle, "a click switches one colour, and one always stays"
                click(seat, "speed", None)
                assert seat.speed == 0.75
                clicks += 11 + len(entry.playable)
                for dx, dy in ((9999, 9999), (-9999, 0), (0, -9999), (9999, 0)):           # pushed into every corner
                    frame(Event("move", seat.device, dx=dx, dy=dy))
                    (x, width), (top, foot) = app.screen.region(seats.index(seat), count), app.screen.span()
                    ship = app.screen.pointing(seats.index(seat), *app.screen.tip(seats.index(seat)))
                    across, down = ship[:, [0, 2]], ship[:, [1, 3]]
                    assert x <= across.min() and across.max() <= x + width and top <= down.min() and down.max() <= foot, "a cursor left its region"
            now = [state(s) for s in seats if s is not seat]
            if versus:
                assert len({(s.level, s.bundle) for s in seats}) == 1, "versus: the same for everyone"
                assert [(o[0], o[3]) for o in others] == [(o[0], o[3]) for o in now], "but everybody has their own character"
            else:
                assert others == now, "someone changed another player's choice"
# Names: typed after a click, letters choose nothing meanwhile, Escape goes back, and they come again next time
seats.clear()
app.versus, app.settings["names"], app.settings["called"] = False, [], []
app.go(game.Join(app, entry))
frame(Event("button", 1, button=1))
frame(Event("key", 2, key=Key.A))
assert [s.called(k) for k, s in enumerate(seats)] == ["P1", "P2"] and not app.typing
click(seats[0], "name", None)
frame()
assert app.typing and app.screen.naming is seats[0]
before, lanes = [state(s) for s in seats], app.lanes
for letter, key in (("L", Key.L), ("o", Key.O), ("ñ", Key.N), ("a", Key.A)):
    frame(Event("key", 2, key=key), Event("text", path=letter))
frame(Event("key", 2, key=Key.BACKSPACE), Event("text", path="i" * 40))
frame(Event("key", 2, key=Key.ENTER))
assert seats[0].name == "Loñ" + "i" * (game.NAME - 3) and [state(s) for s in seats] == before and app.lanes == lanes and not app.panel
assert isinstance(app.screen, game.Join) and not app.screen.typing
frame(Event("key", 2, key=Key.W))
assert seats[1].row == 3
frame(Event("key", 2, key=Key.ENTER))
frame(Event("text", path="Ana"))
frame(Event("key", 2, key=Key.ESCAPE))
assert seats[1].name == "" and isinstance(app.screen, game.Join), "Escape leaves the name as it was"
frame(Event("key", 2, key=Key.D))
assert seats[1].name == seats[0].name, "the names from before"
frame(Event("key", 2, key=Key.D))
assert seats[1].name == ""
frame(Event("key", 2, key=Key.ENTER))
frame(Event("text", path="Ana"))
frame(Event("button", 1, button=2))
assert seats[1].name == "Ana" and app.settings["names"][0] == "Ana", "a click elsewhere ends it"
frame(Event("key", 2, key=Key.S))
frame(Event("key", 2, key=Key.ENTER))
assert isinstance(app.screen, game.Play) and app.settings["called"] == [seats[0].name, "Ana"]
app.go(game.Join(app, entry))
seats.clear()
frame(Event("button", 5, button=1))
frame(Event("button", 6, button=1))
assert [s.name[:3] for s in seats] == ["Loñ", "Ana"]
print("names: typed, chosen from before, and remembered")

print(f"{clicks} clicks by up to 10 players at once: everybody chooses only for themselves, and no cursor leaves its region")

for ship in CHARACTERS:
    assert np.abs(ship.strokes[:, [0, 2]]).max() <= 0.7401 and np.abs(ship.strokes[:, [1, 3]]).max() <= 1, ship.name
assert [c.name for c in CHARACTERS] == ["Claudio", "Danielote", "Bigote", "Zazota", "Lolilla", "Pepote", "La Chesi"]
assert [level.share for level in badges.LEVELS] == [0, 0.1, 0.25, 0.5]

maps = 0
for entry in app.shelf.entries.values():
    for level in (1, 2, 3, 4):

        seat = Seat(False, 1)
        seat.level, seat.bundle = level, chart.bundles(entry.playable, 3)[0]
        for lanes in (2, 3, 7):
            times, heights = chart.climb(entry.song, chart.build(entry.song, [seat], False, lanes)[0].boxes, lanes)
            assert times[0] == 0 and times[-1] == entry.seconds and (np.diff(times) > 0).all()
            assert heights[0] == 0 and abs(heights[-1] - 1) < 1e-9 and (np.diff(heights) > 0).all(), "a map must always climb"
            slope = np.diff(heights) / np.diff(times)
            assert slope.max() > 4 * slope.min(), "hard and easy sections look the same"
            maps += 1
print(f"{maps} maps: they always climb, from the start to the end of the song, and hard sections are steeper")
