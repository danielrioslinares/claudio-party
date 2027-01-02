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
import release
from common import fetch, start
from launcher import games
from launcher import news as lists

temp = tempfile.TemporaryDirectory()
base = pathlib.Path(temp.name)
start.HOME, games.SETTLED = base / "home", 9
fetch.WAIT = 0.02
os.environ.pop("CLAUDIO_GODOT", None), os.environ.pop("CLAUDIO_EXE", None)


class Server(http.server.BaseHTTPRequestHandler):
    """GitHub: releases with files, its interface for programs, and single files."""
    files, asked, trouble = {}, [], []                           # trouble: what goes wrong with the next questions
    releases = []                                                # as GitHub tells them, the newest first, and the content of each file

    def tell(self, what, code=200):
        data = json.dumps(what).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def find(self, tag):
        return next((r for r in self.releases if r["tag_name"] == tag and not r["draft"]), None)

    def do_POST(self):
        if "/assets?" in self.path:
            r, data = next(r for r in self.releases if str(r["id"]) == self.path.split("/")[-2]), self.body()
            if self.trouble and self.trouble.pop(0) == "500":
                return self.send_error(500)
            new = {"id": len(r["data"]) + 1000 * r["id"], "name": self.path.split("name=")[1], "size": len(data), "state": "uploaded", "digest": "sha256:" + hashlib.sha256(data).hexdigest()}
            r["assets"].append(new)
            r["data"][new["id"]] = data
            return self.tell(new, 201)
        r = dict(json.loads(self.body()), id=len(self.releases) + 1, assets=[], data={}, prerelease=False, html_url="page")
        self.releases.insert(0, r)
        self.tell({k: v for k, v in r.items() if k != "data"}, 201)

    def do_PATCH(self):
        if "/assets/" in self.path:
            found = next(a for r in self.releases for a in r["assets"] if str(a["id"]) == self.path.split("/")[-1])
            found.update(json.loads(self.body()))
            return self.tell(found)
        r = next(r for r in self.releases if str(r["id"]) == self.path.split("/")[-1])
        r.update(json.loads(self.body()))
        self.tell({k: v for k, v in r.items() if k != "data"})

    def do_DELETE(self):
        if "/assets/" in self.path:
            for r in self.releases:
                r["assets"][:] = [a for a in r["assets"] if str(a["id"]) != self.path.split("/")[-1]]
            self.send_response(204)
            return self.end_headers()
        self.releases[:] = [r for r in self.releases if str(r["id"]) != self.path.split("/")[-1]]
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        parts, data = self.path.split("?")[0].strip("/").split("/"), None
        if parts[0] == "repos":
            if len(parts) == 3:
                return self.tell({"private": False})
            if parts[-2] == "tags":
                r = self.find(parts[-1])
                return self.tell({k: v for k, v in r.items() if k != "data"}) if r else self.send_error(404)
            seen = [r for r in self.releases if not r["draft"] or self.headers.get("Authorization")]
            return self.tell([{k: v for k, v in r.items() if k != "data"} for r in seen])
        name, trouble = parts[-1], self.trouble.pop(0) if self.trouble else ""
        if "releases" in parts:
            r = next((r for r in self.releases if not r["draft"]), None) if parts[3] == "latest" else self.find(parts[4])
            data = next((r["data"][a["id"]] for a in r["assets"] if a["name"] == name), None) if r else None
        have = self.headers.get("Range")
        data = self.files.get(name) if data is None else data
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

# ------------------------------------------------------------ building and publishing
portable.DIST, portable.API, base_url = base / "dist", address.rstrip("/"), address + "me/party"
release.Releases.API = release.Releases.UPLOADS = address.rstrip("/")
release.Repository.WAIT = 0.01
portable.repository = lambda: base_url
number, said, older = ["1.0"], [], portable.contents
portable.version = lambda: number[0]


def publish():
    """What the release tool does, without Git. Returns the names of the uploaded files."""
    files, new = portable.build(said.append, "key", strict=True)
    release.Releases(base_url + ".git", "key", said.append).publish("v" + number[0], "x", "x", files)
    release.Repository.check(release.Repository(said.append), base_url)
    assert "Checked" in said[-1], said[-1]
    return [f.name for f in files], new


def change(**files):
    """Another content: game="text"."""
    portable.contents = lambda g: dict(older(g), **{g + "/new.txt": files[g].encode()} if g in files else {})


Server.releases.append({"id": 0, "tag_name": "v0.9", "draft": False, "prerelease": False, "assets": [], "data": {}})         # one from before there was a list
first, _ = publish()
listed = json.loads((portable.DIST / "games.json").read_text())
assert first[0] == "ClaudioParty-1.0.exe" and first[-1] == "games.json" and len(first) == 8, first
exe = portable.DIST / first[0]
with zipfile.ZipFile(str(exe)) as box:
    packs, inside = json.loads(box.read("launcher/packs.json").decode("utf-8")), set(box.namelist())
assert set(packs["games"]) == set(portable.GAMES) == {f.parent.name for f in ROOT.glob("games/*/game.json")}, "no game was forgotten"
assert portable.mark(exe).startswith("party-1.0-") and {"python/pythonw.exe", "common/fetch.py", "games/cluno/party.jpg", "licences/Python.txt"} <= inside
assert not any(n.endswith((".pyc", ".jsonl", ".mp3", "voice.py", "SDL3.dll", "single.py")) or n.startswith(("history", "games/cluno/cluno")) for n in inside)
for g, p in [("common", listed["common"])] + list(listed["games"].items()):
    data = (portable.DIST / p["file"]).read_bytes()
    assert (len(data), hashlib.sha256(data).hexdigest(), p["release"]) == (p["size"], p["sha256"], "v1.0") and lists.fine(p)
    assert portable.pack(g) == (p["file"], data), "the same game, the same file"
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert not any(n.endswith((".pyc", ".mp3", ".jsonl", ".exe")) or "/tests/" in n or "runtime" in n for n in names), names
print("building: {:.0f} MB for the launcher, {:.1f} MB of shared code, and {}".format(exe.stat().st_size / 1e6, listed["common"]["size"] / 1e6, ", ".join("{} {:.1f} MB".format(g, p["size"] / 1e6) for g, p in packs["games"].items())))

was = exe.read_bytes()
number[0] = "1.1"                                                # one game is new
change(cluno="a")
files, new = publish()
second = json.loads((portable.DIST / "games.json").read_text())
pack = second["games"]["cluno"]["file"]
assert files == ["ClaudioParty-1.0.exe", pack, "games.json"] and [f.name for f in new] == [pack], (files, new)
assert exe.read_bytes() == was and second["launcher"]["version"] == "1.0", "the launcher is the same file as before"
assert second["games"]["cluno"]["release"] == "v1.1" and {p["release"] for g, p in second["games"].items() if g != "cluno"} == {second["common"]["release"]} == {"v1.0"}
assert not (portable.DIST / first[-2]).exists() and len(list(portable.DIST.iterdir())) == 8, "the older one is deleted"
number[0] = "1.2"                                                # nothing is new, on a PC without the folder dist
portable.DIST = base / "other PC"
files, _ = publish()
assert files == ["ClaudioParty-1.0.exe", "games.json"] and (portable.DIST / files[0]).read_bytes() == was, files
number[0] = "1.3"                                                # the launcher is new, and the upload breaks off
really = portable.launcher_files
portable.launcher_files = lambda: dict(really(), x=b"1")
Server.trouble[:] = ["", "", "500"]                              # the older list, the launcher, and then the list
try:
    publish()
    raise AssertionError
except release.Problem as problem:
    assert "500" in str(problem) and Server.releases[0]["tag_name"] == "v1.2", "nothing half is left"
Server.trouble[:] = []
Server.releases.insert(0, {"id": 77, "tag_name": "v1.3", "draft": True, "prerelease": False, "assets": [], "data": {}, "html_url": "page"})        # the window was closed during an upload
files, _ = publish()
assert files == ["ClaudioParty-1.3.exe", "games.json"] and Server.releases[0]["id"] == 77 and not Server.releases[0]["draft"]
assert sorted(f.name for f in portable.DIST.glob("*.exe")) == ["ClaudioParty-1.3.exe"], "the older launcher is deleted"
try:
    portable.build(said.append, strict=True, base="http://127.0.0.1:1/me/party") if False else None
    portable.API = "http://127.0.0.1:1"
    portable.build(said.append, strict=True)
    raise AssertionError
except portable.Problem as problem:
    assert "connection" in str(problem)
assert portable.build(said.append)[1] == [], "without internet it still builds"
portable.API, portable.launcher_files = address.rstrip("/"), really
print("publishing: only what is new is uploaded, the launcher stays the same file, older ones are deleted, and an interrupted upload does no harm")

# ------------------------------------------------------------ every game alone
change()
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
number[0] = "1.4"
assert [f.name for f in portable.build_all(said.append)] == ["ClaudioParty-1.4.exe"], "another release does not change the games"
for g in portable.GAMES:
    single, name, parts, _ = portable.alone(g)
    with zipfile.ZipFile(str(single)) as alone:
        names = set(alone.namelist())
    assert portable.mark(single) == name and len(name) < 33 and name.split("-")[0] == g[:12] and set(parts) | {"python/pythonw.exe"} <= names
    assert {n.split("/")[1] for n in names if n.startswith("games/")} == {g}
    assert ("common/voice.py" in names) == (g not in ("claudiohero", "claudiowars"))
change(cluno="b")
new = portable.build_all(said.append)
assert [f.name.split("-")[0] for f in new] == ["cluno", "Cluno"], [f.name for f in new]
assert any("same version number" in line for line in said)
was, which = [f for f in (base / "alone" / "games").iterdir() if f.name.startswith("Cluno-")], portable.game_version
(base / "alone" / "games" / "Cluno-mine.exe").write_bytes(b"not made here")
portable.game_version = lambda g: "9.9" if g == "cluno" else which(g)
assert [f.name for f in portable.build_all(said.append)] == ["Cluno-9.9.exe"]
assert sorted(f.name for f in (base / "alone" / "games").glob("Cluno-*")) == ["Cluno-9.9.exe", "Cluno-mine.exe"] and not was[0].exists(), "the older version is deleted, and nothing else"
portable.game_version = which
print("every game alone: only what does not match the code is built, and older versions are deleted")

# ------------------------------------------------------------ playing
app = base / "app"                                               # what the .exe of 1.0 unpacks. Meanwhile 1.3 is the newest
with zipfile.ZipFile(io.BytesIO(exe.read_bytes() if exe.exists() else next(r for r in Server.releases if r["tag_name"] == "v1.0")["data"][1000])) as box:
    box.extractall(str(app), [n for n in inside if not n.startswith("python/")])
games.ROOT, games.PACKS = app, packs
offline = {g.id: g for g in games.find()}
assert offline["cluno"].pack["release"] == "v1.0" and offline["claudiowars"].common is None
found, latest = {g.id: g for g in games.find()}, lists.News()
latest.wait(9)
assert latest.fresh and latest.newer == "1.3" and latest.list["release"] == "1.3"
packs = latest.list
for g in found.values():
    g.news = latest
    g.take(latest.list)
assert found["cluno"].pack["release"] == "v1.1" and found["cluno"].folder != offline["cluno"].folder, "a newer game without a new launcher"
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


assert found["cluno"].missing() == packs["games"]["cluno"]["size"] + packs["common"]["size"]
assert found["claudiowars"].missing() == packs["games"]["claudiowars"]["size"] + games.GODOT["size"]
old = start.HOME / "games" / "cluno-0123456789"
old.mkdir(parents=True)
try_it = "import {0}, common.net, pathlib, sys; pathlib.Path(r'{1}').write_text({0}.__file__ + '|' + common.net.__file__); sys.exit(0)"
for g, module in (("cluno", "cluno"), ("claudiorillo", "claudiorillo"), ("claudiosurf", "beatit")):
    note = base / (g + ".txt")
    packs["games"][g]["game"]["start"] = {"python": ["-c", try_it.format(module, note)]}
    news, told = follow(found[g].play() or found[g])
    assert news == "ended", (g, news, found[g].problem, found[g].log.read_text()[-500:], time.time() - found[g].began)
    here, common = note.read_text().split("|")
    assert pathlib.Path(here).resolve().is_relative_to(found[g].folder.resolve()) and pathlib.Path(common).resolve().is_relative_to((start.HOME / "games" / packs["common"]["file"][:-4]).resolve()), "the game finds the common code"
    assert found[g].share is None and not found[g].missing()
    Server.asked[:] = []
    assert follow(found[g].play() or found[g])[0] == "ended" and not Server.asked, (g, Server.asked, found[g].problem)
assert not old.exists() and not list((start.HOME / "downloads").iterdir()) and len(list((start.HOME / "games").iterdir())) == 4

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
hidden = next(r for r in Server.releases if r["tag_name"] == "v1.0")
data = hidden["data"][next(a["id"] for a in hidden["assets"] if a["name"] == file)]
hidden["draft"] = True
assert follow(hero.play() or hero)[0] == "failed" and "404" in hero.problem
os.environ["CLAUDIO_EXE"] = str(base / "stick" / "ClaudioParty.exe")
(base / "stick").mkdir()
(base / "stick" / file).write_bytes(data)
assert not hero.missing()
packs["games"]["claudiohero"]["game"]["start"] = {"own": "test.py"}
subprocess.Popen = lambda command, **how: ran([sys.executable, "-c", "import sys; sys.path.insert(0, r'{}'); import claudio.paths".format(hero.folder)], **how)
os.environ["CLAUDIO_HERO_HOME"] = str(base / "hero")
try:
    assert follow(hero.play() or hero)[0] == "ended", hero.problem
finally:
    subprocess.Popen = ran
assert (base / "stick" / file).exists(), "what is not ours stays"

cluno = offline["cluno"]                                         # without internet: the older game is better than none
gone = lists.News(dict(packs, base="http://127.0.0.1:1/me/party"))
gone.wait(9)
assert gone.list["release"] == "1.3" and not gone.fresh and not gone.newer, "the last list is remembered"
cluno.folder.mkdir()
os.utime(str(cluno.folder), (1, 1))
there = start.HOME / "games" / packs["games"]["cluno"]["file"][:-4]
there.rename(there.with_name("away"))
games.PACKS = dict(packs, base="http://127.0.0.1:1/me/party")
cluno.news, cluno.how = gone, None
subprocess.Popen = None
assert cluno._install(packs["games"]["cluno"], "the game").name == offline["cluno"].folder.name
subprocess.Popen = ran
for bad in ({"format": 2}, {"python": "other"}, {"common": dict(packs["common"], file="../x.zip")}, {"games": {"cluno": dict(packs["games"]["cluno"], release="../v1")}}):
    assert not gone.fits(dict(packs, **bad)), bad
print("playing: each game is downloaded the first time, can be cancelled, goes on later, and runs with the common code")

# ------------------------------------------------------------ deleting releases
hidden["draft"] = False
portable.DIST = base / "third PC"                                # has none of the files
hub = release.Releases(base_url + ".git", "key", said.append)
ids = {r["tag_name"]: r["id"] for r, _ in hub.all()}
newest, there = hub.newest(hub.all())
assert newest["tag_name"] == "v1.3" and {p["release"] for p in hub.packs(there)} == {"v1.0", "v1.1", "v1.3"}
try:
    hub.remove([ids["v1.3"]])
    raise AssertionError
except release.Problem as problem:
    assert "stays" in str(problem)
Server.trouble[:] = ["", "lie"]                                  # a game arrives broken: nothing may be lost
try:
    hub.remove([ids["v1.0"]])
    raise AssertionError
except release.Problem as problem:
    assert "Nothing was deleted" in str(problem) and len(hub.all()) == len(ids)
Server.trouble[:] = []
assert hub.remove([ids["v0.9"], ids["v1.2"]]) > 30e6 and set(r["tag_name"] for r, _ in hub.all()) == {"v1.0", "v1.1", "v1.3"}
hub.remove([ids["v1.0"], ids["v1.1"]])
assert [r["tag_name"] for r, _ in hub.all()] == ["v1.3"]
number[0] = "1.3"
release.Repository.check(release.Repository(said.append), base_url)
assert "Checked" in said[-1], said[-1]
fresh = lists.News(dict(packs, base=base_url))
fresh.wait(9)
assert fresh.fresh and {p["release"] for p in hub.packs(fresh.list)} == {"v1.3"}, "a launcher finds everything in the one that is left"
print("deleting releases: what is still needed moves to the newest one before, and if that fails nothing is deleted")

server.shutdown()
