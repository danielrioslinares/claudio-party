"""The launcher without a person: every real game is complete, made-up games start, end, fail and get their engine. A player
makes a profile with a picture, changes it, joins a friend by address, hosts, and finds the hours and matches in the pages.

    python tests/check_launcher.py            (needs pygame-ce)
"""
import http.server
import json
import os
import pathlib
import struct
import sys
import tempfile
import threading
import time
import webbrowser

sys.dont_write_bytecode = True
os.environ["SDL_VIDEODRIVER"] = "dummy"
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pygame as pg
from common import fetch, net, profile, start
from launcher import door, games, news, photo, stats, window

real = games.find()
assert [g.name for g in real] == ["ClaudioSurf", "Claudio Hero", "ClaudioWars", "Claudiorillo", "Cluno"], [g.name for g in real]
for g in real:
    w, h = pg.image.load(str(g.picture)).get_size()
    assert w >= 1280 and abs(w / h - 16 / 9) < 0.01, g.name
    assert len(g.about) < 100 and not g.about.endswith(" ")
    file = {"own": lambda v: v, "godot": lambda v: v + "/project.godot", "python": lambda v: v[1].replace(".", "/") + "/__main__.py" if v[0] == "-m" else v[0]}
    (kind, what), = g.how.items()
    assert (g.folder / file[kind](what)).exists(), g.name
    assert g.id in profile.GAMES
assert [g.name for g in real if not g.online] == ["Claudio Hero"]
assert real[0].home["variable"] in (ROOT / "games" / "claudiosurf" / "beatit" / "paths.py").read_text("utf-8")
print("games: five, each with its picture and its start")

place = tempfile.TemporaryDirectory()
base = pathlib.Path(place.name) / "Software tools"
party = base / "Claudio Party"
window.SETTINGS = start.HOME = base / "home"
window.SETTINGS = window.SETTINGS / "launcher.json"
games.ROOT, games.SETTLED = party, 0.4


def add(name, order, how, files={}, **more):
    folder = party / "games" / name
    folder.mkdir(parents=True)
    for file, text in files.items():
        (folder / file).parent.mkdir(exist_ok=True)
        (folder / file).write_text(text, "utf-8")
    pg.image.save(pg.Surface((1600, 900)), str(folder / "party.png"))
    (folder / "game.json").write_text(json.dumps(dict(name=name.title(), about="A game", players="2", order=order, colour=[200, 90, 40],
                                                      picture="party.png", focus=0.5, start=how, **more)), "utf-8")


WRITE = ("import os, pathlib, sys, time\npathlib.Path('here.txt').write_text(repr([os.environ.get(k) for k in "
         "('CLAUDIO_PARTY', 'WHERE', 'CLAUDIO_GO', 'CLAUDIO_PROFILE')] + sys.argv[1:]))\n")
add("good", 1, {"python": ["play.py", "one"]}, {"play.py": WRITE + "time.sleep(1)\n"}, home={"variable": "WHERE", "folder": "Good"}, online=True)
add("bad", 2, {"python": ["play.py"]}, {"play.py": "print('hello')\nraise ValueError('no cards left')\n"})
add("own", 3, {"own": "Own game.pyw"}, {"Own game.pyw": WRITE})
add("wars", 4, {"godot": "juego"}, {"juego/a.gd": "", "juego/project.godot": ""})
(party / "games" / "broken").mkdir()
(party / "games" / "broken" / "game.json").write_text('{"name": "x"}')

keep, sys.stderr = sys.stderr, open(os.devnull, "w")
found = games.find()
sys.stderr = keep
assert [g.id for g in found] == ["good", "bad", "own", "wars"], "a broken one does not stop the others"
os.environ.update(CLAUDIO_PROFILES=str(base / "profiles"), CLAUDIO_HISTORY=str(base / "history"))
profile.GAMES += ("good",)
left = start.HOME / "playing"                                     # a launcher that was switched off while somebody played
left.mkdir(parents=True)
early = profile.make("Early")
(left / "1.json").write_text(json.dumps({"until": int(time.time()) - 500, "open": [{"who": early.id, "game": "good", "when": int(time.time()) - 1700}]}))
(left / "2.json").write_text(json.dumps({"until": int(time.time()), "open": [{"who": early.id, "game": "good", "when": int(time.time()) - 1700}]}))
w, said, moved = window.Window(found, (1000, 620)), [], []
pg.display.message_box = lambda title, text, kind: said.append((title, text))
aside, back = w.step_aside, w.come_back
w.step_aside = lambda: (moved.append("away"), aside())
w.come_back = lambda: (moved.append("back"), back())


def run(until, seconds=15):
    end = time.time() + seconds
    while not until():
        assert time.time() < end, "nothing happened"
        w.frame([], 1 / 60)
        time.sleep(0.01)


def key(k):
    w.frame([pg.event.Event(pg.KEYDOWN, key=k)], 1 / 60)


def click(pos):
    w.frame([pg.event.Event(pg.MOUSEMOTION, pos=pos, rel=(0, 0)), pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=pos), pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=pos)], 1 / 60)


def press(name):
    w.fresh = True
    w.frame([], 1 / 60)
    click(next(where for where, _, n in w.page.spots if n == name).center)


def write(text):
    w.frame([pg.event.Event(pg.TEXTINPUT, text=c) for c in text], 1 / 60)


# ------------------------------------------------------------ who plays
assert sum(s["seconds"] for s in early.sessions()) == 1200 and [f.name for f in left.iterdir()] == ["2.json"], "the hours are not lost, and the other launcher is still open"
assert isinstance(w.page, door.Who)
press("new")
assert isinstance(w.page, door.Edit)
key(pg.K_RETURN)
assert "name" in w.page.problem
write("early")
key(pg.K_RETURN)
assert "already" in w.page.problem
key(pg.K_BACKSPACE), write("x\n234567890123")
assert w.page.text == "earlx2345678"
w.frame([pg.event.Event(pg.KEYDOWN, key=pg.K_BACKSPACE, mod=pg.KMOD_CTRL)], 1 / 60)
write("Ñandú")
shot = pg.Surface((400, 300))                                     # red on the left, blue on the right. A phone held upright: turn it
shot.fill((255, 0, 0)), shot.fill((0, 0, 255), (200, 0, 200, 300))
pg.image.save(shot, str(base / "flat.jpg"))
flat = (base / "flat.jpg").read_bytes()
for order in "<>":
    for number, top, bottom in ((6, (255, 0, 0), (0, 0, 255)), (8, (0, 0, 255), (255, 0, 0))):
        tiff = {"<": b"II", ">": b"MM"}[order] + struct.pack(order + "HIHHHIHHI", 42, 8, 1, 0x0112, 3, 1, number, 0, 0)
        part = b"Exif\0\0" + tiff
        (base / "Foto ñ.jpg").write_bytes(flat[:2] + b"\xff\xe1" + struct.pack(">H", len(part) + 2) + part + flat[2:])
        turned = photo.load(str(base / "Foto ñ.jpg"))
        assert turned.get_size() == (300, 400)
        for y, want in ((20, top), (380, bottom)):
            assert all(abs(a - b) < 40 for a, b in zip(turned.get_at((150, y))[:3], want)), (order, number, y, turned.get_at((150, y)))
(base / "no picture.jpg").write_bytes(b"\xff\xd8Exif\0\0II*")
w.frame([pg.event.Event(pg.DROPFILE, file=str(base / "no picture.jpg"))], 1 / 60)
assert "picture" in w.page.problem and not w.page.cut
w.frame([pg.event.Event(pg.DROPFILE, file=str(base / "flat.jpg"))], 1 / 60)
cut, at = w.page.cut, w.page.at.center
assert (cut.size, cut.x) == (300, 50)
w.frame([pg.event.Event(pg.MOUSEMOTION, pos=at, rel=(0, 0)), pg.event.Event(pg.MOUSEWHEEL, y=5), pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=at),
         pg.event.Event(pg.MOUSEMOTION, pos=(at[0] + 900, at[1]), rel=(900, 0)), pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=at),
         pg.event.Event(pg.MOUSEMOTION, pos=at, rel=(-900, 0))], 1 / 60)
assert cut.size < 200 and cut.x == 0, "larger, and dragged as far to the left side as it goes"
press("Save")
me = w.profile
assert w.page is None and me.name == "Ñandú" and me.picture.exists() and profile.current().id == me.id
assert photo.face(me.face).get_at((24, 24))[0] > 200 > 60 > photo.face(me.face).get_at((24, 24))[2]
w.frame([], 1 / 60)
click(w.corner()[1].center)
assert isinstance(w.page, stats.Stats)
press("Change name or picture")
assert w.page.text == "Ñandú"
key(pg.K_BACKSPACE), write("u")
press("Save")
assert w.profile.name == "Ñandu" and w.profile.id == me.id and w.profile.face == me.face, "another name, the same player"
me = w.profile

good, bad, own, wars = found
for file in left.iterdir():                                       # a PC where nobody has played yet: the folder is not there
    file.unlink()
left.rmdir()
for k in (pg.K_RIGHT, pg.K_RIGHT, pg.K_LEFT, pg.K_LEFT, pg.K_LEFT):
    key(k)
assert w.at == 3, "round the corner"
key(pg.K_1)
run(lambda: w.room == [1, 0, 0, 0])
e = w.edges()
assert abs(e[-1] - w.w) < 1e-6 and e[1] > 2.5 * (e[2] - e[1])
for n in range(4):
    for y in (w.top + 2, w.h - 2):                               # the panels are slanted
        middle = (e[n] + e[n + 1]) / 2 + w.lean * (0.5 - (y - w.top) / w.high)
        assert w.panel_at((middle, y)) == n
assert w.panel_at((10, 5)) is None
b = w.button()
w.frame([pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=b.center), pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=b.center)], 1 / 60)
assert good.state == "starting"
run(lambda: good.state == "playing")
assert moved == ["away"]
good.play()
run(lambda: not good.state)
assert moved == ["away", "back"] and not said
there = eval((good.folder / "here.txt").read_text())
assert there[0] is None and there[1].lower().endswith("good") and there[2:] == ["", me.id, "one"], there
assert [s["game"] for s in me.sessions()] == ["good"] and 1 <= me.sessions()[0]["seconds"] < 9 and not (left / (str(os.getpid()) + ".json")).exists()

# ------------------------------------------------------------ friends
click(w.buttons()[1][0].center)
run(lambda: not good.state)
assert eval((good.folder / "here.txt").read_text())[2] == "host"
host = net.listening(0)
port = host.getsockname()[1]


def door_of(answers):
    for answer in answers:
        sock, _ = host.accept()
        with sock:
            sock.recv(99)
            sock.sendall((json.dumps(answer) + "\n").encode())


threading.Thread(target=door_of, args=([net.about("chess", 1, "Leo", 1), net.about("good", 1, "Leo", 1)],), daemon=True).start()
key(pg.K_j)
assert isinstance(w.page, door.Join)
w.page.write("no address!")
key(pg.K_RETURN)
assert "no address" in w.page.problem
w.page.write("127.0.0.1:1")
key(pg.K_RETURN)
run(lambda: "Nobody" in w.page.problem)
w.page.write("127.0.0.1:%d" % port)
key(pg.K_RETURN)
run(lambda: "chess" in w.page.problem)
key(pg.K_RETURN)
run(lambda: good.state)
assert w.page is None
run(lambda: not good.state)
assert eval((good.folder / "here.txt").read_text())[2] == "join 127.0.0.1:%d" % port
ears = net.Beacon(lambda: net.about("good", 1, "Leo", 1, 4, port))
key(pg.K_j)
assert w.page.text == "127.0.0.1:%d" % port, "the last address"
if hasattr(ears, "port"):
    run(lambda: w.page.games())
    w.fresh = True
    w.frame([], 1 / 60)
    click(w.page.spots[-1][0].center)
    run(lambda: not good.state)
    assert eval((good.folder / "here.txt").read_text())[2].endswith(":%d" % port)
ears.stop()
w.open(None)
while len(moved) > 2:
    moved.pop()
assert not said

key(pg.K_2), key(pg.K_RETURN)
run(lambda: said)
assert "no cards left" in said[0][1] and not bad.state and said.pop()[0] == "Bad"
os.environ["CLAUDIO_PYTHON"] = sys.executable
key(pg.K_3), key(pg.K_RETURN)
run(lambda: not own.state)
assert eval((own.folder / "here.txt").read_text())[0] == "1", "it knows that the launcher waits"
assert len(w.buttons()) == 1, "nothing to host there"
key(pg.K_h)
assert not own.state
assert not said

fetch.WAIT = 0.01
games.GODOT["url"] = "http://127.0.0.1:1/engine.zip"              # the rest of the downloads is in check_downloads.py
key(pg.K_4)
run(lambda: w.room[3] == 1)
assert w.score(wars) == "Downloads 70 MB first" and [b[1] for b in w.buttons()] == ["Play"]
key(pg.K_RETURN)
run(lambda: said)
assert "internet" in said.pop()[1] and not wars.state
wars.state, wars.problem, wars.doing, wars.share, wars.stopped = "starting", "", "Downloading Wars, 3 of 9 MB", 0.3, False
w.fresh = True
w.frame([], 1 / 60)
(where, text, _), = w.buttons()
assert text == "Cancel" and w.screen.get_rect().contains(where)
click(where.center)
assert wars.stopped and w.running
wars.stopped = False
key(pg.K_ESCAPE)
assert wars.stopped and w.running, "Esc ends the download and not the launcher"
wars.state, wars.share = "", None
before = base / "Old wars" / "godot"                              # the engine is in the folder where the game was before
before.mkdir(parents=True)
if os.name != "nt":
    for name in (games.ENGINE, games.HELPER):
        (before / name).write_text('#!/bin/sh\ncase "$*" in *--import*) mkdir -p "$3/.godot"; echo x > "$3/.godot/global_script_class_cache.cfg"; echo import >> "$3/log";; *) echo "$*" >> "$2/log";; esac\n')
        os.chmod(str(before / name), 0o755)
    for turn in (1, 2):
        key(pg.K_RETURN)
        run(lambda: not wars.state)
        assert not said, said
    log = (wars.folder / "juego" / "log").read_text().split("\n")
    assert log[0] == "import" and len(log) == 4 and "import" not in log[1:], "the project is read once"
    assert wars._find_engine() == before / games.ENGINE and not wars.missing()
# ------------------------------------------------------------ the pages, with matches
zoe = profile.make("Zoe")
for n in range(30):
    cards = [p.card("good") for p in (me, zoe)]
    m = profile.match("good", "1", "Duel", time.time() - 86400 * (30 - n), [profile.player(c, 1 + (n + k) % 2, 7, Points=n * (k + 1)) for k, c in enumerate(cards)], True)
    m["seconds"] = 600.0
    assert len(profile.keep(m, cards)) == 2
w.sign_in(me)
w.open(w.stats())
assert w.page.of["good"]["won"] == 15 and w.page.of["good"]["could"] == 30 and w.page.people[0]["matches"] == 30
for tab in ("Good", "Bad", "People", "Overview"):
    press(tab)
    assert w.page.tab == tab
    for y in range(w.top, w.h, 40):                                # notes next to the mouse
        w.frame([pg.event.Event(pg.MOUSEMOTION, pos=(int(w.w * 0.7), y), rel=(0, 0))], 1 / 60)
key(pg.K_RIGHT)
assert w.page.tab == "Good"
key(pg.K_ESCAPE)
assert w.page is None and w.running and "ELO" in w.score(good)
for size in ((1920, 1080), (700, 500), (2560, 1000), (600, 900)):
    w.screen = pg.display.set_mode(size, pg.RESIZABLE)
    w.fit()
    for n in range(4):
        w.choose(n)
        for _ in range(4):
            w.frame([], 0.03)
    for page in (door.Who(w), door.Edit(w), door.Edit(w, me), door.Join(w), stats.Stats(w), stats.Stats(w, "Good"), stats.Stats(w, "People")):
        w.open(page)
        w.frame([], 0.03)
        for where, _, name in page.spots:
            assert w.screen.get_rect().contains(where) or size[0] < size[1] or size[0] < 800, (size, page, name, where)
        for _ in range(len(page.spots) + 1):
            key(pg.K_TAB)
w.open(None)
w.choose(0)

# ------------------------------------------------------------ a newer version
class GitHub(http.server.BaseHTTPRequestHandler):
    """Has the list of the newest release."""
    there = None

    def do_GET(self):
        right = self.path == "/me/party/releases/latest/download/games.json" and self.there
        self.send_response(200 if right else 404)
        self.end_headers()
        self.wfile.write(json.dumps(self.there).encode() if right else b"")

    def log_message(self, *_):
        pass


web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), GitHub)
threading.Thread(target=web.serve_forever, daemon=True).start()
there, opened = "http://127.0.0.1:{}/me/party".format(web.server_port), []
webbrowser.open = opened.append
pack = {"file": "common-0123456789.zip", "release": "v0.9", "sha256": "0" * 64, "size": 5}


def ask(newest, version, base=there, release="0.10"):
    """newest: the version of the newest launcher."""
    own = {"format": 1, "release": version, "version": version, "python": "p", "base": base, "common": pack, "games": {}}
    GitHub.there = newest and dict(own, release=release, launcher={"version": newest})
    n = news.News(own)
    n.wait(9)
    return n


assert not news.News({}).thread, "started from the folder: nobody is asked"
for newest, version, want in (("0.10", "0.9", "0.10"), ("0.9", "0.9", None), ("0.8", "0.9", None), ("1.0", "1", None), ("1", "0.9", "1"), ("0.9.1", "0.9", "0.9.1"), (None, "0.9", None)):
    assert ask(newest, version).newer == want, (newest, version)
n = ask("0.9", "0.9")
assert n.fresh and n.list["release"] == "0.10" and not n.newer, "newer games, the same launcher"
n = ask("1", "0.9", "http://127.0.0.1:1/me/party")
assert n.newer is None and not n.fresh, "no internet: no word"
w.open(door.Join(w))
w.news, w.asked = ask("0.10", "0.9"), False
w.frame([], 1 / 60)
assert isinstance(w.page, door.Join), "not on top of another page"
w.open(None)
w.frame([], 1 / 60)
assert isinstance(w.page, news.Newer)
key(pg.K_RETURN)
assert isinstance(w.page, news.Newer) and not opened and not good.state, "Enter for a game does not open the browser by accident"
press("Not now")
w.frame([], 1 / 60)
assert w.page is None and not opened, "asked once"
w.news, w.asked = ask("0.10", "0.9"), False
good.play()
w.frame([], 1 / 60)
assert w.page is None, "not while a game runs"
run(lambda: not good.state)
run(lambda: isinstance(w.page, news.Newer))
press("Open download page")
assert w.page is None and opened == [there + "/releases/latest"]
web.shutdown()
print("newer versions: it asks once, at the right moment, and opens the page of the newest release")

many = len(me.sessions())
games.Hours.EVERY = 0.1
w.play()
run(lambda: good.state == "playing")
run(lambda: (left / (str(os.getpid()) + ".json")).exists())
assert json.loads((left / (str(os.getpid()) + ".json")).read_text())["open"][0]["who"] == me.id, "noted while somebody plays"
pg.event.post(pg.event.Event(pg.QUIT))
w.run()                                                           # the window closes, and it waits for the game
assert not w.running and not good.state and len(me.sessions()) == many + 1
place.cleanup()
print("launcher: games start, end, fail with a reason, and get their engine; the window steps aside and comes back")
print("players: a profile with a picture, hours, matches and ELO; joining by address and in the network, hosting")
