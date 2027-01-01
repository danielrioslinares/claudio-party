"""The search and the favourites in the song list, and the grey stones that only go at the bottom of a lane."""
import pathlib
import random
import sys
import types

sys.path.insert(0, str(next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())))
from beatit import chart, game, sdl, vector
from beatit.crew import Seat
from beatit.sdl import Event, Key
from beatit.stack import CASCADE, GREY, PATIENCE, STONE, Wall

# Stones
wall = Wall([3, 3])
wall.drop(0, 0, "a", 2, 0.0)
wall.drop(0, 0, STONE, 1, 0.1)
wall.drop(0, 0, STONE, 1, 0.1)
wall.drop(0, 1, "a", 1, 0.2)
wall.tick(1.0, 0.5)
assert [b.track for b in wall.lanes[0]] == ["a", STONE, STONE] and not wall.groups
wall.drop(0, 1, "a", 1, 1.0)                                       # a group right next to them clears: they stay and fall
events = wall.tick(1.0 + PATIENCE + 0.01, 0.0)
assert [e[0] for e in events] == ["clear"] and len(wall.lanes[0]) == 2
events = wall.tick(3.0, 1.0) + wall.tick(3.1, 1.0)
assert events == [("sunk", 0, 0, 1)] * 2 and not any(wall.lanes)
wall.drop(1, 0, STONE, 1, 4.0)
assert not wall.tick(4.0, 0.01) and wall.tick(4.5, 1.0) == [("sunk", 1, 0, 1)], "it falls first, then it goes"
wall.drop(1, 0, "b", 1, 5.0)
wall.drop(1, 0, STONE, 1, 5.0)
assert not wall.finish(6.0) and len(wall.lanes[3]) == 2, "with something under it, it stays at the end"

sdl.start("ClaudioSurf check")
app = game.App(canvas=vector.Canvas("ClaudioSurf check", 1280, 720, driver=b"software"))
app.save, app.settings["delay"] = lambda: None, 0
app.list.save = app.save
for entry in app.shelf.entries.values():
    for versus in (False, True):
        seats = [Seat(False, k) for k in range(3)]
        for seat in seats:
            seat.bundle, seat.level = tuple(entry.playable[:3]), 2
        parts = chart.build(entry.song, seats, versus, 3)
        before = [len(p.boxes) for p in parts]
        chart.add_stones(entry.song, parts, versus, random.Random(3))
        found = [[b.time for b in p.boxes if b.track == STONE] for p in parts]
        assert before == [len(p.boxes) for p in parts] and all(1 <= len(f) <= max(1, round(entry.seconds / chart.STONES)) for f in found), (entry.title, found)
        assert not versus or found[0] == found[1] == found[2], "versus: the same for all"

# In the real game: caught, it lies there, no ability touches its colour, and it brings points at the bottom
entry = next(iter(app.shelf.entries.values()))
app.go(game.Join(app, entry))
app.frame([Event("button", 5, button=1)], 1 / 60)
p = game.Play(app, entry)
p.effects = None
a, b = p.seats[0].bundle[:2]
box = chart.Box(1.0, 0.0, STONE, 1, 1.0, 0, 0.5, 0.3)
passed = p.tallies[0].passed
p.parts[0].boxes[:], p.first[0] = [box], 0
p.looks[0].update(alpha=[1.0], rgb=[(1, 1, 1)])
p.miss(0, 0, box)
assert p.tallies[0].passed == passed and not any(p.wall.lanes), "skipping one costs nothing"
from beatit.abilities import ABILITIES
p.wall.drop(0, 1, a, 1, 0.0)
p.wall.drop(0, 1, STONE, 1, 0.0)
p.seats[0].x, p.now = 0.5, 0.0
ABILITIES["Zazota"](p, 0).press(1)
assert p.wall.top(0, 1).track == STONE
pepote = ABILITIES["Pepote"](p, 0)
assert not pepote.take(box, 1)
score = p.tallies[0].score
p.settle([("sunk", 0, 1, 1)], 5.0)
assert p.tallies[0].score == score + game.STONE_WORTH
p.leave()

# The list
songs = game.Songs(app)
app.go(songs)
frame = lambda *e: (app.frame(e, 1 / 60), app.c.show())
frame()
assert app.typing
everything = list(app.list.songs())
assert len(everything) > 3
last = everything[-1]
frame(Event("key", 1, key=Key.O), Event("text", path="o"))
assert app.panel is None and app.list.search == "o", "letters go to the search"
frame(Event("key", 1, key=Key.BACKSPACE))
assert app.list.search == "" and app.list.songs() == everything
word = last.title.split()[0]
frame(Event("text", path=word.upper()))
assert last in app.list.songs() and len(app.list.songs()) < len(everything) and app.list.picked == app.list.songs()[0].folder.name
frame(Event("text", path="zzzz"))
assert not app.list.songs() and app.list.picked is None
frame(Event("key", 1, key=Key.ENTER))
assert app.screen is songs
frame(Event("key", 1, key=Key.ESCAPE))
assert app.running and app.list.songs() == everything, "Esc shows all again"
from beatit.songlist import plain
assert plain("Canción ÑU") == "cancion nu"
frame(Event("key", 1, key=Key.END), Event("key", 1, key=Key.END))
assert app.list.picked == last.folder.name
frame(Event("key", 1, key=Key.TAB))
assert app.list.songs()[0] is last and app.settings["favourites"] == [last.folder.name]
for sort in app.list.SORTS:
    for app.list.backwards in (False, True):
        app.list.sort = sort
        assert app.list.songs()[0] is last, "on top in any order"
app.list.sort, app.list.backwards = "title", False
app.list.scroll = 0
frame()
x, y = app.list.area[0] + 10, app.list.area[1] + 1.5 * app.list.row
second = app.list.rows()[1]
frame(Event("button", 1, button=1, x=x / app.c.density, y=y / app.c.density))
assert app.screen is songs and second.folder.name in app.settings["favourites"], "the star does not start the song"
frame(Event("pad", 3, button="y"))
assert app.panel, "a gamepad still opens the options"
frame()
assert not app.typing
app.options(False)
frame()
assert app.typing
app.go(game.Join(app, last))
frame()
assert not app.typing
print("stones only go at the bottom, the search finds songs, and favourites stay on top")
