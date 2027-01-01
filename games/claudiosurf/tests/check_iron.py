"""A full lane ignores more of its own colour. Iron mode locks a player who loses a lane: no points, no blocks."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SDL_AUDIO_DRIVER", "dummy")
from beatit.stack import GREY, LOCK, ROWS, STONE, WHITE, Wall

RED, BLUE, GREEN = "drums", "bass", "vocals"


def full(iron, top, units=None):
    """A wall of two players whose first lane is full and ends in `top`."""
    wall = Wall([3, 3], iron=iron)
    for n in range(ROWS - 1):
        wall.drop(0, 0, (RED, BLUE)[n % 2], 1, 0.0)
    wall.drop(0, 0, top, 1, 0.0)
    wall.tick(0.0, 1.0)
    assert wall.height(0, 0) == ROWS
    return wall


def lost(wall, now):
    return [e for e in wall.tick(now, 1.0) if e[0] == "lost"]


for iron in (False, True):
    for top, new in ((GREEN, GREEN), (GREEN, WHITE), (STONE, STONE), (GREY, GREY)):
        wall = full(iron, top)
        wall.drop(0, 0, new, 2, 1.0)
        assert not lost(wall, 1.0) and wall.height(0, 0) == ROWS and not wall.locked(0, 1.0), (iron, top, new)
    wall = full(iron, GREEN)                                  # a white block on top: what lies under it counts
    wall.lanes[0][-1].track = WHITE
    under = wall.lanes[0][-2].track
    wall.drop(0, 0, under, 1, 1.0)
    assert not lost(wall, 1.0)
    for new in (GREEN if under != GREEN else RED, STONE):
        wall = full(iron, BLUE)
        wall.drop(0, 0, new, 1, 1.0)
        assert lost(wall, 1.0), (iron, new)
        assert wall.height(0, 0) == (0 if iron or new == STONE else 1)          # a stone on the floor is gone at once

wall = full(True, BLUE)
wall.drop(0, 0, GREEN, 1, 10.0)
assert wall.locked(0, 10.0) == LOCK and not wall.locked(1, 10.0)
wall.drop(0, 1, GREEN, 1, 12.0)
wall.shower(0, GREEN, 2, 12.0)
assert not any(wall.piles(0)) and abs(wall.locked(0, 12.0) - 3.0) < 1e-9
wall.drop(1, 0, GREEN, 1, 12.0)
assert wall.height(1, 0) == 1                                 # the others play on
assert not wall.locked(0, 15.0)
wall.drop(0, 1, GREEN, 1, 15.0)
assert wall.height(0, 1) == 1

# A group across the border clears while one of the two is locked: only the other scores
wall = Wall([1, 1], iron=True)
wall.drop(0, 0, GREEN, 2, 0.0)
wall.drop(1, 0, GREEN, 2, 0.0)
wall.until[0] = 9.0
shares = next(e for e in wall.tick(3.0, 1.0) if e[0] == "clear")[4]
assert shares[0][1] == 0 and shares[1][1] > 0 and wall.run == [0, 1], shares
print("rules ok")

# In the game
os.environ.setdefault("SDL_VIDEO_DRIVER", "offscreen")
from beatit import chart, game, sdl

app = game.App()
entry = app.shelf.entries[sorted(app.shelf.entries)[0]]
app.versus, app.style, app.iron = False, "Band", False
app.go(game.Join(app, entry))
join = app.screen
join.handle(sdl.Event("key", key=sdl.Key.I))
assert app.iron
join.handle(sdl.Event("pad", 7, button="rt"))
assert not app.iron
app.iron = True
for device, key in ((1, sdl.Key.A), (2, sdl.Key.LEFT)):
    join.handle(sdl.Event("key", device, key=key))
app.frame([], 0.02)
app.c.show()
app.go(game.Play(app, entry))
play = app.screen
assert play.iron and play.wall.iron
while play.band is None:
    assert not play.problem, play.problem
    app.frame([], 0.02)


class Silent:
    """Lets the test say what time it is."""
    now_ = 0.0

    def __getattr__(self, name):
        return lambda *a, **k: None


i, box = next((i, b) for i, b in enumerate(play.parts[0].boxes) if b.track not in (*chart.SPECIAL, chart.STONE, chart.WHITE) and not (b.partner or b.hold or b.mate))
play.wall.until[0] = box.time + 2
score, passed = play.tallies[0].score, play.tallies[0].passed
for other in play.parts[0].boxes[:i]:
    other.state = "gone"
play.first[0] = i
play.seats[0].x = box.x
play.advance(box.time, 0.02)
assert box.state == "gone" and play.tallies[0].score == score and play.tallies[0].passed == passed
assert not any(play.wall.piles(0)) and play.hands[0] is None
assert play.earn(0, 100, box.time) == 0 and play.earn(1, 100, box.time) == 100
assert play.earn(0, 100, box.time + 2.1) == 100
play.wall.until[0] = play.now + 3.4
play.wall.drop(1, 0, play.palette.order[0], 2, play.now)
for _ in range(3):
    app.frame([], 0.02)
app.c.show()
play.finish()
app.frame([], 0.02)
app.c.show()
assert app.screen.iron
print("iron ok")
os._exit(0)
