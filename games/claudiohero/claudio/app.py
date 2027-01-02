"""The screen: a list of songs, and one page where a song is played and edited at the same time."""
import bisect
import collections
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback

import numpy as np

from . import sdl, tab
from .paths import BASE, SONGS, read, write
from .sdl import ALT, CTRL, Key, Rect
from .sound import RATE, Player

BG, PANEL, LINE, DIM, SOFT, TEXT = (22, 24, 28), (36, 40, 47), (62, 68, 78), (110, 118, 130), (165, 172, 184), (240, 242, 245)
STRINGS = [(245, 205, 80), (240, 140, 75), (105, 205, 140), (95, 180, 230), (225, 145, 200), (225, 215, 200)]          # thin to thick
BALL, LOOP, BAD, GOOD = (255, 255, 255), (60, 84, 120), (255, 120, 105), (120, 220, 150)
CHORD = (176, 156, 255)
KINDS = (".mp3", ".wav", ".flac", ".ogg")
SPEEDS = [k / 100 for k in range(25, 155, 5)]
GUITAR = (("off", 0.0), ("quiet", 0.3), ("full", 1.0))


def clock(t):
    t = max(0, t)
    return f"{int(t // 60)}:{t % 60:04.1f}"


class Jobs:
    """Prepares songs one after another, each in a program of its own."""

    def __init__(self):
        self.waiting, self.now, self.share, self.text, self.failed, self.fresh = collections.deque(), None, 0.0, "", "", []
        self.process, self.alive = None, True
        threading.Thread(target=self._work, daemon=True).start()

    def add(self, path):
        self.waiting.append(pathlib.Path(path))

    def _work(self):
        while self.alive:
            if not self.waiting:
                time.sleep(0.2)
                continue
            path = self.now = self.waiting.popleft()
            self.share, self.text = 0.0, "Starting"
            name = re.sub(r"[^\w -]", "", path.stem).strip()[:50] or "song"
            folder, k = SONGS / name, 2
            while folder.exists():
                folder, k = SONGS / f"{name} {k}", k + 1
            last = {}
            try:
                with open(BASE / "last preparation.log", "w", encoding="utf-8") as log:
                    hidden = {"creationflags": 0x08000000} if os.name == "nt" else {}
                    around = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONPATH=str(pathlib.Path(__file__).resolve().parents[1]))
                    self.process = subprocess.Popen([sys.executable, "-m", "claudio.prepare", str(path), str(folder)], stdout=subprocess.PIPE, stderr=log,
                                                    text=True, encoding="utf-8", env=around, **hidden)
                    for line in self.process.stdout:
                        if line.startswith("{"):
                            last = json.loads(line)
                            self.share, self.text = last["share"], last["text"]
                    self.process.wait()
            except OSError as problem:
                last = {"failed": True, "text": str(problem)}
            if last.get("done"):
                self.fresh.append(folder)
                self.failed = last.get("problem", "")
            elif self.alive:
                self.failed = f"{path.name}: {last.get('text', 'it stopped')}. See {BASE / 'last preparation.log'}"
                shutil.rmtree(folder, ignore_errors=True)
            self.now = None

    def close(self):
        self.alive = False
        if self.process and self.process.poll() is None:
            self.process.kill()


class App:
    def __init__(self, size=(1280, 720), device=True):
        self.c = sdl.Canvas("Claudio Hero", *size)
        self.settings = {"delay": 0, "guitar": 0, "zoom": 170, "page": False, "grid": 4, "count": False, "faster": False, **read(BASE / "settings.json", {})}
        self.jobs, self.device = Jobs(), device
        self.inbox = []                                                        # files chosen in the window of the system
        self.running, self.screen = True, None
        self.screen = Songs(self)

    def save(self):
        write(BASE / "settings.json", self.settings)

    # drawing
    def text(self, s, x, y, size=18, colour=TEXT, side="left", bold=False):
        """y is the middle. Returns the width."""
        return self.c.text(s, x, y, size, colour, side, bold)

    def keys(self, items, y, left=20):
        """The line at the bottom: what every key does. Goes on in the next lines."""
        x = left
        for key, what in items:
            k = self.c.measure(key, 12) + 8
            wide = k + 5 + self.c.measure(what, 12) + 14
            if x + wide > self.c.w - 6:
                x, y = left, y + 22
            self.c.rect(LINE, (x, y - 9, k, 18))
            self.text(key, x + 4, y, 12, TEXT)
            self.text(what, x + k + 5, y, 12, SOFT)
            x += wide

    def go(self, screen):
        self.screen.leave()
        self.screen = screen

    def frame(self, events):
        for e in events:
            if e.type == sdl.QUIT:
                self.running = False
            elif e.type == sdl.DROPFILE:
                self.take([e.file])
            elif e.type == sdl.KEYDOWN and e.key == Key.F11:
                if not e.repeat:
                    self.c.fullscreen()
            else:
                self.screen.handle(e)
        if self.inbox:
            self.take(self.inbox.pop())
        self.c.fill(BG)
        self.screen.draw()

    def take(self, paths):
        """Files or folders that were dropped or chosen."""
        found = []
        for p in map(pathlib.Path, paths):
            found += sorted(f for f in p.rglob("*") if f.suffix.lower() in KINDS) if p.is_dir() else [p] if p.suffix.lower() in KINDS else []
        for f in found:
            self.jobs.add(f)
        if not isinstance(self.screen, Songs):
            self.screen.say(f"Preparing {len(found)} song{'s' * (len(found) != 1)}. You find it in the list" if found else "It takes .mp3, .wav, .flac and .ogg")
        elif not found:
            self.jobs.failed = "It takes .mp3, .wav, .flac and .ogg"

    def run(self):
        while self.running:
            began = time.perf_counter()
            self.frame(self.c.events())
            self.c.present()
            fast = isinstance(self.screen, Stage) and self.screen.player.playing
            sdl.Delay(max(1, int(1000 * ((1 / 120 if fast else 1 / 60) - (time.perf_counter() - began)))))     # also without vsync
        self.screen.leave()
        self.jobs.close()
        self.save()


# ---------------------------------------------------------------------------------------- the list
class Songs:
    def __init__(self, app, at=None):
        self.app, self.sure, self.naming = app, None, None
        self.refresh(at)

    def refresh(self, at=None):
        self.songs = []
        for f in SONGS.iterdir():
            s = read(f / "song.json", None) if f.is_dir() else None
            if s:
                self.songs.append((f, s["title"], s["seconds"], s["separated"], len(s["notes"]), (f / "song.json").stat().st_mtime))
        self.songs.sort(key=lambda s: s[1].lower())
        self.at = next((k for k, s in enumerate(self.songs) if s[0] == at), min(getattr(self, "at", 0), max(0, len(self.songs) - 1)))

    def leave(self): ...

    def open(self):
        """The window of the system to choose files."""
        self.app.c.typing(False)
        self.app.c.ask_files(KINDS, self.app.inbox.append)

    def play(self):
        if self.songs:
            self.app.c.fill(BG)
            self.app.text("Opening", 640, 360, 28, SOFT, "middle")
            self.app.c.present()
            self.app.go(Stage(self.app, self.songs[self.at][0]))

    def name(self, new):
        self.naming = new
        self.app.c.typing(new is not None)

    def handle(self, e):
        if e.type == sdl.TEXT and self.naming is not None:
            self.naming = (self.naming + e.text)[:80]
        elif e.type == sdl.KEYDOWN and self.naming is not None:
            if e.key in (Key.RETURN, Key.PAD_ENTER) and self.naming.strip():
                f = self.songs[self.at][0]
                song = read(f / "song.json", {})
                song["title"] = self.naming.strip()
                self.name(None)
                write(f / "song.json", song)
                self.refresh(f)
            elif e.key == Key.ESCAPE:
                self.name(None)
            elif e.key == Key.BACKSPACE:
                self.naming = self.naming[:-1]
        elif e.type == sdl.KEYDOWN:
            if e.key != Key.DELETE:
                self.sure = None
            if e.key in (Key.UP, Key.DOWN, Key.PAGEUP, Key.PAGEDOWN) and self.songs:
                self.at = min(max(self.at + {Key.UP: -1, Key.DOWN: 1, Key.PAGEUP: -10, Key.PAGEDOWN: 10}[e.key], 0), len(self.songs) - 1)
            elif e.repeat:
                return
            elif e.key in (Key.RETURN, Key.PAD_ENTER, Key.SPACE):
                self.play()
            elif e.key == Key.O:
                self.open()
            elif e.key == Key.N and self.songs:
                self.name(self.songs[self.at][1])
            elif e.key == Key.DELETE and self.songs:
                f = self.songs[self.at][0]
                if self.sure == f:
                    shutil.rmtree(f, ignore_errors=True)
                    self.refresh()
                self.sure = f if self.sure != f else None
            elif e.key == Key.ESCAPE:
                self.app.running = False
        elif e.type == sdl.MOUSEBUTTONDOWN and e.button == 1:
            k = int((e.pos[1] - 90) // 40) + self.top
            if e.pos[1] >= 90 and 0 <= k < len(self.songs):
                self.play() if k == self.at else setattr(self, "at", k)
            elif e.pos[1] < 80 and e.pos[0] > self.app.c.w - 240:
                self.open()
        elif e.type == sdl.MOUSEWHEEL and self.songs:
            self.at = min(max(self.at - e.y, 0), len(self.songs) - 1)

    top = 0

    def draw(self):
        app, (w, h), jobs = self.app, self.app.c.size(), self.app.jobs
        if jobs.fresh:
            self.refresh(jobs.fresh.pop())
        app.text("Claudio Hero", 20, 42, 34, bold=True)
        app.c.rect(LINE, (w - 230, 22, 210, 40))
        app.text("Add songs (O)", w - 125, 42, 18, side="middle")
        room = max(1, (h - 90 - 130) // 40)
        self.top = min(max(self.top, self.at - room + 1), self.at) if self.songs else 0
        for k, (f, title, seconds, separated, notes, _) in enumerate(self.songs[self.top:self.top + room], self.top):
            y = 90 + (k - self.top) * 40
            if k == self.at:
                app.c.rect(LINE, (12, y, w - 24, 38))
            name = self.naming + "_" if k == self.at and self.naming is not None else title
            app.text(name[:70], 24, y + 19, 20)
            said = "Press Delete again to remove it" if self.sure == f else f"{clock(seconds)[:-2]}    {notes} notes" + ("" if separated else "    guitar not removed")
            app.text(said, w - 24, y + 19, 16, BAD if self.sure == f else SOFT, "right")
        if not self.songs and not jobs.now:
            app.text("Drop .mp3 files here, or press O", w / 2, h / 2, 28, SOFT, "middle")
        y = h - 100
        if jobs.now:
            app.text(f"{jobs.now.stem[:50]}: {jobs.text}" + (f"    ({len(jobs.waiting)} waiting)" if jobs.waiting else ""), 24, y, 16)
            app.c.rect(PANEL, (24, y + 16, w - 48, 12))
            app.c.rect(GOOD, (24, y + 16, (w - 48) * jobs.share, 12))
        elif jobs.failed:
            app.text(jobs.failed[:150], 24, y, 15, BAD)
        app.keys([("Up Down", "choose"), ("Enter", "play"), ("O", "add songs"), ("N", "rename"), ("Delete", "remove"), ("F11", "full screen"), ("Esc", "quit")], h - 40)


# ---------------------------------------------------------------------------------------- playing and editing
class Stage:
    def __init__(self, app, folder):
        import soundfile
        self.app, self.folder, self.song = app, folder, read(folder / "song.json", None)
        s = self.song
        s["options"] = {**tab.START, **s.get("options", {})}
        tracks = {n: soundfile.read(str(folder / f"{n}.flac"), dtype="int16", always_2d=True)[0] for n in ("guitar", "other", "rest") if (folder / f"{n}.flac").exists()}
        self.player = p = Player(tracks, s["beats"], app.device)
        p.count_in, p.strong = app.settings["count"], self.strong
        self.undone, self.redone, self.dirty = [], [], 0.0
        self.message, self.until = "", 0.0
        self.a = self.b = None
        self.wraps, self.panel, self.row = 0, False, 0
        self.picked, self.drag, self.typed, self.fret = None, None, ("", 0.0), 0          # the note that was clicked, what the mouse holds
        self.page = 0.0
        self.set_guitar()
        self.changed(False)
        self.player.seek(max(0.0, s["notes"][0][0] - 2) if s["notes"] else 0)
        if not s["separated"]:
            self.say("The guitar could not be taken out of this song, so the tab is from the whole band", 6)
        elif p.problem:
            self.say(f"No sound device: {p.problem}", 6)

    # ---------------------------------------------------------------------------- the song
    @property
    def tuning(self):
        return tab.TUNINGS[self.song["options"]["tuning"]]

    def strong(self, i):
        return (i - self.song["first"]) % self.song["meter"] == 0

    def changed(self, dirty=True):
        """Notes or beats are different: tell the player, and work out where the ball lands."""
        s, p = self.song, self.player
        s["notes"].sort()
        with p.lock:
            p.beats = np.asarray(s["beats"], float)
            p.notes = [(n[0], n[1], self.tuning[n[2]] + n[3]) for n in s["notes"]]
        self.chords = tab.chords(s)
        land = []                                                               # (time, string)
        for g in tab.groups(s["notes"], 0.03):
            land.append((g[0][0], min(n[2] for n in g)))
        full = []
        for k, (t, string) in enumerate(land):                                  # in a pause the ball bounces with the beat
            before = land[k - 1][0] if k else -1.0
            i, j = bisect.bisect_right(s["beats"], before + 0.25), bisect.bisect_left(s["beats"], t - 0.25)
            if t - before > 1.0:
                full += [(b, string) for b in s["beats"][i:j]]
            full.append((t, string))
        self.land = full
        if dirty:
            self.dirty = time.monotonic()

    def state(self):
        return json.dumps({k: self.song[k] for k in ("notes", "beats", "first", "meter", "options")})

    def remember(self):
        self.undone.append(self.state())
        del self.undone[:-200]
        self.redone.clear()

    def step_back(self, a, b, what):
        if not a:
            return self.say(f"Nothing to {what}")
        b.append(self.state())
        self.song.update(json.loads(a.pop()))
        self.picked = None
        self.changed()
        self.say(what.capitalize())

    def save(self):
        if self.dirty:
            write(self.folder / "song.json", self.song)
            self.dirty = 0.0

    def leave(self):
        self.player.close()
        self.save()
        self.app.save()

    def say(self, text, seconds=2.2):
        self.message, self.until = text, time.monotonic() + seconds

    # ---------------------------------------------------------------------------- playing
    def now(self):
        """What the eyes should see: with a delay above 0 the picture waits for the sound."""
        return self.player.now() - (self.app.settings["delay"] / 1000 * self.player.speed if self.player.playing else 0)

    def set_guitar(self):
        name, gain = GUITAR[self.app.settings["guitar"]]
        with self.player.lock:
            for n in self.player.gain:
                self.player.gain[n] = gain if n == "guitar" or n == "other" and self.song["options"]["source"] != "Guitar" else 1.0

    def bar_line(self, t, way):
        """The bar line before (-1) or after (1) t."""
        bars = [b for i, b in enumerate(self.song["beats"]) if self.strong(i)] or [0.0]
        if way > 0:
            return next((b for b in bars if b > t + 0.05), bars[-1])
        near = 0.6 * self.player.speed if self.player.playing else 0.02           # just past a bar line: the one before
        return next((b for b in reversed(bars) if b < t - near), 0.0)

    def near_beat(self, t):
        beats = self.song["beats"]
        return min(beats, key=lambda b: abs(b - t)) if beats else t

    def set_loop(self):
        ok = self.a is not None and self.b is not None and self.b > self.a + 0.2
        with self.player.lock:
            self.player.loop = (self.a * RATE, self.b * RATE) if ok else None
        return ok

    def mark(self, which):
        t = self.near_beat(self.now())
        if which == "a":
            self.a = t
            if self.b is not None and self.b <= t + 0.2:
                self.b = None
            self.say(f"Repeat from {clock(t)}" + ("" if self.b else ". Press B where it ends"))
            self.set_loop()
        elif self.a is None or t <= self.a + 0.2:
            self.say("Press A first, where the part begins, and B later in the song")
        else:
            self.b = t
            self.set_loop()
            self.say(f"Repeating {clock(self.a)} to {clock(t)}. C stops it")
            self.player.seek(self.a)
            if self.player.playing and self.player.count_in:
                with self.player.lock:
                    self.player.start_count(self.player.at)

    def restart(self):
        self.player.seek(self.a if self.a is not None else max(0.0, self.bar_line(self.song["notes"][0][0] + 0.1, -1)) if self.song["notes"] else 0.0)

    def speed(self, way):
        p = self.player
        k = min(range(len(SPEEDS)), key=lambda i: abs(SPEEDS[i] - p.speed)) + way
        with p.lock:
            p.speed = SPEEDS[min(max(k, 0), len(SPEEDS) - 1)]
        self.say(f"Speed {p.speed * 100:.0f}%")

    def toggle(self, key, name, words=("off", "on")):
        s = self.app.settings
        s[key] = not s[key]
        self.say(f"{name}: {words[s[key]]}")

    def key(self, e):
        p, s, k = self.player, self.app.settings, e.key
        ctrl = e.mod & CTRL
        if e.repeat and k not in (Key.LEFT, Key.RIGHT, Key.UP, Key.DOWN, Key.PLUS, Key.MINUS, Key.EQUALS, Key.PAD_PLUS, Key.PAD_MINUS, Key.COMMA, Key.PERIOD):
            return
        if k in Key.DIGITS and self.picked:
            return self.digit(str(Key.DIGITS[k]))
        if k == Key.SPACE:
            p.play(not p.playing)
        elif k in (Key.LEFT, Key.RIGHT):
            p.seek(self.bar_line(self.now(), 1 if k == Key.RIGHT else -1))
        elif k in (Key.PAGEUP, Key.PAGEDOWN):
            t = self.now()
            for _ in range(4):
                t = self.bar_line(t, 1 if k == Key.PAGEDOWN else -1)
            p.seek(t)
        elif k in (Key.UP, Key.DOWN):
            self.speed(1 if k == Key.UP else -1)
        elif k in (Key.HOME, Key.R):
            self.restart()
        elif k == Key.A:
            self.mark("a")
        elif k == Key.B:
            self.mark("b")
        elif k == Key.C:
            self.a = self.b = None
            self.set_loop()
            self.say("Repeat off")
        elif k == Key.G:
            s["guitar"] = (s["guitar"] + 1) % len(GUITAR)
            self.set_guitar()
            self.say(f"Original guitar: {GUITAR[s['guitar']][0]}" if "guitar" in p.gain else "This song has no separate guitar")
        elif k == Key.T:
            p.tab = not p.tab
            self.say(f"Hear the notes of the tab: {'on' if p.tab else 'off'}")
        elif k == Key.M:
            p.click = not p.click
            self.say(f"Metronome: {'on' if p.click else 'off'}")
        elif k == Key.K:
            self.toggle("count", "Count in one bar")
            p.count_in = s["count"]
        elif k == Key.V:
            self.toggle("page", "View", ("the notes move", "the ball moves"))
        elif k in (Key.COMMA, Key.PERIOD):
            self.zoom(1.15 if k == Key.PERIOD else 1 / 1.15)
        elif k in (Key.PLUS, Key.EQUALS, Key.PAD_PLUS, Key.MINUS, Key.PAD_MINUS):
            s["delay"] = min(max(s["delay"] + (-10 if k in (Key.MINUS, Key.PAD_MINUS) else 10), -300), 500)
            self.say(f"Picture {abs(s['delay'])} ms {'later' if s['delay'] >= 0 else 'earlier'}")
        elif k == Key.U or k == Key.Z and ctrl:
            self.step_back(self.undone, self.redone, "undo")
        elif k == Key.Y:
            self.step_back(self.redone, self.undone, "redo")
        elif k in (Key.DELETE, Key.BACKSPACE) and self.picked:
            self.remember()
            self.song["notes"].remove(self.picked)
            self.picked = None
            self.changed()
        elif k in (Key.RETURN, Key.PAD_ENTER, Key.TAB):
            self.panel = True
        elif k == Key.ESCAPE:
            if self.picked:
                self.picked = None
            else:
                self.app.go(Songs(self.app, self.folder))

    def zoom(self, much):
        self.app.settings["zoom"] = min(max(self.app.settings["zoom"] * much, 40), 600)

    # ---------------------------------------------------------------------------- the options panel
    def rows(self):
        o, s, st = self.song["options"], self.song, self.app.settings

        def pick(key, names):
            def act(way):
                names_ = list(names)
                self.remember()
                o[key] = names_[(names_.index(o[key]) + way) % len(names_)]
                tab.write(s)
                self.picked = None
                self.set_guitar()
                self.changed()
                self.say("The tab was written again. U brings back the one before", 3)
            return act

        def beats(act):
            def do(way):
                self.remember()
                act(way)
                self.changed()
            return do

        def many(way):
            b = s["beats"]
            if way > 0:
                s["beats"] = [x for p, q in zip(b, b[1:]) for x in (p, round((p + q) / 2, 4))] + b[-1:]
                s["first"] = s["first"] * 2 % s["meter"]
            elif len(b) > 8:
                s["beats"] = b[s["first"] % 2::2]
                s["first"] = s["first"] // 2 % s["meter"]

        def flip(key):
            return lambda way: st.__setitem__(key, not st[key])

        def grid(way):
            st["grid"] = (1, 2, 3, 4, 6)[((1, 2, 3, 4, 6).index(st["grid"]) + way) % 5]

        sources = [n for n in ("Guitar", "Guitar and similar") if n in s["heard"]]
        return [("Tab, written again when you change it", None, None),
                ("Listen to", o["source"], pick("source", sources)), ("Part", o["part"], pick("part", tab.PARTS)), ("Detail", o["detail"], pick("detail", tab.DETAIL)),
                ("Highest fret", o["fret"], pick("fret", tab.FRETS)), ("Tuning", o["tuning"], pick("tuning", tab.TUNINGS)), ("Snap notes to", o["snap"], pick("snap", tab.SNAPS)),
                ("Beats", None, None),
                ("Beats in a bar", s["meter"], beats(lambda w: s.update(meter=min(max(s["meter"] + w, 2), 12), first=s["first"] % min(max(s["meter"] + w, 2), 12)))),
                ("Bar starts earlier or later", s["first"] + 1, beats(lambda w: s.update(first=(s["first"] + w) % s["meter"]))),
                ("Half or twice as many beats", len(s["beats"]), beats(many)),
                ("Move all beats", "10 ms", beats(lambda w: s.update(beats=[round(max(0, b + 0.01 * w), 4) for b in s["beats"]]))),
                ("Playing", None, None),
                ("Mouse grid", f"{st['grid']} for each beat", grid),
                ("5% faster after each repeat", "on" if st["faster"] else "off", flip("faster"))]

    def panel_key(self, e):
        rows = self.rows()
        live = [k for k, r in enumerate(rows) if r[2]]
        self.row = self.row if self.row in live else live[0]
        if e.key in (Key.UP, Key.DOWN):
            self.row = live[(live.index(self.row) + (1 if e.key == Key.DOWN else -1)) % len(live)]
        elif e.key in (Key.LEFT, Key.RIGHT):
            rows[self.row][2](1 if e.key == Key.RIGHT else -1)
        elif e.key == Key.SPACE:
            self.player.play(not self.player.playing)
        elif e.key == Key.U:
            self.step_back(self.undone, self.redone, "undo")
        elif e.key in (Key.ESCAPE, Key.RETURN, Key.PAD_ENTER, Key.TAB):
            self.panel = False

    def draw_panel(self):
        app, w, rows = self.app, self.app.c.w, self.rows()
        live = [k for k, r in enumerate(rows) if r[2]]
        self.row = self.row if self.row in live else live[0]
        high, x = 33, w - 520
        box = Rect(x, 112, 500, high * len(rows) + 50)
        app.c.rect(PANEL, box)
        app.c.rect(SOFT, box, 2)
        for k, (name, value, act) in enumerate(rows):
            y = 120 + k * high + high / 2
            if k == self.row:
                app.c.rect(LINE, (x + 8, y - high / 2 + 1, 484, high - 2))
            app.text(name, x + (20 if act else 14), y, 17 if act else 14, TEXT if act else DIM, bold=not act)
            if act:
                app.text(f"<  {value}  >" if k == self.row else value, x + 480, y, 17, TEXT if k == self.row else SOFT, "right")
        app.text("Up Down: choose   Left Right: change   U: undo   Enter: close", x + 14, box.bottom - 18, 9, SOFT)
        self.box = box

    def panel_mouse(self, e):
        if e.type != sdl.MOUSEBUTTONDOWN or e.button != 1:
            return
        if not self.box.collidepoint(e.pos):
            self.panel = False
            return
        rows, k = self.rows(), int((e.pos[1] - 120) // 33)
        if 0 <= k < len(rows) and rows[k][2]:
            if k == self.row:
                rows[k][2](1 if e.pos[0] > self.box.centerx + 100 else -1)
            self.row = k

    # ---------------------------------------------------------------------------- where things are
    def places(self):
        w, h = self.app.c.size()
        self.w, self.h = w, h
        self.map = Rect(12, 62, w - 24, 46)
        self.ruler = Rect(0, 118, w, 26)
        self.strip = Rect(0, 148, w, 32)                                        # the chords, above the strings
        self.lanes = Rect(0, 200, w, max(180, h - 200 - 118))
        self.lane = self.lanes.height / 6
        self.head = 0.22 * w

    def left(self, now):
        """The time at the left edge."""
        z = self.app.settings["zoom"]
        if not self.app.settings["page"]:
            return now - self.head / z
        wide = (self.w - 90) / z                                                # the page stays until the ball leaves it
        if not self.page <= now + 0.02 < self.page + wide * 0.97:
            self.page = self.bar_line(now + 0.03, -1) if self.player.playing else now
            self.page = self.page if now - self.page < wide * 0.6 else now
        return self.page - 50 / z

    def time(self, x):
        return self.start + x / self.app.settings["zoom"]

    def x(self, t):
        return (t - self.start) * self.app.settings["zoom"]

    def y(self, string):
        return self.lanes.top + (string + 0.5) * self.lane

    def grid(self, t):
        free = sdl.GetModState() & ALT
        return t if free else tab.snap(self.song["beats"], t, self.app.settings["grid"])

    def under(self, pos):
        """The note under the mouse, and whether it is its right end."""
        for n in reversed(self.song["notes"]):
            x, y = self.x(n[0]), self.y(n[2])
            half = min(self.lane * 0.42, 24)
            end = max(x + half, self.x(n[0] + n[1]))
            if x - half <= pos[0] <= end + 5 and abs(pos[1] - y) <= half:
                return n, pos[0] > max(x + half - 2, end - 8)
        return None, False

    # ---------------------------------------------------------------------------- the mouse
    def digit(self, c):
        now, (before, when) = time.monotonic(), self.typed
        both = before + c
        fret = int(both) if before and now - when < 0.9 and int(both) <= 24 else int(c)
        if not before or now - when >= 0.9:
            self.remember()
        self.typed = (c if fret == int(c) else "", now)
        self.picked[3] = self.fret = fret
        self.changed()
        self.player.say(self.tuning[self.picked[2]] + fret)

    def guess(self, t, string):
        """The fret for a new note: what was heard there on this string, or else the last one."""
        o = self.song["options"]
        near = [n for n in self.song["heard"].get(o["source"], []) if abs(n[0] - t) < 0.12 and 0 <= n[2] - self.tuning[string] <= o["fret"]]
        return max(near, key=lambda n: n[3])[2] - self.tuning[string] if near else self.fret

    def press(self, e):
        s = self.song
        if self.map.collidepoint(e.pos):
            self.drag = ("seek",)
            self.move(e.pos)
        elif self.ruler.collidepoint(e.pos):
            t = self.time(e.pos[0])
            k = min(range(len(s["beats"])), key=lambda i: abs(s["beats"][i] - t), default=None)
            hit = k is not None and abs(self.x(s["beats"][k]) - e.pos[0]) < 8
            if e.button == 1 and hit:
                self.remember()
                self.drag = ("beat", k, e.pos[0], False)
            elif e.button == 1 and t >= 0:
                self.remember()
                at = bisect.bisect(s["beats"], t)
                s["beats"].insert(at, round(t, 4))
                s["first"] = (s["first"] + (at <= s["first"])) % s["meter"]
                self.changed()
            elif e.button == 3 and hit and len(s["beats"]) > 2:
                self.remember()
                del s["beats"][k]
                s["first"] = (s["first"] - (k < s["first"])) % s["meter"]
                self.changed()
        elif self.lanes.collidepoint(e.pos):
            n, end = self.under(e.pos)
            if e.button == 1 and n:
                self.remember()
                self.picked, self.typed = n, ("", 0.0)
                self.fret = n[3]
                self.drag = ("end", n) if end else ("note", n, self.time(e.pos[0]) - n[0], e.pos)
                self.player.say(self.tuning[n[2]] + n[3])
            elif e.button == 1:
                t, string = max(0.0, self.grid(self.time(e.pos[0]))), min(5, max(0, int((e.pos[1] - self.lanes.top) // self.lane)))
                self.remember()
                beat = tab.time_of(s["beats"], tab.beat_of(s["beats"], t) + 1 / self.app.settings["grid"]) - t
                n = [round(t, 4), round(max(0.08, beat), 4), string, self.guess(t, string)]
                s["notes"] = [m for m in s["notes"] if not (m[2] == string and abs(m[0] - t) < 0.02)] + [n]
                self.picked, self.drag, self.typed, self.fret = n, ("note", n, 0.0, e.pos), ("", 0.0), n[3]
                self.changed()
                self.player.say(self.tuning[string] + n[3])
            elif e.button == 3 and n:
                self.remember()
                s["notes"].remove(n)
                self.picked = None if self.picked is n else self.picked
                self.changed()

    def move(self, pos):
        what, s = self.drag[0], self.song
        if what == "seek":
            self.player.seek((pos[0] - self.map.left) / self.map.width * s["seconds"])
        elif what == "beat":
            _, k, x, moved = self.drag
            if moved or abs(pos[0] - x) > 4:
                low = s["beats"][k - 1] + 0.05 if k else 0.0
                high = s["beats"][k + 1] - 0.05 if k + 1 < len(s["beats"]) else s["seconds"]
                s["beats"][k] = round(min(max(self.time(pos[0]), low), high), 4)
                self.drag = ("beat", k, x, True)
                self.changed()
        elif what == "end":
            n = self.drag[1]
            n[1] = round(max(0.06, self.grid(self.time(pos[0])) - n[0]), 4)
            self.changed()
        elif what == "note":
            _, n, off, first = self.drag
            if abs(pos[0] - first[0]) + abs(pos[1] - first[1]) > 5 or first == (-1, -1):
                self.drag = ("note", n, off, (-1, -1))
                if abs(pos[0] - first[0]) > 5 or first == (-1, -1):
                    n[0] = round(max(0.0, self.grid(self.time(pos[0]) - off)), 4)
                string = min(5, max(0, int((pos[1] - self.lanes.top) // self.lane)))
                fret = n[3] + self.tuning[n[2]] - self.tuning[string]            # the same sound on another string
                if string != n[2] and 0 <= fret <= 24:
                    n[2], n[3] = string, fret
                self.changed()

    def release(self):
        if self.drag and self.drag[0] == "beat" and not self.drag[3]:            # only a click: the bar begins here
            self.song["first"] = self.drag[1] % self.song["meter"]
            self.changed()
            self.say("Bars begin at this beat")
        elif self.drag and self.drag[0] in ("note", "end") and self.undone and self.undone[-1] == self.state():
            self.undone.pop()                                                    # it was only clicked
        self.drag = None

    def wheel(self, e):
        n, _ = self.under(self.app.c.mouse)
        if n:
            if not 0 <= n[3] + e.y <= 24:
                return
            self.remember()
            n[3] += e.y
            self.picked, self.fret = n, n[3]
            self.changed()
            self.player.say(self.tuning[n[2]] + n[3])
        elif sdl.GetModState() & CTRL:
            self.zoom(1.12 ** e.y)
        else:
            self.player.seek(self.player.now() - e.y * 60 / self.app.settings["zoom"])

    def handle(self, e):
        if e.type in (sdl.KEYUP, sdl.TEXT):
            return
        if self.panel:
            if e.type == sdl.KEYDOWN:
                self.panel_key(e)
            else:
                self.panel_mouse(e)
        elif e.type == sdl.KEYDOWN:
            self.key(e)
        elif e.type == sdl.MOUSEBUTTONDOWN and e.button in (1, 3):
            self.press(e)
        elif e.type == sdl.MOUSEMOTION and self.drag:
            self.move(e.pos)
        elif e.type == sdl.MOUSEBUTTONUP and e.button in (1, 3):
            self.release()
        elif e.type == sdl.MOUSEWHEEL:
            self.wheel(e)

    # ---------------------------------------------------------------------------- drawing
    def draw(self):
        app, p, s, st, to = self.app, self.player, self.song, self.app.settings, self.app.c
        self.places()
        now = self.now()
        self.start = self.left(now)
        if self.drag and self.drag[0] in ("note", "end") and p.playing:
            self.move(self.app.c.mouse)                                        # the song moves under the mouse
        if p.wraps != self.wraps:
            self.wraps = p.wraps
            if st["faster"] and p.speed < 1:
                self.speed(1)
        if self.dirty and time.monotonic() - self.dirty > 1.5 and not self.drag:
            self.save()
        w, h = self.w, self.h
        # What is on
        app.text(s["title"][:22], 16, 30, 20, bold=True)
        guitar = GUITAR[st["guitar"]][0] if "guitar" in p.gain else "in the song"
        lights = [("Speed", f"{p.speed * 100:.0f}%"), ("Guitar", guitar), ("Repeat", f"{clock(self.a)} - {clock(self.b)}" if p.loop else f"{clock(self.a)} - B?" if self.a is not None else "off")]
        lights += [(n, "on") for n, on in (("Metronome", p.click), ("Count in", p.count_in), ("Tab sound", p.tab)) if on]
        x = w - 16
        for name, value in reversed([*lights, ("", f"{clock(now)} / {clock(s['seconds'])}")]):
            x -= app.text(value, x, 30, 18, TEXT, "right", True) + 6
            x -= (app.text(name, x, 30, 15, DIM, "right") if name else 0) + 20
        self._map(now)
        # Lanes
        to.rect(PANEL, self.lanes)
        if self.a is not None:
            a, b = self.x(self.a), self.x(self.b) if p.loop else self.x(self.a) + 3
            to.rect(LOOP, (a, self.ruler.top, max(3, b - a), self.lanes.bottom - self.ruler.top))
        to.line(LINE, (0, self.ruler.bottom), (w, self.ruler.bottom))
        beats, first = s["beats"], max(0, bisect.bisect_left(s["beats"], self.start) - 1)
        for i in range(first, len(beats)):
            x = self.x(beats[i])
            if x > w:
                break
            strong = self.strong(i)
            if i + 1 < len(beats) and not p.playing:
                gap = self.x(beats[i + 1]) - x
                for k in range(1, st["grid"]) if gap / st["grid"] > 9 else ():
                    to.line((46, 51, 59), (x + gap * k / st["grid"], self.lanes.top), (x + gap * k / st["grid"], self.lanes.bottom))
            to.line(SOFT if strong else LINE, (x, self.lanes.top), (x, self.lanes.bottom), 2 if strong else 1)
            to.rect(TEXT if strong else DIM, (x - 3, self.ruler.top + (4 if strong else 10), 6, 18 if strong else 12))
            if strong:
                app.text((i - s["first"]) // s["meter"] + 1, x + 7, self.ruler.top + 11, 14, SOFT)
        for k in range(6):
            to.line(SOFT, (0, self.y(k)), (w, self.y(k)), 1 + k // 2)
        # Notes
        half = min(self.lane * 0.42, 24)
        size, notes = int(half * 1.45), s["notes"]
        begin = bisect.bisect_left(notes, [self.start - 6])
        head = self.x(now)
        for n in notes[begin:]:
            x, y = self.x(n[0]), self.y(n[2])
            if x - half > w:
                break
            end = self.x(n[0] + n[1])
            if end < -half and x < -half:
                continue
            on = n[0] <= now < n[0] + max(n[1], 0.12)
            colour = STRINGS[n[2]] if on or n[0] > now or not p.playing else tuple(c // 2 for c in STRINGS[n[2]])
            if end > x + half:
                to.rect(tuple(c * 6 // 10 for c in colour), (x, y - half * 0.35, end - x, half * 0.7))
            to.rect(colour, (x - half, y - half, 2 * half, 2 * half))
            to.rect(BG, (x - half, y - half, 2 * half, 2 * half), 2)
            if on or n is self.picked:
                to.rect(BALL, (x - half - 2, y - half - 2, 2 * half + 4, 2 * half + 4), 3)
            app.text(n[3], x, y, size, BG, "middle", True)
        self._chords(now, half)
        to.line(BALL, (head, self.ruler.top), (head, self.lanes.bottom), 2)
        self._ball(now, head, half)
        to.rect(BG, (0, self.lanes.top, 34, self.lanes.height))
        for k in range(6):
            app.text(tab.NAMES[self.tuning[k] % 12], 17, self.y(k), 18, STRINGS[k], "middle", True)
        if not notes:
            app.text("No notes yet. Click on a string to put one, or press Enter for more detail", w / 2, self.lanes.centery, 22, TEXT, "middle")
        if time.monotonic() < self.until:
            wide = app.c.measure(self.message, 20) + 40
            to.rect(BG, (w / 2 - wide / 2, 152, wide, 38))
            app.text(self.message, w / 2, 171, 20, TEXT, "middle", True)
        app.keys([("Space", "play"), ("Left Right", "bar"), ("Up Down", "speed"), ("A B", "repeat this part"), ("C", "stop repeating"), ("R", "back to start"), ("G", "original guitar"), ("T", "hear the tab"),
                  ("M", "metronome"), ("K", "count in"), ("V", "view"), (", .", "zoom"), ("+ -", "picture delay"), ("U Y", "undo, redo"), ("Enter", "tab and beats"), ("F11", "full screen"), ("Esc", "songs")], h - 96, 12)
        app.text("Mouse: click adds a note, drag moves it, right click deletes, wheel or numbers change the fret, drag its end for length", 12, h - 30, 11, DIM)
        app.text("On the beats above: drag one, click to add, right click deletes, click on a beat = the bar begins there", 12, h - 14, 11, DIM)
        if self.panel:
            self.draw_panel()

    def _chords(self, now, half):
        """A note above the strings for every chord, with its name. It is as long as the chord is played."""
        to, r, playing = self.app.c, self.strip, self.player.playing
        for k, (start, end, name) in enumerate(self.chords):
            x = self.x(start) - half
            if x > self.w:
                break
            room = (self.x(self.chords[k + 1][0]) - half if k + 1 < len(self.chords) else self.w * 2) - 3      # where the next one begins
            stop = min(max(self.x(end), x + 2 * half), room)
            if max(stop, x + 200) < 0:
                continue
            on = start <= now < max(end, start + 0.12)
            colour = CHORD if on or start > now or not playing else tuple(c // 2 for c in CHORD)
            x = max(x, min(4, stop - 2 * half))                                 # a long one keeps its name on the screen
            size = min(18, max(10, (room - x - 10) / (0.8 * len(name))))
            wide = max(2 * half, to.measure(name, size) + 12)
            if stop > x + wide:
                to.rect(tuple(c * 6 // 10 for c in colour), (x, r.top + 9, stop - x, r.height - 18))
            to.rect(colour, (x, r.top, wide, r.height))
            to.rect(BALL if on else BG, (x, r.top, wide, r.height), 3 if on else 2)
            self.app.text(name, x + wide / 2, r.centery, size, BG, "middle", True)

    def _map(self, now):
        """The whole song: where notes are, what repeats, and where we are."""
        to, r, total = self.app.c, self.map, self.song["seconds"]
        to.rect(PANEL, r)
        if self.a is not None:
            b = self.b if self.b is not None else self.a + 0.004 * total
            to.rect(LOOP, (r.left + self.a / total * r.width, r.top, max(3, (b - self.a) / total * r.width), r.height))
        for n in self.song["notes"]:
            to.rect(STRINGS[n[2]], (r.left + n[0] / total * r.width, r.top + 5 + n[2] * 6, max(2, n[1] / total * r.width), 3))
        to.rect(BALL, (r.left + min(max(now / total, 0), 1) * r.width - 1, r.top - 3, 3, r.height + 6))

    def _ball(self, now, x, half):
        """It lands on every note exactly when it sounds, and jumps to the next one."""
        k = bisect.bisect_right(self.land, (now, 9)) - 1
        if not self.land or k >= len(self.land) - 1:
            return
        t1, s1 = self.land[k + 1]
        t0, s0 = self.land[k] if k >= 0 else (t1 - 1.0, s1)
        way = min(max((now - t0) / max(0.01, t1 - t0), 0), 1)
        top = min(self.lane * 1.3, 30 + 130 * (t1 - t0))
        y = self.y(s0) + (self.y(s1) - self.y(s0)) * way - half - 9 - 4 * way * (1 - way) * top
        self.app.c.circle(BG, (x, y), 13)
        self.app.c.circle(BALL, (x, y), 10)


def main():
    log = open(BASE / "last run.log", "w", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = sys.stderr = log
    try:
        app = App()
        if sys.argv[1:]:
            app.take(sys.argv[1:])
        app.run()
        app.c.close()
    except Exception as problem:
        traceback.print_exc(file=log)
        log.flush()
        sdl.complain("Claudio Hero", f"Something went wrong: {problem}\n\nDetails are in {BASE / 'last run.log'}")
