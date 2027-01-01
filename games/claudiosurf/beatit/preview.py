"""Lets the player hear a song before choosing it: its busiest part, over and over, fading in and out.

`want` is called every picture with the song that should be heard, or None. The tracks are read in a thread of their own,
only the part that is needed.
"""
import ctypes as C
import threading
import time

import numpy as np

from . import sdl
from .chart import playable
from .sound import RATE

LENGTH = 20.0                    # seconds of the song that are heard
FADE_IN, FADE_OUT = 0.6, 1.5


def busiest(song):
    """Where the LENGTH seconds with the most notes begin, on a bar line."""
    times = np.sort([n[0] for name in playable(song) for n in song["tracks"][name]["notes"] if n[4] <= 3])
    last = max(0.0, song["seconds"] - LENGTH)
    starts = times[times <= last]
    if not len(starts):
        return 0.0
    many = np.searchsorted(times, starts + LENGTH) - np.arange(len(starts))
    best = float(starts[int(np.argmax(many))])
    return max((b for b in song["bars"] if b <= best), default=best)


def cut(folder, song):
    """That part of all instruments together, faded at both ends: (samples, 2) of int16."""
    import soundfile
    first, count = int(busiest(song) * RATE), int(min(LENGTH, song["seconds"]) * RATE)
    total = np.zeros((count, 2), np.int32)
    for name in song["tracks"]:
        with soundfile.SoundFile(str(folder / song["tracks"][name]["file"])) as file:
            file.seek(min(first, file.frames))
            part = file.read(count, dtype="int16", always_2d=True)
        total[:len(part)] += part
    at = np.arange(count) / RATE
    shape = np.clip(np.minimum(at / FADE_IN, (count / RATE - at) / FADE_OUT), 0, 1)
    return np.ascontiguousarray(np.rint(np.clip(total, -32768, 32767) * shape[:, None]).astype(np.int16))


class Preview:
    OUT, REST = 0.12, 2.0                        # seconds to fade out for another song, and without a song until the sound device is given back

    def __init__(self):
        self.entry = None                        # the song that is heard, or will be once it is read
        self.sound = None                        # (entry, samples)
        self.device, self.stream = 0, None
        self.leaving, self.since = None, 0.0     # when the fade for another song began, and since when this one is wanted
        self._reading = None

    @property
    def playing(self):
        return bool(self.stream and sdl.GetAudioStreamQueued(self.stream) > 0)

    def want(self, entry, gain=1.0):
        now = time.monotonic()
        if entry is not self.entry:
            self.leaving = self.leaving or now
            level = 1 - (now - self.leaving) / self.OUT
            if level > 0 and self.playing:
                sdl.SetAudioStreamGain(self.stream, level * gain)
                return
            if self.stream:
                sdl.ClearAudioStream(self.stream)
            self.entry, self.since = entry, now
        self.leaving = None
        if entry is None:
            if self.device and now - self.since > self.REST:
                self.close()
            return
        if self.sound is None or self.sound[0] is not entry:
            if self._reading is None or not self._reading.is_alive():    # one at a time, so scrolling stays smooth
                self._reading = threading.Thread(target=self._read, args=(entry,))
                self._reading.start()
            return
        if not self.stream and not self._open():
            return
        sdl.SetAudioStreamGain(self.stream, gain)
        data = self.sound[1]
        if sdl.GetAudioStreamQueued(self.stream) < RATE * 4:             # less than a second left: once more
            sdl.PutAudioStreamData(self.stream, data.ctypes.data, data.nbytes)

    def _read(self, entry):
        try:
            self.sound = entry, cut(entry.folder, entry.song)
        except Exception:                        # no preview is no reason to stop the game
            self.sound = entry, np.zeros((RATE * 2, 2), np.int16)

    def _open(self):
        spec = sdl.AudioSpec(sdl.S16, 2, RATE)
        if not sdl.Init(sdl.INIT_AUDIO):
            return False
        self.device = sdl.OpenAudioDevice(sdl.SPEAKERS, C.byref(spec))
        if not self.device:
            return False
        self.stream = sdl.CreateAudioStream(C.byref(spec), C.byref(spec))
        sdl.BindAudioStreams(self.device, (C.c_void_p * 1)(self.stream), 1)
        return True

    def close(self):
        if self.stream:
            sdl.DestroyAudioStream(self.stream)
        if self.device:
            sdl.CloseAudioDevice(self.device)
        self.stream, self.device = None, 0
