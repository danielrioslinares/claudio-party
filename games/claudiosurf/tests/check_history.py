"""The history of games, the profiles, the strength of the characters, and the songs in the order in which they came."""
import json
import math
import pathlib
import sys
import tempfile
import time

import numpy as np

sys.path.insert(0, str(next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())))
from beatit import balance, game, history, sdl, vector
from beatit.characters import CHARACTERS
from beatit.sdl import Event, Key
from beatit.songlist import ago

place = pathlib.Path(tempfile.mkdtemp())


def one(when, *players, versus=True, song="a"):
    return {"v": 1, "when": when, "song": song, "title": song, "artist": "", "seconds": 60, "mode": "Versus" if versus else "Band", "versus": versus, "iron": False, "lanes": 3, "hues": {"drums": "pink", "bass": "blue"},
            "players": [{"name": n, "named": not n.startswith("P"), "character": c, "level": 2, "input": "mouse", "colours": ["drums"], "score": s, "caught": 80, "passed": 100,
                         "gained": {"drums": 10, "white": 900}, "badges": ["Giant"]} for n, c, s in players]}


# The file: only ever added to, and a line that was cut off spoils nothing
copy = place / "copy" / "PC.jsonl"
h = history.History(place / "h.jsonl", copy)
h.add(one("2026-12-01 10:00:00", ("Ana", "Claudio", 900), ("P2", "Pepote", 500)))
h.save()
h.save()
first = (place / "h.jsonl").read_bytes()
assert first.count(b"\n") == 1 and copy.read_bytes() == first
(place / "h.jsonl").write_bytes(first + '{"v":1,"when":"2026-12-02","pl'.encode())
h = history.History(place / "h.jsonl", copy)
assert len(h.games) == 1
h.add(one("2026-12-03 10:00:00", ("ana", "Bigote", 700), ("Ñoño", "Claudio", 700), versus=True))
h.add(one("2026-12-04 10:00:00", ("Ana", "Claudio", 100), versus=False))
h.save()
h = history.History(place / "h.jsonl")
assert [g["when"][:10] for g in h.games] == ["2026-12-01", "2026-12-03", "2026-12-04"] and (place / "h.jsonl").read_bytes().startswith(first)

from beatit import paths
base, paths.BASE = paths.BASE, paths.own_folder()
assert paths.history_copy().parent == pathlib.Path(paths.__file__).resolve().parents[1] / "history" and paths.history_copy().suffix == ".jsonl"
paths.BASE = place
assert paths.history_copy() is None, "the portable version needs no copy"
paths.BASE = base

# Profiles: capitals make no other person, P1 and P2 are nobody
assert h.names(["Eva", "P3", "ANA"]) == ["Ana", "Ñoño", "Eva"], h.names(["Eva", "P3", "ANA"])
runs = h.runs("ANA")
assert [p["score"] for _, p in runs] == [100, 700, 900] and len(h.runs()) == 5 and h.runs("P2") == []
s = history.summary(runs)
assert (s["games"], s["versus"], s["won"], s["seconds"], s["caught"]) == (3, 2, 1, 180, 0.8), s                  # a draw is not won
assert dict(s["colours"]) == {"pink": 30} and s["badges"] == {"Giant": 3} and s["characters"][0] == {"name": "Claudio", "games": 2, "caught": 0.8, "average": 500, "best": 900}
assert history.summary([])["games"] == 0

# The strength: made-up games in which it is known. The best player nearly always takes the weakest character
names, true = [c.name for c in CHARACTERS], {"Danielote": 0.4, "Lolilla": -0.3}
luck, inside, total, plain = np.random.default_rng(5), 0, 0, []
for _ in range(20):
    games, skill, songs = [], [0.8, 0.0, -0.2, 0.1], luck.normal(0, 0.5, 12)
    for n in range(120):
        song, players = int(luck.integers(12)), []
        for k in range(int(luck.integers(1, 5))):
            c = "Lolilla" if k == 0 and luck.random() < 0.6 else names[luck.integers(len(names))]
            players.append((f"n{k}", c, int(math.exp(10 + songs[song] + skill[k] + true.get(c, 0) + luck.normal(0, 0.3)))))
        games.append(one("2026", *players, song=song))
    found, middle = balance.strength(games), sum(true.values()) / len(names)
    for c, (share, low, high, count) in found.items():
        total += 1
        inside += low <= math.exp(true.get(c, 0) - middle) - 1 <= high
        assert low < share < high and count > 0
    assert balance.verdict(*found["Danielote"][1:3]) == "stronger" and balance.verdict(*found["Lolilla"][1:3]) == "weaker"
    of = lambda c: np.mean([math.log(p["score"]) for g in games for p in g["players"] if p["character"] == c])
    plain.append(of("Lolilla") - np.mean([of(c) for c in names]))
assert inside / total > 0.93, inside / total
assert np.mean(plain) > 0, "by plain averages the weakest one looks strong"
few = balance.strength(games[:2])
assert all(balance.verdict(low, high) == "not enough games" for _, low, high, _ in few.values()) and balance.strength([]) == {}
assert balance.strength([one("2026", ("x", "Claudio", 500))]) == {}, "one character alone is not balanced, there is nothing to compare"
idle = one("2026", ("x", "Claudio", 5))
idle["players"][0]["caught"] = 10
assert balance.strength([idle]) == {}, "who does not play does not count"

# In the game
sdl.start("ClaudioSurf check")
app = game.App(canvas=vector.Canvas("ClaudioSurf check", 1600, 900, driver=b"software"))
app.save, app.lanes, app.colours, app.versus, app.potato, app.style, app.iron = lambda: None, 3, 3, True, False, "Band", False
app.settings.update(delay=0, seed=1, names=["Ana"], called=[])
app.history = history.History(place / "game.jsonl")
app.scores.runs = {}
entry = min((e for e in app.shelf.entries.values() if len(e.playable) >= 3), key=lambda e: e.seconds)


def frame(*events):
    app.frame(events, 1 / 30)
    app.c.show()


class Quiet:
    latency = delay = position = 0
    tracks = {}
    t = -1.0

    def now(self):
        return self.t

    def feed(self): ...
    def detour(self, *_): ...
    def close(self): ...


app.go(game.Join(app, entry))
frame(Event("button", 5, button=1))
frame(Event("key", 6, key=Key.A))
app.screen.call(app.crew.seats[0], "ANA")
assert app.crew.seats[0].name == "Ana", "the same person"
app.go(game.Play(app, entry))
p = app.screen
p.band = Quiet()
p.effects = type("E", (), {name: lambda *a: None for name in ("play", "tick", "hush", "soften", "close")})()
while app.screen is p:
    p.band.t += 1 / 20
    for k, seat in enumerate(app.crew.seats):
        boxes, i = p.parts[k].boxes, p.first[k]
        if i < len(boxes):
            seat.x = min(max(boxes[i].x, seat.margin), 1 - seat.margin)
    app.frame((), 1 / 20)
assert len(app.history.games) == 1
g = app.history.games[0]
json.dumps(g)
assert g["mode"] == "Versus" and g["song"] == entry.folder.name and abs(time.mktime(time.strptime(g["when"], "%Y-%m-%d %H:%M:%S")) - time.time()) < 60
for t, q in zip(p.tallies, g["players"]):
    assert q["score"] == int(t.score) and abs(sum(q["from"].values()) - q["raw"]) < 9 and q["caught"] > 0 and set(q["gained"]) <= {*g["hues"], "white", "stone", "grey"}, (q, t.score, g["hues"])
assert [(q["name"], q["named"], q["input"]) for q in g["players"]] == [("Ana", True, "mouse"), ("P2", False, "keyboard")]

# The screen
wide = app.history.games[:]
rng = np.random.default_rng(2)
for n in range(90):
    who = rng.permutation(["Ana", "Luis", "Eva", "Daniel"])[:rng.integers(1, 5)]
    fake = one(f"2026-12-{1 + n // 4:02d} 20:{n % 60:02d}:00", *[(str(w), names[rng.integers(7)], int(math.exp(rng.normal(10, 0.4)))) for w in who], versus=len(who) > 1, song=["Sweet Waltz", "Vibe Ace", "Choice"][n % 3])
    for q in fake["players"]:
        q["badges"] = [str(b.name) for b in rng.permutation(np.array(game.badges.BADGES, object))[:3]]
    app.history.games.insert(0, fake)
app.history.games.sort(key=lambda g: g["when"])
app.go(game.Songs(app))
frame(Event("key", 0, key=Key.F2))
s = app.screen
assert isinstance(s, game.Players) and s.names[0] is None and set(s.names[1:]) == {"Ana", "Luis", "Eva", "Daniel"} and not app.typing
for _ in range(100):
    frame()
    if s.strength is not None:
        break
    time.sleep(0.05)
assert set(s.strength) == set(names)
frame()


def picture(name):
    if len(sys.argv) > 1:
        from PIL import Image
        app.frame((), 0)
        Image.fromarray(sdl.screenshot(app.c.renderer)[:, :, :3]).save(pathlib.Path(sys.argv[1]) / name)


picture("everybody.png")
frame(Event("key", 0, key=Key.DOWN))
assert s.at == 1 and s.runs and all(q["name"] == s.names[1] for _, q in s.runs)
picture("one.png")
for key in (Key.PAGE_DOWN, Key.PAGE_DOWN, Key.PAGE_UP, *[Key.DOWN] * 9, Key.UP):
    frame(Event("key", 0, key=key))
assert s.at == len(s.names) - 2
x, y, w, h = dict(s.places)[2]
frame(Event("button", 1, button=1, x=(x + 5) / app.c.density, y=(y + 5) / app.c.density))
assert s.at == 2
frame(Event("wheel", 1, dy=-1, x=1000, y=500), Event("wheel", 1, dy=-1, x=100, y=500))
x, y, w, h = s.done.box
frame(Event("button", 1, button=1, x=(x + 5) / app.c.density, y=(y + 5) / app.c.density))
assert isinstance(app.screen, game.Songs)
app.history.games = []
app.go(game.Players(app))
frame()
frame(Event("key", 0, key=Key.ESCAPE))
assert isinstance(app.screen, game.Songs)

# The songs in the order in which they came
for n, e in enumerate(sorted(app.shelf.entries.values(), key=lambda e: e.title)):
    e.added = f"2026-0{1 + n * 5 % 7}-10 12:00"
app.settings["favourites"][:] = []
app.list.sort, app.list.backwards = "title", False
frame()
x, y, w, h = app.list._heads["added"]
click = lambda: frame(Event("button", 1, button=1, x=(x + w / 2) / app.c.density, y=(y + h / 2) / app.c.density))
click()
days = [e.added for e in app.list.songs()]
assert days == sorted(days, reverse=True) and len(set(days)) > 3, "the newest first"
picture("songs.png")
click()
assert [e.added for e in app.list.songs()] == days[::-1] and app.settings["sorted"] == {"by": "added", "backwards": False}, "and remembered"
again = game.SongList(app.shelf, app.jobs, None, order=app.settings["sorted"])
assert again.songs() == app.list.songs()
today = time.strftime("%Y-%m-%d %H:%M")
assert ago(today) == "today" and ago("2020-03-07 10:00") == "7 Mar 20" and ago("") == "-"
print("every game is kept, names are profiles, the characters' strength is found with its range, and songs sort by the day they came")
