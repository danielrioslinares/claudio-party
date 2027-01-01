"""Draws the real screens with mice pushed hard against both borders while players join, and checks in pixels
that no part of any ship leaves its region."""
import pathlib
import sys

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())
sys.path.insert(0, str(ROOT))
from beatit import game, sdl, vector
from beatit.sdl import Event, Key

sdl.start("ClaudioSurf check")
canvas = vector.Canvas("ClaudioSurf check", 1280, 720, driver=b"software")
app = game.App(canvas=canvas)
app.save, app.settings["delay"] = lambda: None, 0
worst, looks = 1e9, 0


def frame(*events):
    global worst, looks
    app.frame(events, 1 / 60)
    seats = app.crew.seats
    for k, seat in enumerate(seats):
        x, width = app.screen.region(k, len(seats))
        half = 0.74 * app.screen.ship_size(width, seat.columns)
        worst, looks = min(worst, seat.x * width - half, width - seat.x * width - half), looks + 1


for entry in list(app.shelf.entries.values())[:2]:
    app.crew.seats.clear()
    app.go(game.Join(app, entry))
    for k in range(14):
        frame(Event("button", 100 + k, button=1) if k % 3 < 2 else Event("key", 300 + k, key=Key.A))
        push = 9000 if k % 2 else -9000
        frame(*(Event("move", s.device, dx=push) for s in app.crew.seats if not s.keyboard))
    app.go(game.Play(app, entry))
    for push in (9000, -9000, 9000):
        frame(*(Event("move", s.device, dx=push) for s in app.crew.seats if not s.keyboard))
    app.go(game.Songs(app))
assert worst >= 0, f"a ship reaches {-worst:.1f} pixels into the next region"
print(f"{looks} ship positions with up to 14 players: the closest any ship gets to its border is {worst:.1f} pixels")
