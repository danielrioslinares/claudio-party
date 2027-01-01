"""Plays the tracks of a song at any speed without changing the pitch, with loops, clicks and plucked notes.

Slowing down is WSOLA: the sound is cut into short overlapping pieces, and every piece is moved a little so that its wave
fits the one before. It happens while playing, so a new speed, volume or loop counts at once.
"""
import collections
import threading
import time

import numpy as np

RATE, HOP, REACH = 44100, 1536, 600                              # samples: step from piece to piece, and how far one may move
AHEAD = 3                                                        # pieces that wait to be heard
UP = (0.5 - 0.5 * np.cos(np.pi * (np.arange(HOP) + 0.5) / HOP)).astype(np.float32)[:, None]


def click_sound(pitch):
    t = np.arange(int(0.035 * RATE)) / RATE
    return (0.5 * np.sin(2 * np.pi * pitch * t) * np.exp(-t / 0.008)).astype(np.float32)


CLICKS = click_sound(1760), click_sound(1180)
_plucks = {}


def pluck(pitch, seconds=1.2):
    """A plucked string: noise that goes round and gets duller."""
    if pitch not in _plucks:
        long, n = max(2, int(round(RATE / (440 * 2 ** ((pitch - 69) / 12)) - 0.5))), int(2.0 * RATE)
        ring = np.random.default_rng(pitch).uniform(-1, 1, long)
        for _ in range(2):
            ring = 0.5 * (ring + np.roll(ring, 1))
        rounds = [ring]
        while len(rounds) * long < n:
            ring = 0.498 * (ring + np.roll(ring, 1))
            rounds.append(ring)
        y = np.concatenate(rounds)[:n]
        _plucks[pitch] = (0.35 * y / np.abs(y).max()).astype(np.float32)
    y = _plucks[pitch][:int(max(0.12, min(2.0, seconds)) * RATE)].copy()
    y[-400:] *= np.linspace(1, 0, 400, dtype=np.float32)
    return y


class Player:
    def __init__(self, tracks, beats=(), device=True):
        """tracks: {name: (samples, 2) of int16}."""
        self.tracks = tracks
        self.length = max(len(t) for t in tracks.values())
        pad = 4 * HOP
        mono = np.zeros((self.length + pad) // 4 * 4 + 4, np.float32)
        for t in tracks.values():
            mono[:len(t)] += t.mean(1, dtype=np.float32) / 32768
        self.mono, self.mono4 = mono, mono.reshape(-1, 4).mean(1)
        self.lock = threading.RLock()
        self.gain = {name: 1.0 for name in tracks}
        self.shown_gain = dict(self.gain)
        self.beats, self.strong = np.asarray(beats, float), lambda i: i % 4 == 0
        self.notes = []                                          # (start, seconds, pitch), sorted
        self.speed, self.loop, self.click, self.tab, self.count_in = 1.0, None, False, False, False
        self.at, self.playing, self.wraps, self.ended = 0.0, False, 0, False
        self.piece, self.tail, self.wait, self.voices = None, np.zeros((HOP, 2), np.float32), 0, []
        self.queue, self.used = collections.deque(), 0           # pieces: (first output sample, sound)
        self.made = self.taken = 0                               # output samples
        self.map = collections.deque(maxlen=64)                  # (first output sample, source sample, source per output)
        self.clock, self.latency = None, 0.1
        self.stream, self.alive = None, True
        if device:
            self._open()
        threading.Thread(target=self._work, daemon=True).start()

    # ---------------------------------------------------------------------------- the device
    def _open(self):
        try:
            from .sdl import Speaker
            self.stream = Speaker(self.pull, RATE)
            self.latency = self.stream.latency
        except Exception as problem:
            self.stream, self.problem = None, str(problem)

    problem = ""

    def pull(self, frames):
        """The next samples to be heard."""
        out, at = np.zeros((frames, 2), np.float32), 0
        with self.lock:
            now = time.perf_counter()
            while at < frames and self.queue:
                first, sound = self.queue[0]
                n = min(frames - at, len(sound) - self.used)
                out[at:at + n] = sound[self.used:self.used + n]
                at, self.used, self.taken = at + n, self.used + n, first + self.used + n
                if self.used == len(sound):
                    self.queue.popleft()
                    self.used = 0
            if at:                                               # when output sample 0 was heard, smoothed: callbacks come irregularly
                zero = now + self.latency - (self.taken - at) / RATE
                self.clock = zero if self.clock is None or abs(zero - self.clock) > 0.06 else self.clock + 0.03 * (zero - self.clock)
        return out

    def _work(self):
        last = time.perf_counter()
        while self.alive:
            with self.lock:
                while (self.playing or self.voices) and len(self.queue) < AHEAD:
                    self.queue.append((self.made, self.make()))
                    self.made += HOP
            if self.stream is None:                              # no sound device: time still passes
                now = time.perf_counter()
                n = int((now - last) * RATE)
                if n:
                    self.pull(n)
                    last += n / RATE
            time.sleep(0.004)

    def close(self):
        self.alive = False
        if self.stream:
            self.stream.close()

    # ---------------------------------------------------------------------------- making sound
    def _mix(self, p, n):
        out = np.zeros((n, 2), np.float32)
        for name, t in self.tracks.items():
            a, b = max(0, p), min(len(t), p + n)
            g0, g1 = self.shown_gain[name], self.gain[name]
            if b > a and (g0 or g1):
                part = t[a:b] / np.float32(32768)
                out[a - p:b - p] += part * g1 if g0 == g1 else part * np.interp(np.arange(a - p, b - p), (0, HOP), (g0, g1)).astype(np.float32)[:, None]
        return out

    def _fit(self, target, natural):
        """The place near target where the wave continues best what was heard at natural."""
        if natural < 0 or target < REACH or max(natural, target + REACH) + HOP + 8 >= len(self.mono):
            return target
        a, n = (target - REACH) // 4, HOP // 4
        ref, area = self.mono4[natural // 4:natural // 4 + n], self.mono4[a:a + n + REACH // 2]
        if np.dot(ref, ref) < 1e-7 * n:
            return target
        power = np.cumsum(np.concatenate([[0.0], area.astype(float) ** 2]))
        fit = np.correlate(area, ref, "valid")
        fit = fit / np.sqrt(power[n:n + len(fit)] - power[:len(fit)] + 1e-6)
        rough = 4 * (a + int(np.argmax(fit))) + natural % 4
        ref = self.mono[natural:natural + HOP]
        tries = [p for p in range(rough - 4, rough + 5) if p >= 0]
        return max(tries, key=lambda p: float(np.dot(ref, self.mono[p:p + HOP]) / np.sqrt(np.dot(self.mono[p:p + HOP], self.mono[p:p + HOP]) + 1e-6)))

    def _lead(self, t):
        """How many output samples one bar of clicks takes before t, and where the clicks are."""
        i = int(np.clip(np.searchsorted(self.beats, t / RATE + 0.02) - 1, 0, max(0, len(self.beats) - 2)))
        beat = float(self.beats[i + 1] - self.beats[i]) if len(self.beats) > 1 else 0.5
        strong = [k for k in range(i, i + 26) if self.strong(k)]
        meter = strong[1] - strong[0] if len(strong) > 1 else 4
        step = beat * RATE / self.speed
        total = int(np.ceil(meter * step / HOP)) * HOP
        return total, [(total - (meter - k) * step, k == 0) for k in range(meter)]

    def start_count(self, t):
        self.wait, clicks = self._lead(t)
        for at, strong in clicks:
            self.voices.append([CLICKS[0 if strong else 1], -int(at)])

    def make(self):
        """One piece of HOP samples. Called with the lock."""
        out = self.tail * (1 - UP)
        self.tail = np.zeros((HOP, 2), np.float32)
        if self.playing and self.wait > 0:                       # counting in
            self.map.append((self.made, self.at - self.wait * self.speed, self.speed))
            self.wait -= HOP
            self.piece = None
        elif self.playing:
            v, t = self.speed, self.at
            natural = self.piece + HOP if self.piece is not None else None
            if natural is None:
                p = int(t)
            elif v == 1 and abs(natural - t) <= REACH + HOP:     # nothing to stretch: go on exactly
                p, t = natural, float(natural)
            else:
                p = self._fit(int(t), natural)
            sound = self._mix(p, 2 * HOP)
            self.shown_gain.update(self.gain)
            out += sound[:HOP] * UP
            self.tail, self.piece = sound[HOP:], p
            heard = t + HOP * (1 - v) if v != 1 else t           # what is really heard in this piece, on average
            self.map.append((self.made, heard, v))
            self._schedule(heard, heard + HOP * v, v)
            before, self.at = self.at, t + HOP * v
            if self.loop and before < self.loop[1] <= self.at:
                a, b = self.loop
                self.at, self.wraps = a + (self.at - b), self.wraps + 1
                if self.count_in:
                    self.at, self.piece = a, None
                    self.start_count(a)
            elif self.at >= self.length:
                self.playing, self.ended, self.piece = False, True, None
        for voice in self.voices:
            y, k = voice
            a, b = max(0, -k), min(HOP, len(y) - k)
            if b > a:
                out[a:b] += y[a + k:b + k, None]
            voice[1] += HOP
        self.voices = [v for v in self.voices if v[1] < len(v[0])][-40:]
        return np.clip(out, -1, 1)

    def _schedule(self, a, b, v):
        """Clicks and plucked notes between two moments of the song."""
        if self.click:
            i, j = np.searchsorted(self.beats, (a / RATE, b / RATE))
            for k in range(i, j):
                self.voices.append([CLICKS[0 if self.strong(k) else 1], -int((self.beats[k] * RATE - a) / v)])
        if self.tab:
            for start, long, pitch in self.notes:
                if start * RATE >= b:
                    break
                if start * RATE >= a:
                    self.voices.append([pluck(pitch, long / v), -int((start * RATE - a) / v)])

    # ---------------------------------------------------------------------------- what the screen uses
    def now(self):
        """The second of the song that is heard right now."""
        with self.lock:
            if not self.playing and not (self.ended and self.queue) or self.clock is None or not self.map:
                return self.at / RATE
            n = (time.perf_counter() - self.clock) * RATE
            found = self.map[0]
            for piece in self.map:
                if piece[0] <= n:
                    found = piece
            return (found[1] + min(n - found[0], HOP) * found[2]) / RATE     # before the first piece is heard: a bit earlier

    def seek(self, seconds):
        with self.lock:
            self.at = float(min(max(0.0, seconds), self.length / RATE - 0.05) * RATE)
            self.piece, self.tail, self.wait, self.voices, self.ended = None, self.tail * 0, 0, [], False
            self._drop()

    def _drop(self):
        self.queue.clear()
        self.used, self.clock = 0, None
        self.map.clear()

    def play(self, on=True, count=None):
        with self.lock:
            if on and not self.playing:
                if self.at >= self.length - HOP:
                    self.at = 0.0
                self.piece, self.ended, self.playing = None, False, True
                if self.count_in if count is None else count:
                    self.start_count(self.at)
            elif not on and self.playing:
                here = self.now()
                self.playing = False
                self.seek(here)

    def say(self, pitch):
        """One note, to hear what was put there."""
        with self.lock:
            self.voices.append([pluck(pitch, 0.8), 0])

