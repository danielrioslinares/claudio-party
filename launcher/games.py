"""The games: every games/*/game.json. How each one starts, and what to say when it does not.

name, about, players, order, colour    what the launcher shows
online                                 friends can join it with an address: it understands CLAUDIO_GO, see common/net.py
picture, focus                         a picture of 16:9 in the game's folder, and which part of it matters (0 left, 1 right)
start                                  {"python": [...]}  arguments for the Python that the games share
                                       {"own": "x.pyw"}   a file that brings its own Python. It gets the one that opened the launcher
                                       {"godot": "x"}     a Godot project in this folder
home                                   optional: {"variable": ..., "folder": ...} tells the game where its data is, in %LOCALAPPDATA%
told                                   optional: a file in `home` that the game writes when it has shown a message of its own

In the .exe for friends only game.json and the picture are there. packs.json, which tools/portable.py writes, says where the rest
of each game is on GitHub. It is downloaded when somebody plays the game, into %LOCALAPPDATA%\\ClaudioParty\\games. The name of a
pack changes with its content, so a game that stays the same in a new version of Claudio Party is not downloaded again.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import time
import zipfile

from common import fetch, profile, start
from common.files import read_json, user_folder, write_json

ROOT = pathlib.Path(__file__).resolve().parents[1]
ENGINE = "Godot_v4.8-stable_win64.exe"
HELPER = "Godot_v4.8-stable_win64_console.exe"                  # the same engine for the command line, see "Crear exe.bat"
GODOT = {"url": "https://github.com/godotengine/godot/releases/download/4.8-stable/Godot_v4.8-stable_win64.exe.zip", "size": 70001334, "digest":
         "77434f7784af1cdec189904028a8ba1fe491c101d95eed480f9fe09d960eb33c06bd1115b03f5ad70a644315973b869296eb1cc9b8be45940b0acce4a0dd9b7a"}
PACKS = read_json(pathlib.Path(__file__).with_name("packs.json"), {})
HIDDEN = {"creationflags": 0x08000000} if os.name == "nt" else {}
SETTLED = 2.5                                                   # seconds until a game that still runs counts as started


class Game:
    def __init__(self, file):
        self.folder, data = file.parent, json.loads(file.read_text("utf-8"))
        self.id, self.name, self.about, self.players = self.folder.name, data["name"], data["about"], data["players"]
        self.pack = self.common = self.news = None               # news: knows the newest list, if the games are downloaded
        self.order, self.colour, self.online = data["order"], tuple(data["colour"]), data.get("online", False)
        self.picture, self.focus = self.folder / data["picture"], data["focus"]
        self.how, self.home, self.told = data["start"], data.get("home"), data.get("told")
        self.state, self.doing, self.process, self.problem, self.began = "", "", None, "", 0.0          # state: "", "starting" or "playing"
        self.log = start.HOME / (self.id + ".log")
        self.who, self.more = None, {}
        self.share, self.stopped = None, False                   # share: how much of a download is done, 0 to 1, or None
        if PACKS:
            self.take(PACKS)

    def take(self, there):
        """there: a list of what is where, see news.py. A game that it doesn't know stays as it was."""
        pack = there.get("games", {}).get(self.id)
        if not pack or self.state == "playing":
            return
        self.pack, self.folder = pack, start.HOME / "games" / pack["file"][:-len(".zip")]
        data = pack.get("game", {})                              # its game.json. The picture, the colour and the order are those of the launcher
        self.name, self.about, self.players = (data.get(k, getattr(self, k)) for k in ("name", "about", "players"))
        self.online, self.how, self.home, self.told = data.get("online", self.online), data.get("start", self.how), data.get("home", self.home), data.get("told", self.told)
        self.common = None if "godot" in self.how else there["common"]

    def missing(self):
        """How many bytes have to be downloaded before the game can start."""
        size = sum(p["size"] for p in (self.pack, self.common) if p and not self._place(p).exists() and not fetch.near(p["file"]))
        return size + (GODOT["size"] if "godot" in self.how and not self._find_engine() and not fetch.near(GODOT["url"].split("/")[-1]) else 0)

    def cancel(self):
        """Ends a download. What has arrived is kept for the next time."""
        self.stopped = True

    def play(self, who=None, go=""):
        """who: the profile that plays. go: "host", "join ADDRESS", or nothing for its own menu. Returns at once. `state`
        and look() tell how it goes."""
        if not self.state:
            self.state, self.doing, self.problem, self.process = "starting", "Starting", "", None
            self.who, self.more = who, {"CLAUDIO_GO": go, "CLAUDIO_PROFILE": who.id if who else "", "CLAUDIO_COMMON": str(ROOT)}
            self.share, self.stopped = None, False
            threading.Thread(target=self._start, daemon=True).start()

    def look(self):
        """Call it often. Returns "started", "ended", "failed" (`problem` says why), "stopped" (a download, by the player), or
        None when nothing happened."""
        if self.state == "starting" and self.problem:
            self.state = ""
            return "stopped" if self.problem == "stopped" else "failed"
        if not self.state or not self.process:
            return None
        code = self.process.poll()
        if code is None:
            if self.state == "starting" and time.time() > self.began + SETTLED:
                self.state = "playing"
                return "started"
            return None
        self.state = ""
        if code and not self._has_told():
            self.problem = start.last_words(self.log) or "It ended with the code {}.".format(code)
            return "failed"
        return "ended"

    # ------------------------------------------------------------ behind it
    def _has_told(self):
        file = self.told and user_folder(self.home["folder"]) / self.told
        return bool(file and file.exists() and file.stat().st_mtime >= self.began - 2)

    def _start(self):
        try:
            if self.pack:
                if self.news:
                    self.news.wait(5)                            # the friends have the newest version too
                    self.take(self.news.list)
                self.folder = self._install(self.pack, "the game")
                if self.common:
                    self.more["CLAUDIO_COMMON"] = str(self._install(self.common, "the shared code"))
                self.doing = "Starting"
            self.began = time.time()
            more = dict(self.more, **{self.home["variable"]: str(user_folder(self.home["folder"]))} if self.home else {})
            if "python" in self.how:
                self.process = start.run(self.folder, self.how["python"], self.log, more, sys.executable)      # the launcher already runs with the right one
                return
            if "own" in self.how:
                command = [os.environ.get("CLAUDIO_PYTHON") or sys.executable, str(self.folder / self.how["own"])]
                more["CLAUDIO_PARTY"] = "1"                      # then it stays until the game ends
            else:
                engine, project = self._engine(), self.folder / self.how["godot"]
                self._import(engine, project)
                command = [str(engine), "--path", str(project)]
            self.began = time.time()
            self.log.parent.mkdir(parents=True, exist_ok=True)
            with open(str(self.log), "wb") as out:
                self.process = subprocess.Popen(command, cwd=str(self.folder), env=dict(os.environ, **more), stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                                **HIDDEN)
        except fetch.Stopped:
            self.problem = "stopped"
        except Exception as problem:
            self.problem = str(problem) or type(problem).__name__
        finally:
            self.share = None

    # ------------------------------------------------------------ what has to be there first
    def _get(self, url, size, digest, place, what):
        """Downloads a .zip, or takes it from next to the .exe, and unpacks it into the folder `place`."""
        name, whole = url.split("/")[-1], start.HOME / "downloads" / url.split("/")[-1]

        def tell(done, size):
            self.share = done / size
            self.doing = "Getting {}, {:.0f} of {:.0f} MB".format(what, done / 1e6, max(1, size / 1e6))
        source = fetch.near(name)
        if not source or not fetch.right(source, digest):
            tell(0, size)
            source = fetch.get(url, whole, size, digest, tell, lambda: self.stopped)
        self.share, self.doing = None, "Unpacking {}".format(what)
        shutil.rmtree(str(place), ignore_errors=True)            # something that is not complete
        half = place.with_name("{}.{}".format(place.name, os.getpid()))
        try:
            with zipfile.ZipFile(str(source)) as pack:
                pack.extractall(str(half))
            for attempt in range(40):                            # a virus scanner may hold new files for a moment
                try:
                    os.rename(str(half), str(place))
                    break
                except OSError:
                    if place.exists():                           # another window was faster
                        break
                    if attempt == 39:
                        raise
                    time.sleep(0.25)
        finally:
            shutil.rmtree(str(half), ignore_errors=True)
            if whole.exists():
                whole.unlink()
        if self.stopped:
            raise fetch.Stopped

    @staticmethod
    def _place(pack):
        return start.HOME / "games" / pack["file"][:-len(".zip")]

    def _install(self, pack, what):
        """Downloads a pack if it is not here, and returns its folder. If that does not work, an older one is better than nothing."""
        place = self._place(pack)
        if place.exists():
            return place
        place.parent.mkdir(parents=True, exist_ok=True)
        before = sorted(place.parent.glob(place.name.split("-")[0] + "-" + "[0-9a-f]" * 10), key=lambda f: f.stat().st_mtime)
        try:
            self._get("{}/releases/download/{}/{}".format(PACKS.get("base", ""), pack["release"], pack["file"]), pack["size"], pack["sha256"], place, what)
        except OSError:
            if before:
                return before[-1]
            raise
        for old in before:                                       # versions that nobody needs any more
            away = old.with_name("old-" + old.name)
            try:
                os.rename(str(old), str(away))                   # not while somebody plays it
                shutil.rmtree(str(away), ignore_errors=True)
            except OSError:
                pass
        return place

    def _find_engine(self):
        if os.environ.get("CLAUDIO_GODOT"):                      # on other systems
            return pathlib.Path(os.environ["CLAUDIO_GODOT"])
        places = [self.folder / "godot", start.HOME / "godot-4.8"] + [f.parent for f in sorted(ROOT.parent.glob("*/godot/" + ENGINE))]
        return next((p / ENGINE for p in places if (p / ENGINE).exists()), None)

    def _engine(self):
        """Godot is too large to live with the code. If it is nowhere on this PC, it comes from the people who make it."""
        if not self._find_engine():
            self._get(GODOT["url"], GODOT["size"], GODOT["digest"], start.HOME / "godot-4.8", "the engine")
        return self._find_engine()

    def _import(self, engine, project):
        """Godot has to read a project once before it can play it, and again when a script is new."""
        cache = project / ".godot" / "global_script_class_cache.cfg"
        if cache.exists() and cache.stat().st_mtime >= max((f.stat().st_mtime for f in project.rglob("*.gd")), default=0):
            return
        self.doing = "Preparing the game"
        subprocess.run([str(engine), "--headless", "--path", str(project), "--import"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=180, **HIDDEN)
        if not cache.exists():
            raise OSError("Godot could not prepare the project in {}".format(project))
        os.utime(str(cache))


def find():
    """All games, in their order. A game with a broken game.json is left out, and the log says why."""
    found = []
    for file in sorted((ROOT / "games").glob("*/game.json")):
        try:
            found.append(Game(file))
        except (OSError, ValueError, KeyError) as problem:
            print("{}: {!r}".format(file, problem), file=sys.stderr)
    return sorted(found, key=lambda g: g.order)


class Hours:
    """How long each game was open, for the profile that played. Every half minute it writes down what is still going on, so
    it is not lost when the PC switches off in between."""
    EVERY = 30

    def __init__(self):
        self.file, self.last = start.HOME / "playing" / "{}.json".format(os.getpid()), 0.0
        for file in self.file.parent.glob("*.json"):             # of a launcher that could not do it itself
            left = read_json(file, {})
            if left and (time.time() - left.get("until", 0) > 3 * self.EVERY or file == self.file):
                for e in left.get("open", []):
                    who = next((p for p in profile.everybody() if p.id == e["who"]), None)
                    if who:
                        who.played(e["game"], e["when"], left["until"] - e["when"])
                file.unlink()

    def look(self, games):
        if time.time() - self.last < self.EVERY:
            return
        self.last = time.time()
        now = [{"who": g.who.id, "game": g.id, "when": int(g.began)} for g in games if g.state == "playing" and g.who]
        try:
            if now:
                write_json(self.file, {"until": int(time.time()), "open": now})
            elif self.file.exists():
                self.file.unlink()
        except OSError as problem:                               # a full disk or a virus scanner. Next time
            print("hours: {!r}".format(problem), file=sys.stderr)

    def ended(self, game, games):
        try:
            if game.who:
                game.who.played(game.id, game.began, time.time() - game.began)
            profile.gather()
        except OSError as problem:
            print("hours: {!r}".format(problem), file=sys.stderr)
        self.last = 0.0
        self.look(games)
