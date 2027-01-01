"""Turns one song file into a song folder: the separated instruments and the notes found in them.

As a program it analyses one file and reports its progress as lines of JSON, which is how the game
and the song library run several of these at once:

    python -m beatit.analyse "My song.mp3" [--threads 4]
"""
import argparse
import bisect
import hashlib
import json
import os
import pathlib
import re
import shutil
import sys
import time
import unicodedata

import numpy as np

from . import listen, paths, split, tags

FORMAT = 1
RATE = 44100
ORDER = ("drums", "bass", "vocals", "piano", "other")
GAPS = (0.55, 0.30, 0.16, 0.09)      # shortest time between boxes for easy, normal, hard and expert
SOUNDS = {".mp3", ".wav", ".flac", ".ogg"}


def song_id(path):
    digest = hashlib.sha1()
    with open(path, "rb") as file:
        while block := file.read(1 << 20):
            digest.update(block)
    name = unicodedata.normalize("NFKD", pathlib.Path(path).stem).encode("ascii", "ignore").decode()
    name = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-")[:40] or "song"
    return f"{name}-{digest.hexdigest()[:8]}"


SEARCHING = {"drums": "Finding the drum hits", "bass": "Finding the bass notes", "vocals": "Finding the notes that are sung",
             "piano": "Finding the piano notes", "other": "Finding the notes of the guitar and the rest"}


def decode(path):
    import soundfile
    try:
        sound, rate = soundfile.read(str(path), dtype="float32", always_2d=True)
    except (RuntimeError, OSError) as problem:
        raise ValueError("This file could not be read as music") from problem
    sound = sound[:, :2] if sound.shape[1] > 1 else np.repeat(sound, 2, axis=1)
    if rate != RATE:                                             # change the rate through the spectrum
        wanted = int(round(len(sound) * RATE / rate))
        spectrum = np.fft.rfft(sound, axis=0)
        bins = wanted // 2 + 1
        shaped = np.zeros((bins, 2), spectrum.dtype)
        keep = min(bins, len(spectrum))
        shaped[:keep] = spectrum[:keep]
        sound = (np.fft.irfft(shaped, n=wanted, axis=0) * (wanted / len(sound))).astype(np.float32)
    peak = float(np.abs(sound).max()) if len(sound) else 0
    return sound / peak * 0.98 if peak > 1 else sound


def levels(notes, beats, bars):
    """For each note, the easiest difficulty (1 to 4) that includes it. 5 means it is never used."""
    beats, bars = np.array(beats), np.array(bars)
    if not notes:
        return []
    period = float(np.median(np.diff(beats))) if len(beats) > 1 else 0.5
    order = []
    for k, (t, length, _, strength) in enumerate(notes):
        i = min(max(int(np.searchsorted(beats, t)), 1), len(beats) - 1)
        place = (t - beats[i - 1]) / max(1e-3, beats[i] - beats[i - 1])
        on = min(abs(place), abs(1 - place)) * period < 0.07
        first = len(bars) and np.abs(bars - t).min() < 0.07
        weight = 1.35 if first else 1.0 if on else 0.72 if abs(place - 0.5) * period < 0.06 else 0.5
        order.append((-weight * (0.35 + strength) * (1 + min(length, 1) * 0.2), k))
    order.sort()
    result, taken = [5] * len(notes), []
    for level, gap in enumerate(GAPS, 1):
        for _, k in order:
            if result[k] != 5:
                continue
            t = notes[k][0]
            i = bisect.bisect(taken, t)
            if (i == 0 or t - taken[i - 1] >= gap) and (i == len(taken) or taken[i] - t >= gap):
                bisect.insort(taken, t)
                result[k] = level
    return result


def loudness(mix):
    """How loud the song is over time, twice a second, from 0 to 1, smoothed over a few seconds."""
    hop = RATE // 2
    count = max(1, len(mix) // hop)
    level = np.sqrt((mix[:count * hop].reshape(count, -1) ** 2).mean(axis=1)) if len(mix) >= hop else np.zeros(1)
    decibels = 20 * np.log10(level + 1e-4)
    low, high = np.percentile(decibels, 10), np.percentile(decibels, 95)
    shaped = np.clip((decibels - low) / max(6, high - low), 0, 1)
    padded = np.pad(shaped, 3, mode="edge")
    return np.convolve(padded, np.ones(7) / 7, "valid").round(3).tolist()


def save_track(path, sound):
    import soundfile
    with soundfile.SoundFile(str(path), "w", samplerate=RATE, channels=2, format="OGG", subtype="VORBIS") as out:
        for first in range(0, len(sound), 32768):                # small pieces: large ones can crash the encoder
            out.write(sound[first:first + 32768])


def analyse(path, on_progress=lambda share, text: None, threads=0):
    path = pathlib.Path(path)
    on_progress(0.0, "Reading")
    folder = paths.songs() / song_id(path)
    if (folder / "song.json").exists() and json.loads((folder / "song.json").read_text("utf-8")).get("format") == FORMAT:
        on_progress(1.0, "Already analysed")
        return folder
    added = time.strftime("%Y-%m-%d %H:%M:%S")                   # a song that is analysed again keeps the day it came
    try:
        before = json.loads((folder / "song.json").read_text("utf-8"))
        added = before.get("added") or before["analysed"]
    except (OSError, ValueError, KeyError):
        pass
    if not split.model_ready():
        split.fetch_model(on_progress)
    started = time.time()
    mix = decode(path)
    seconds = len(mix) / RATE
    if seconds < 5:
        raise ValueError("The song is shorter than five seconds")
    on_progress(0.03, "Splitting into instruments")
    parts = split.Splitter(threads)(mix, lambda share: on_progress(0.03 + 0.62 * share, "Splitting into instruments"))
    finder, notes, loud = listen.NoteFinder(threads), {}, {}
    whole = float(np.sqrt((mix ** 2).mean())) + 1e-9
    for k, name in enumerate(ORDER):
        on_progress(0.65 + 0.05 * k, SEARCHING[name])
        mono = parts[name].astype(np.float32).mean(axis=1) / 32767
        loud[name] = float(np.sqrt((mono ** 2).mean())) / whole
        quiet = loud[name] < 0.05                                # nothing but traces of the others
        notes[name] = [] if quiet else listen.drums(mono) if name == "drums" else finder(mono, name)
    on_progress(0.90, "Finding the beat")
    pulse = listen.beat(notes, seconds)
    temporary = folder.with_name(f".{folder.name}.{os.getpid()}")
    shutil.rmtree(temporary, ignore_errors=True)
    temporary.mkdir(parents=True)
    title, artist = tags.read(path)
    song = {"format": FORMAT, "title": title, "artist": artist, "file": path.name, "seconds": round(seconds, 3),
            **pulse, "loudness": loudness(mix), "analysed": time.strftime("%Y-%m-%d %H:%M"), "added": added, "tracks": {}}
    for k, name in enumerate(ORDER):
        on_progress(0.92 + 0.015 * k, "Saving")
        save_track(temporary / f"{name}.ogg", parts[name])
        ranks = levels(notes[name], song["beats"], song["bars"])
        song["tracks"][name] = {
            "file": f"{name}.ogg", "loudness": round(loud[name], 3),
            "notes": [[round(t, 3), round(length, 3), pitch, round(strength, 2), rank]
                      for (t, length, pitch, strength), rank in zip(notes[name], ranks)]}
    song["took"] = round(time.time() - started, 1)
    (temporary / "song.json").write_text(json.dumps(song, ensure_ascii=False, separators=(",", ":")), "utf-8")
    shutil.rmtree(folder, ignore_errors=True)
    paths.move(temporary, folder)
    on_progress(1.0, "Done")
    return folder


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file")
    parser.add_argument("--threads", type=int, default=0)
    choices = parser.parse_args()

    def report(**what):
        sys.stdout.write(json.dumps(what) + "\n")
        sys.stdout.flush()

    try:
        folder = analyse(choices.file, lambda share, text: report(share=round(share, 4), text=text), choices.threads)
        report(done=folder.name)
    except Exception as problem:                                  # the window that started this shows the reason
        report(error=f"{problem}" or type(problem).__name__)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
