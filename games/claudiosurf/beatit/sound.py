"""Plays the instruments of a song together, all of them from start to end, and tells exactly where the song is."""
import ctypes as C
import time

import numpy as np

from . import sdl

RATE = 44100


def load_tracks(folder, song, on_progress=lambda share: None):
    import soundfile
    tracks, names = {}, list(song["tracks"])
    for k, name in enumerate(names):
        tracks[name] = soundfile.read(str(folder / song["tracks"][name]["file"]), dtype="int16", always_2d=True)[0]
        on_progress((k + 1) / len(names))
    return tracks


class Band:
    """All tracks start in the same instant and share one clock: the sound card's."""

    AHEAD, CLOSE = 0.6, 0.2                               # seconds of sound handed over in advance, and just before it may change

    def __init__(self, tracks, lead=2.5, delay=0.0, gain=1.0):
        self.tracks = {k: np.ascontiguousarray(v) for k, v in tracks.items()}
        self.length = max(len(v) for v in self.tracks.values()) / RATE
        self.ahead, self._detours = self.AHEAD, []
        self.lead, self.delay, self.gain = lead, delay, gain     # gain: leaves room for the players' own sounds
        self.streams, self.device, self.latency = {}, 0, 0.0
        self.position = -int(lead * RATE)                 # next sample to hand over
        self.handed = 0
        self.running = False
        self._offset = None
        self._last = (0.0, 0.0)
        self._silent_since = 0.0
        self._silent_at = -lead
        spec = sdl.AudioSpec(sdl.S16, 2, RATE)
        if sdl.Init(sdl.INIT_AUDIO):
            self.device = sdl.OpenAudioDevice(sdl.SPEAKERS, C.byref(spec))
        if self.device:
            sdl.PauseAudioDevice(self.device)
            frames, actual = C.c_int(), sdl.AudioSpec()
            sdl.GetAudioDeviceFormat(self.device, C.byref(actual), C.byref(frames))
            self.latency = 2 * frames.value / max(1, actual.freq)
            for name in self.tracks:
                self.streams[name] = sdl.CreateAudioStream(C.byref(spec), C.byref(spec))
                sdl.SetAudioStreamGain(self.streams[name], gain)
            pointers = (C.c_void_p * len(self.streams))(*self.streams.values())
            if not sdl.BindAudioStreams(self.device, pointers, len(self.streams)):
                self.close()

    def wait(self, lead):
        """Before the start: another time until the first moment of the song."""
        self.lead, self.position, self._silent_at = lead, -int(lead * RATE), -lead

    def nudge(self, seconds):
        """During the silence before the song: everything comes this much later."""
        self.lead += seconds
        self.position -= int(seconds * RATE)
        self._offset, self._last = None, (0.0, 0.0)

    def start(self):
        self.feed()
        self.running = True
        self._offset = None
        if self.device:
            sdl.ResumeAudioDevice(self.device)
        self._silent_since = time.perf_counter()

    def pause(self):
        if self.running:
            self._silent_at = self.now()
            self.running = False
            if self.device:
                sdl.PauseAudioDevice(self.device)

    def resume(self):
        if not self.running:
            self.start()

    def close(self):
        for stream in self.streams.values():
            sdl.DestroyAudioStream(stream)
        self.streams = {}
        if self.device:
            sdl.CloseAudioDevice(self.device)
        self.device = 0
        self.running = False

    def detour(self, plan, pieces):
        """From plan.start on, these pieces are played in place of that part of the song. Not once it has been handed over,
        and each one later in the song than the one before."""
        first = round(plan.start * RATE)
        if self._detours:                                          # what is played by now is already longer or shorter than the song
            first += self._detours[-1][1] - self._detours[-1][2]
        self._detours.append((first, first + len(next(iter(pieces.values()))), round(plan.end * RATE), pieces))
        self.length += plan.extra

    def _read(self, name, a, b):
        """The samples a to b of what is played."""
        track, parts, shift = self.tracks[name], [], 0             # shift: from what is played to the song
        if not self._detours:
            return track[a:b]
        fill = lambda sound, count: sound if len(sound) == count else np.concatenate([sound, np.zeros((count - len(sound), 2), np.int16)])
        for first, last, after, pieces in self._detours:
            if a < min(b, first):
                parts.append(fill(track[a + shift:min(b, first) + shift], min(b, first) - a))
                a = min(b, first)
            if a < min(b, last):
                parts.append(pieces[name][a - first:min(b, last) - first])
                a = min(b, last)
            shift = after - last
        if a < b:
            parts.append(track[a + shift:b + shift])
        return np.concatenate(parts) if parts else track[:0]

    def feed(self):
        """Call once a frame: tops up the sound."""
        if not self.device:
            return
        first = next(iter(self.streams.values()))
        piece = RATE // 20
        while sdl.GetAudioStreamQueued(first) < self.ahead * RATE * 4 and self.position < (self.length + 1.5) * RATE:
            for name, stream in self.streams.items():
                sound = self._read(name, max(0, self.position), max(0, self.position + piece))
                if len(sound) < piece:                    # the lead-in, the end, or both
                    filled = np.zeros((piece, 2), np.int16)
                    at = max(0, -self.position)
                    filled[at:at + len(sound)] = sound
                    sound = filled
                sdl.PutAudioStreamData(stream, sound.ctypes.data, sound.nbytes)
            self.position += piece
            self.handed += piece

    def set_gain(self, gain):
        self.gain = gain
        for stream in self.streams.values():
            sdl.SetAudioStreamGain(stream, gain)

    def now(self):
        """The second of the song that is being heard right now. Negative during the lead-in."""
        clock = time.perf_counter()
        if not self.running:
            return self._silent_at
        if not self.device:
            return self._silent_at + clock - self._silent_since
        left = sdl.GetAudioStreamQueued(next(iter(self.streams.values()))) // 4
        played = (self.handed - left) / RATE - self.lead
        if played != self._last[0]:
            self._last = (played, clock)
        estimate = self._last[0] + min(clock - self._last[1], 0.1)
        offset = estimate - clock
        if self._offset is None or abs(offset - self._offset) > 0.05:
            self._offset = offset
        else:
            self._offset += 0.04 * (offset - self._offset)          # evens out the steps of the sound buffers
        return self._offset + clock - self.latency - self.delay

    @property
    def finished(self):
        return self.now() > self.length + 0.6
