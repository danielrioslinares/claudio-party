"""What friends get: the packs of the games, and how the launcher downloads them. A small web server here takes the place of
GitHub and breaks off, lies and disappears. No window, and nothing from the internet.

    python tests/check_downloads.py
"""
import hashlib
import http.server
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
sys.dont_write_bytecode = True
import portable
from common import fetch, start
from launcher import games

temp = tempfile.TemporaryDirectory()
base = pathlib.Path(temp.name)
start.HOME, games.SETTLED = base / "home", 9
fetch.WAIT = 0.02
os.environ.pop("CLAUDIO_GODOT", None), os.environ.pop("CLAUDIO_EXE", None)


class Server(http.server.BaseHTTPRequestHandler):
    files, asked, trouble = {}, [], []                           # trouble: what goes wrong with the next questions

    def do_GET(self):
        name, trouble = self.path.split("/")[-1], self.trouble.pop(0) if self.trouble else ""
        data, have = self.files.get(name), self.headers.get("Range")
        self.asked.append((name, have))
        if data is None or trouble.isdigit():
            return self.send_error(int(trouble or 404))
        begin = int(have[6:-1]) if have and trouble != "no range" else 0
        self.send_response(206 if have and trouble != "no range" else 200)
        self.send_header("Content-Length", str(len(data) - begin))
        self.end_headers()
        data = data[begin:]
        if trouble == "break":
            data = data[:len(data) // 2]
        if trouble == "lie":
            data = bytes(len(data))
        for at in range(0, len(data), 1 << 16):
            self.wfile.write(data[at:at + (1 << 16)])
            if trouble == "slow":
                time.sleep(0.05)

    def log_message(self, *_):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
server.daemon_threads, server.handle_error = True, lambda *_: None                     # somebody hangs up: that is the test
threading.Thread(target=server.serve_forever, daemon=True).start()
address = "http://127.0.0.1:{}/".format(server.server_port)

# ------------------------------------------------------------ one file
data = os.urandom(3_000_000)
Server.files["a.bin"] = data
for digest in (hashlib.sha256(data).hexdigest(), hashlib.sha512(data).hexdigest()):
    for trouble in ([], ["break"], ["break", "break", "500"], ["lie"], ["break", "no range"], ["break", "lie"]):
        Server.trouble[:], Server.asked[:], told = trouble, [], []
        file = fetch.get(address + "a.bin", base / "got" / "a.bin", len(data), digest, lambda done, size: told.append(done / size))
        assert file.read_bytes() == data and told[-1] == 1 and [f.name for f in file.parent.iterdir()] == ["a.bin"], trouble
        if trouble == ["break"]:
            assert Server.asked == [("a.bin", None), ("a.bin", "bytes=1500000-")], "it goes on where it broke off"
        file.unlink()
began = time.time()
try:
    fetch.get(address + "b.bin", base / "got" / "b.bin", 5, "0" * 64)
    raise AssertionError
except OSError as problem:
    assert "404" in str(problem) and time.time() - began < 2, "no use in trying again"
fetch.TRIES = 2
try:
    fetch.get("http://127.0.0.1:1/a.bin", base / "got" / "a.bin", 5, "0" * 64)
    raise AssertionError
except OSError as problem:
    assert "internet" in str(problem)
print("one file: goes on after the connection broke off, never takes a wrong one, and says what is wrong")

# ------------------------------------------------------------ building
portable.DIST = base / "dist"
made = portable.build(lambda text: None, address)
with zipfile.ZipFile(str(made[0])) as exe:
    packs, inside = json.loads(exe.read("launcher/packs.json").decode("utf-8")), set(exe.namelist())
assert set(packs["games"]) == set(portable.GAMES) == {f.parent.name for f in ROOT.glob("games/*/game.json")}, "no game was forgotten"
assert made[0].read_bytes()[-40:-32] == b"CLPARTY1" and {"python/pythonw.exe", "common/fetch.py", "games/cluno/party.jpg", "licences/Python.txt"} <= inside
assert not any(n.endswith((".pyc", ".jsonl", ".mp3")) or n.startswith(("history", "games/cluno/cluno")) for n in inside)
assert sorted(f.name for f in portable.DIST.iterdir()) == sorted(f.name for f in made)
for g, p in packs["games"].items():
    data = (portable.DIST / p["file"]).read_bytes()
    assert (len(data), hashlib.sha256(data).hexdigest()) == (p["size"], p["sha256"])
    assert portable.pack(g) == (p["file"], data), "the same game, the same file"
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert not any(n.endswith((".pyc", ".mp3", ".jsonl", ".exe", ".dll")) or "/tests/" in n for n in names), names
    Server.files[p["file"]] = data
print("building: {:.0f} MB for the launcher, and {}".format(made[0].stat().st_size / 1e6, ", ".join("{} {:.1f} MB".format(g, p["size"] / 1e6) for g, p in packs["games"].items())))

# ------------------------------------------------------------ every game alone
portable.DIST, portable.ENGINE = base / "alone", base / "engine" / portable.ENGINE.name
said = []
try:
    portable.build_all(said.append)
    raise AssertionError
except portable.Problem as problem:
    assert "claudiowars" in str(problem) and "cluno" not in str(problem), "one that is not possible does not stop the others"
portable.ENGINE.parent.mkdir()
portable.ENGINE.write_bytes(b"engine")
new = portable.build_all(said.append)
assert [f.name.split("-")[0] for f in new] == ["ClaudioWars"] and len(list((base / "alone" / "games").iterdir())) == 5
assert portable.build_all(said.append) == [], "nothing has changed: nothing to do"
for g in portable.GAMES:
    single, name, parts, _ = portable.alone(g)
    with zipfile.ZipFile(str(single)) as alone:
        names = set(alone.namelist())
    assert portable.mark(single) == name and len(name) < 33 and name.split("-")[0] == g[:12] and set(parts) | {"python/pythonw.exe"} <= names
    assert {n.split("/")[1] for n in names if n.startswith("games/")} == {g}
older = portable.contents
portable.contents = lambda g: dict(older(g), **{"cluno/new.py": b"#"} if g == "cluno" else {})
new = portable.build_all(said.append)
portable.contents = older
assert [f.name.split("-")[0] for f in new] == ["ClaudioParty", "claudiosurf", "claudiohero", "claudiowars", "claudiorillo", "cluno", "Cluno"], [f.name for f in new]
assert any("same version number" in line for line in said)
portable.DIST = base / "dist"
print("every game alone: only what does not match the code is built")

# ------------------------------------------------------------ playing
app = base / "app"                                               # what the .exe unpacks
with zipfile.ZipFile(str(made[0])) as exe:
    exe.extractall(str(app), [n for n in inside if not n.startswith("python/")])
games.ROOT, games.PACKS = app, packs
found = {g.id: g for g in games.find()}
assert len(found) == 5 and all(g.picture.exists() and not g.folder.exists() for g in found.values())


def follow(g, until=40):
    """Plays until something happens, and returns it with everything that was told."""
    end, told = time.time() + until, []
    while time.time() < end:
        told.append((g.doing, g.share))
        news = g.look()
        if news:
            return news, told
        time.sleep(0.01)
    raise AssertionError(told[-1])


assert found["cluno"].missing() == packs["games"]["cluno"]["size"]
assert found["claudiowars"].missing() == packs["games"]["claudiowars"]["size"] + games.GODOT["size"]
old = start.HOME / "games" / "cluno-0123456789"
old.mkdir(parents=True)
try_it = "import {0}, common.net, pathlib, sys; pathlib.Path(r'{1}').write_text({0}.__file__ + '|' + common.net.__file__); sys.exit(0)"
for g, module in (("cluno", "cluno"), ("claudiorillo", "claudiorillo"), ("claudiosurf", "beatit")):
    note = base / (g + ".txt")
    found[g].how = {"python": ["-c", try_it.format(module, note)]}
    news, told = follow(found[g].play() or found[g])
    assert news == "ended", (news, found[g].problem)
    here, common = note.read_text().split("|")
    assert pathlib.Path(here).resolve().is_relative_to(found[g].folder.resolve()) and pathlib.Path(common).resolve().is_relative_to(app.resolve()), "the game finds the common code"
    assert found[g].share is None and not found[g].missing()
    Server.asked[:] = []
    assert follow(found[g].play() or found[g])[0] == "ended" and not Server.asked, (g, Server.asked, found[g].problem)
assert not old.exists() and not list((start.HOME / "downloads").iterdir()) and len(list((start.HOME / "games").iterdir())) == 3

wars = found["claudiowars"]                                      # the game and its engine, slowly, and the player changes their mind
engine = io.BytesIO()
with zipfile.ZipFile(engine, "w") as box:
    box.writestr(games.ENGINE, os.urandom(2_000_000))
engine = engine.getvalue()
Server.files["engine.zip"] = engine
games.GODOT.update(url=address + "engine.zip", size=len(engine), digest=hashlib.sha512(engine).hexdigest())
Server.trouble[:] = ["slow"]
wars.play()
while (wars.share or 0) < 0.1:
    time.sleep(0.01)
    assert wars.look() is None
wars.cancel()
assert follow(wars)[0] == "stopped" and not wars.state and not wars.folder.exists()
Server.asked[:], began = [], {}
wars._import = lambda engine, project: began.update(engine=engine, project=project, there=(project / "project.godot").exists())
ran = subprocess.Popen
subprocess.Popen = lambda command, **how: ran([sys.executable, "-c", "pass"], **how)
try:
    news, told = follow(wars.play() or wars)
finally:
    subprocess.Popen = ran
assert news == "ended" and began["engine"] == start.HOME / "godot-4.8" / games.ENGINE and began["there"], (news, wars.problem)
assert Server.asked[0][1] is not None and [n for n, _ in Server.asked] == [packs["games"]["claudiowars"]["file"], "engine.zip"], "it goes on after Cancel"
assert any("the engine" in doing for doing, _ in told) and not wars.missing()

hero = found["claudiohero"]                                      # not on GitHub, and then it lies next to the .exe
file = packs["games"]["claudiohero"]["file"]
data = Server.files.pop(file)
assert follow(hero.play() or hero)[0] == "failed" and "404" in hero.problem
os.environ["CLAUDIO_EXE"] = str(base / "stick" / "ClaudioParty.exe")
(base / "stick").mkdir()
(base / "stick" / file).write_bytes(data)
assert not hero.missing()
hero.how = {"own": "test.py"}
subprocess.Popen = lambda command, **how: ran([sys.executable, "-c", "import sys; sys.path.insert(0, r'{}'); import claudio.paths".format(hero.folder)], **how)
os.environ["CLAUDIO_HERO_HOME"] = str(base / "hero")
try:
    assert follow(hero.play() or hero)[0] == "ended", hero.problem
finally:
    subprocess.Popen = ran
assert (base / "stick" / file).exists(), "what is not ours stays"
print("playing: each game is downloaded the first time, can be cancelled, goes on later, and runs with the common code")
server.shutdown()
