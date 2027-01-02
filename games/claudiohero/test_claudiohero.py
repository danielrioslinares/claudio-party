"""Prepares a made-up song and plays it in the real window, without a person.

    python test_claudiohero.py

Needs NumPy, soundfile and ONNX Runtime. The program that takes the guitar out (torch) is not needed: the parts are made here.
"""
import os
import pathlib
import sys
import tempfile
import time
import unittest

sys.dont_write_bytecode = True
HOME = tempfile.TemporaryDirectory()
os.environ["CLAUDIO_HERO_HOME"] = HOME.name
os.environ.setdefault("SDL_VIDEO_DRIVER", "dummy")
os.environ.setdefault("SDL_AUDIO_DRIVER", "dummy")
os.environ.setdefault("SDL_RENDER_DRIVER", "software")

import numpy as np
from claudio import app, prepare, sdl, tab
from claudio.paths import SONGS, read
from claudio.sdl import Event, Key

RATE, TEMPO = 44100, 100
CHORDS = ((45, 52, 57, 61), (50, 57, 62, 66), (52, 56, 59, 64), (45, 52, 57, 61))


def band(seconds=32):
    """{"guitar", "other", "bass", "drums", "vocals", "piano"}, and the notes of the guitar: (start, pitch)."""
    n = int(seconds * RATE)
    parts = {name: np.zeros(n, np.float32) for name in ("guitar", "other", "bass", "drums", "vocals", "piano")}
    noise, notes, beat = np.random.default_rng(1), [], 60 / TEMPO

    def put(part, at, sound):
        i = int(at * RATE)
        parts[part][i:i + len(sound)] += sound[:max(0, n - i)]

    def string(pitch, long, loud):
        t = np.arange(int(long * RATE)) / RATE
        f = 440 * 2 ** ((pitch - 69) / 12)
        return (loud * sum(np.sin(2 * np.pi * k * f * t) * np.exp(-t * (1.5 + k)) / k for k in range(1, 7)) * np.minimum(1, t / 0.003)).astype(np.float32)

    for b in range(int(seconds / beat) - 2):
        at, chord = 0.5 + b * beat, CHORDS[b // 4 % 4]
        t = np.arange(int(0.18 * RATE)) / RATE
        put("drums", at, (0.7 * np.sin(2 * np.pi * (50 * t + 4 * (1 - np.exp(-t * 30)))) * np.exp(-t * 20)).astype(np.float32) if b % 2 == 0 else
            (0.35 * noise.normal(size=len(t)) * np.exp(-t * 28)).astype(np.float32))
        for half in (0, 1):
            put("drums", at + half * beat / 2, (0.1 * noise.normal(size=1800) * np.exp(-np.arange(1800) / 400)).astype(np.float32))
            pitch = chord[(2 * b + half) % 4]
            put("guitar", at + half * beat / 2, string(pitch, beat * 0.9, 0.3))
            notes.append((at + half * beat / 2, pitch))
        put("bass", at, string(chord[0] - 12, beat * 0.9, 0.3))
    return {name: np.stack([x, x]) for name, x in parts.items()}, notes


class Hero(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import soundfile
        parts, cls.notes = band()
        file = pathlib.Path(HOME.name) / "Six strings.wav"
        soundfile.write(str(file), np.clip(sum(parts.values()).T, -1, 1), RATE)
        keep, prepare.separate = prepare.separate, lambda x: parts
        try:
            prepare.prepare(file, SONGS / "Six strings")
        finally:
            prepare.separate = keep
        cls.folder = SONGS / "Six strings"
        cls.app = app.App()

    @classmethod
    def tearDownClass(cls):
        cls.app.jobs.close()
        cls.app.c.close()

    def press(self, key, mod=0):
        self.app.frame([Event(sdl.KEYDOWN, key=key, mod=mod)])
        self.app.c.present()

    def test_1_prepared(self):
        song = read(self.folder / "song.json", None)
        found = [(n[0], n[2]) for n in song["heard"]["Guitar"]]
        right = sum(any(abs(t - s) < 0.06 and p == q for s, q in found) for t, p in self.notes)
        self.assertGreater(right / len(self.notes), 0.9, "the notes of the guitar")
        steps = np.diff(song["beats"])
        self.assertAlmostEqual(float(np.median(steps)), 60 / TEMPO, delta=0.01)
        tuning = tab.TUNINGS["Standard"]
        self.assertTrue(song["notes"] and all(0 <= n[3] <= 12 for n in song["notes"]))
        self.assertTrue(all(tuning[n[2]] + n[3] in {p for _, p in self.notes} | {p + 12 for _, p in self.notes} for n in song["notes"][:20]))
        self.assertEqual({f.name for f in self.folder.iterdir()}, {"song.json", "guitar.flac", "other.flac", "rest.flac"})

    def test_1_chords(self):
        for pitches, name in (((40, 47, 52, 56, 59, 64), "E"), ((45, 52, 57, 60, 64), "Am"), ((52, 55, 60), "C/E"), ((45, 52), "A5"), ((47, 52), "E5"),
                              ((43, 47, 50, 53), "G7"), ((45, 48, 52, 55), "Am7"), ((48, 52, 55, 57), "C6"), ((50, 57, 62, 67), "Dsus4"), ((40, 41, 42), ""), ((), "")):
            self.assertEqual(tab.chord_name(pitches), name)
        # Standard tuning: Em twice, a single note, C of which the tab holds only two notes, and two notes that nobody can name
        song = {"options": {}, "heard": {"Guitar": [[4.0, 1, 48, 0.8, 0.9], [4.01, 1, 52, 0.8, 0.9], [4.0, 1, 55, 0.8, 0.9]]},
                "notes": [[1.0, 0.5, 3, 2], [1.0, 0.5, 4, 2], [1.0, 0.5, 5, 0], [1.0, 0.5, 2, 0], [2.0, 0.5, 3, 2], [2.0, 0.5, 4, 2], [2.0, 0.5, 5, 0], [2.0, 0.5, 2, 0],
                          [3.0, 0.5, 0, 3], [4.0, 1.0, 4, 3], [4.0, 1.0, 3, 2], [6.0, 1.0, 4, 3], [6.0, 1.0, 3, 2]]}
        song["notes"].sort()
        self.assertEqual(tab.chords(song), [[1.0, 2.5, "Em"], [4.0, 5.0, "C"], [6.0, 7.0, "C+E"]])

    def test_2_played(self):
        a = self.app
        a.go(app.Songs(a))
        self.assertEqual([s[1] for s in a.screen.songs], ["Six strings"])
        self.press(Key.RETURN)
        stage = a.screen
        self.assertIsInstance(stage, app.Stage)
        for key in (Key.A, Key.PAGEDOWN, Key.B, Key.DOWN, Key.G, Key.T, Key.M, Key.K, Key.V, Key.V, Key.PERIOD):
            self.press(key)
        self.assertLess(stage.a, stage.b)
        self.press(Key.K)
        self.press(Key.SPACE)
        t, until = stage.now(), time.time() + 1.5
        while time.time() < until:
            a.frame([])
            a.c.present()
        self.assertGreater(stage.now(), t + 0.5, "it plays")
        picture = os.environ.get("CLAUDIOHERO_PICTURE")
        if picture:
            stage.message = ""
            a.frame([])
            a.c.shot(picture)
        self.press(Key.SPACE)
        self.press(Key.C)

    def test_3_changed(self):
        a = self.app
        if not isinstance(a.screen, app.Stage):
            a.go(app.Stage(a, self.folder))
        stage = a.screen
        many = len(stage.song["notes"])
        stage.picked = stage.song["notes"][3]
        self.press(Key.DELETE)
        self.assertEqual(len(stage.song["notes"]), many - 1)
        self.press(Key.Z, sdl.CTRL)
        self.assertEqual(len(stage.song["notes"]), many)
        self.press(Key.Y)
        self.press(Key.RETURN)                                                  # the page with the options
        self.press(Key.ESCAPE), self.press(Key.ESCAPE)
        self.assertIsInstance(a.screen, app.Songs)
        self.assertEqual(len(read(self.folder / "song.json", None)["notes"]), many - 1, "it is saved")


if __name__ == "__main__":
    unittest.main(verbosity=2)
