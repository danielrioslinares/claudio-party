"""Plays the real game with scripted clicks: does a caught block land one lane to the side that was held?"""
import pathlib
import sys

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())
sys.path.insert(0, str(ROOT))
from beatit import game, sdl, vector
from beatit.sdl import Event, Key

LEFT, RIGHT = 1, 3
sdl.start("ClaudioSurf check")
app = game.App(canvas=vector.Canvas("ClaudioSurf check", 1280, 720, driver=b"software"))
app.save, app.settings["delay"], app.lanes = lambda: None, 0, 5
entry = max(app.shelf.entries.values(), key=lambda e: len(e.playable))


app.settings["seed"] = 1                                 # the same special blocks every time, or no block might have enough room around it


class Quiet:
    """Stands in for the sound card, with a clock that the test moves."""
    latency = delay = speed = 0
    target = {}


def play(long, keyboard, script):
    """Catches one box and does what the script says: (seconds after the catch, event kind, button or key)."""
    app.crew.seats.clear()
    app.go(game.Join(app, entry))
    app.frame([Event("key", 9, key=Key.A) if keyboard else Event("button", 7, button=1)], 1 / 60)
    app.crew.seats[0].character = 1                        # Danielote, the pusher
    app.go(game.Play(app, entry))
    p = app.screen
    p.band, boxes = Quiet(), p.parts[0].boxes
    i = next(i for i, b in enumerate(boxes) if b.column == 2 and bool(b.hold) == long and not b.mate and b.track != "white" and b.time > 5
             and boxes[i + 1].time > b.time + b.hold + 0.45 and boxes[i - 1].time < b.time - 0.3)
    box, seat, landed = boxes[i], app.crew.seats[0], []
    p.first[0] = i
    p.wall.drop = lambda player, lane, track, units, now: landed.append((lane, units))
    seat.x, now, script = box.x, box.time - 0.6, sorted(script)
    while script or not landed and now < box.time + box.hold + 1:
        now += 1 / 120
        p.now = now
        while script and now >= box.time + script[0][0]:
            _, kind, what = script.pop(0)
            p.handle(Event(kind, 9, key=what) if keyboard else Event(kind, 7, button=what))
        p.advance(now, 1 / 120)
    p.band = None
    app.go(game.Songs(app))
    assert len(landed) == 1, landed
    assert landed[0][1] == box.units
    return landed[0][0]


def click(t, button):
    return [(t, "button", button), (t + 0.06, "button up", button)]


cases = [
    ("no button", False, False, [], 2),
    ("left held since long before", False, False, [(-0.5, "button", LEFT)], 1),
    ("right held since long before", False, False, [(-0.5, "button", RIGHT)], 3),
    ("a click around the catch", False, False, click(-0.03, RIGHT), 3),
    ("let go just before the catch", False, False, click(-0.09, LEFT), 1),
    ("let go long before the catch", False, False, click(-0.40, LEFT), 2),
    ("a moment too late still counts", False, False, click(0.05, RIGHT), 3),
    ("far too late", False, False, click(0.20, LEFT), 2),
    ("several clicks move it only once", False, False, click(-0.02, RIGHT) + click(0.05, RIGHT) + click(0.12, RIGHT), 3),
    ("both buttons: the last one counts", False, False, [(-0.5, "button", LEFT), (-0.3, "button", RIGHT)], 3),
    ("the last one let go again: the other counts", False, False, [(-0.6, "button", LEFT), (-0.5, "button", RIGHT), (-0.3, "button up", RIGHT)], 1),
    ("a long box, held at the catch", True, False, click(-0.03, LEFT), 1),
    ("a long box, clicked later on", True, False, click(0.22, RIGHT), 2),
    ("key Q", False, True, [(-0.2, "key", Key.Q)], 1),
    ("key E", False, True, [(-0.2, "key", Key.E)], 3),
]
for name, long, keyboard, script, expected in cases:
    got = play(long, keyboard, script)
    print(f"  {name}: lane 3 of 5 -> lane {got + 1}")
    assert got == expected, f"expected lane {expected + 1}"
print(f"{len(cases)} ways to push or not to push: every block lands where it should")

# At the edge of the region a push does nothing, and the arrow shows what will happen
app.crew.seats.clear()
app.go(game.Join(app, entry))
app.frame([Event("button", 7, button=1)], 1 / 60)
app.frame([Event("button up", 7, button=1)], 1 / 60)
app.crew.seats[0].character = 1
app.go(game.Play(app, entry))
p = app.screen
p.band, p.now = Quiet(), 1.0
box = p.parts[0].boxes[0]
for column, button, moved in ((0, LEFT, 0), (0, RIGHT, 1), (4, RIGHT, 0), (4, LEFT, -1)):
    box.column, box.push, p.abilities[0].count = column, 0, 4
    p.handle(Event("button", 7, button=button))
    assert p.arrow(0) == (-1 if button == LEFT else 1)
    p.push(0, box)
    assert box.push == moved
    p.handle(Event("button up", 7, button=button))
    p.now += 0.5
    assert p.arrow(0) == 0
p.band = None
app.go(game.Songs(app))
print("at the edges nothing leaves the region")
