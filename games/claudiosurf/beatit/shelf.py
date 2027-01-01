"""The songs that have been analysed, and the queue of those that still have to be."""
import functools
import json
import os
import pathlib
import queue
import shutil
import subprocess
import sys
import threading

import numpy as np

from . import paths, split
from .analyse import FORMAT, ORDER, SOUNDS
from .chart import playable
from .rarity import Palette


class Entry:
    """One analysed song, with what the list needs to draw it at a glance."""

    def __init__(self, folder, song):
        self.folder, self.song = folder, song
        self.title, self.artist = song["title"] or song["file"], song["artist"]
        self.seconds, self.tempo = song["seconds"], song["tempo"]
        self.added = song.get("added") or song.get("analysed") or ""              # year-month-day hour:minute, so text sorts by time
        self.playable = playable(song)
        self.ticks = {}
        boxes = 0
        for name in ORDER:
            notes = song["tracks"].get(name, {}).get("notes", [])
            if name in self.playable:
                boxes += sum(1 for n in notes if n[4] <= 2)
                kept = np.array([(n[0], n[3]) for n in notes if n[4] <= 3], np.float32).reshape(-1, 2)
                self.ticks[name] = kept
        self.busy = boxes / max(1, len(self.playable)) / (self.seconds / 60)      # boxes a minute for one player

    @functools.cached_property
    def palette(self):
        return Palette(self.song)


class Shelf:
    def __init__(self):
        self.entries, self._seen = {}, {}
        self.refresh()

    def refresh(self):
        """Picks up songs that were added or removed. Returns True if anything changed."""
        folder, changed, present = paths.songs(), False, set()
        folder.mkdir(parents=True, exist_ok=True)
        for place in folder.iterdir():
            file = place / "song.json"
            if place.name.startswith(".") or not file.exists():
                continue
            present.add(place.name)
            stamp = file.stat().st_mtime_ns
            if self._seen.get(place.name) == stamp:
                continue
            self._seen[place.name] = stamp
            try:
                song = json.loads(file.read_text("utf-8"))
                if song.get("format") == FORMAT:
                    self.entries[place.name] = Entry(place, song)
                    changed = True
            except (OSError, ValueError, KeyError):
                continue
        for name in [n for n in self.entries if n not in present]:
            del self.entries[name]
            self._seen.pop(name, None)
            changed = True
        return changed

    def remove(self, entry):
        """Deletes the separated tracks and notes. The original song file is never touched."""
        shutil.rmtree(entry.folder, ignore_errors=True)
        self.refresh()


class Job:
    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.state, self.share, self.text, self.process = "waiting", 0.0, "Waiting", None


def start_program(module, *arguments, quiet=False, **options):
    """Starts another part of the game as its own program. `quiet` runs at a gentle priority."""
    python = pathlib.Path(sys.executable)
    if sys.platform == "win32":
        python = python.with_name("python.exe") if python.with_name("python.exe").exists() else python
        options["creationflags"] = 0x08000000 | (0x4000 if quiet else 0)            # no console window
    root = str(pathlib.Path(__file__).resolve().parents[1])
    cache = ["-X", f"pycache_prefix={sys.pycache_prefix}"] if sys.pycache_prefix else []
    return subprocess.Popen([str(python), "-E", "-s", "-X", "utf8", *cache, "-m", module, *arguments], cwd=root,
                            env={**os.environ, "BEATIT_HOME": str(paths.HOME)}, **options)


class Jobs:
    """Analyses several songs at once, each in its own process."""

    def __init__(self, at_once=None):
        cores = os.cpu_count() or 2
        self.most = max(1, min(8, cores // 2))
        self.at_once = min(self.most, at_once or (1 if cores < 4 else 2 if cores < 12 else 3 if cores < 20 else 4))
        self.jobs, self._news = [], queue.Queue()
        self.finished = 0

    def add(self, names):
        """Accepts files and folders. Returns how many songs were added."""
        added, known = 0, {j.path for j in self.jobs if j.state in ("waiting", "running")}
        for name in names:
            path = pathlib.Path(name)
            found = sorted(p for p in path.rglob("*") if p.suffix.lower() in SOUNDS) if path.is_dir() else [path]
            for file in found:
                if file.suffix.lower() in SOUNDS and file.is_file() and file not in known:
                    self.jobs = [j for j in self.jobs if j.path != file]          # a failed one gets a new chance
                    self.jobs.append(Job(file))
                    known.add(file)
                    added += 1
        return added

    @property
    def running(self):
        return [j for j in self.jobs if j.state == "running"]

    @property
    def waiting(self):
        return [j for j in self.jobs if j.state == "waiting"]

    @property
    def active(self):
        return any(j.state in ("waiting", "running") for j in self.jobs)

    def _launch(self, job):
        threads = max(1, round((os.cpu_count() or 2) * 0.75 / self.at_once))
        job.process = start_program(
            "beatit.analyse", str(job.path), "--threads", str(threads), quiet=True, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        job.state, job.text = "running", "Starting"
        threading.Thread(target=self._listen, args=(job,), daemon=True).start()

    def _listen(self, job):
        trouble = []
        reader = threading.Thread(target=lambda: trouble.extend(job.process.stderr), daemon=True)
        reader.start()
        for line in job.process.stdout:
            try:
                self._news.put((job, json.loads(line)))
            except ValueError:
                continue
        code = job.process.wait()
        reader.join(2)
        last = next((t.strip() for t in reversed(trouble) if t.strip()), "")
        self._news.put((job, {"ended": code, "trouble": last}))

    def tick(self):
        """Call regularly. Returns True when something changed."""
        changed = False
        while True:
            try:
                job, news = self._news.get_nowait()
            except queue.Empty:
                break
            changed = True
            if "share" in news:
                job.share, job.text = news["share"], news["text"]
            elif "done" in news:
                job.state, job.share, job.text = "done", 1.0, "Done"
                self.finished += 1
            elif "error" in news:
                job.state, job.text = "failed", news["error"]
            elif "ended" in news and job.state == "running":
                job.state = "failed"
                job.text = news["trouble"] or f"The analysis stopped (code {news['ended']})"
        self.jobs = [j for j in self.jobs if j.state != "done"]
        room = (self.at_once if split.model_ready() else 1) - len(self.running)     # the first run fetches Spleeter, alone
        for job in self.waiting[:max(0, room)]:
            self._launch(job)
            changed = True
        return changed

    def _stop(self, job):
        if job.process and job.process.poll() is None:
            job.process.kill()
            job.process.wait()
        if job.process:                                                             # its half-finished work
            for place in paths.songs().glob(f".*.{job.process.pid}"):
                shutil.rmtree(place, ignore_errors=True)

    def cancel(self, job):
        self.jobs = [j for j in self.jobs if j is not job]
        self._stop(job)

    def close(self):
        for job in self.jobs:
            self._stop(job)
