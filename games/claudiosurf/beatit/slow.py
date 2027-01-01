"""The song changes its speed: slow motion in the hardest part, if everybody takes the block with the clock, and a faster
stretch in a calm part, if anybody takes the block with the arrows. And reverb, if anybody takes the block with the waves:
the song sounds as if it were played in a cathedral.

Each lasts 2.5 seconds of the song, and the music goes with it. The speed glides there and back again.

The game keeps counting in seconds of the song. Only what is heard is longer or shorter: `song` turns a second of what is
played into the second of the song, and `pieces` makes the part of the instruments that is played at another speed.
"""
import numpy as np

from . import chart
from .sound import RATE

HARD = 2.5                   # how long the part at another speed is
SLOWER, FASTER = 0.8, 1.2    # how fast it goes
RAMP = 0.8                   # seconds of the song in which the speed glides there, and back
NOT_BEFORE = 10.0            # many songs are busiest right at the start
LAG = 0.6                    # from the block to the first change: the sound card already has the sound until then
APART = 6.0                  # seconds between the slow and the fast part
WET, FADE = 8.0, 0.4         # how long the reverb lasts, and in how many seconds it comes and goes
TAIL, ROOM = 2.5, 2.4        # how long it rings on after that, and in how many seconds it dies away by 60 dB
STRONG = 0.75                # how much of it there is, next to a cathedral
ECHOES = 90.0                # seconds of the song for one reverb block


def _windows(parts, seconds):
    """Where a part can begin, and how many blocks fall in it."""
    times = np.sort([b.time for p in parts for b in p.boxes if not b.mate or b.column < b.mate.column])
    many = np.searchsorted(times, times + HARD) - np.searchsorted(times, times)
    return [(int(n), float(t)) for n, t in zip(many, times) if NOT_BEFORE <= t <= seconds - HARD - RAMP - 1]


def busiest(parts, seconds):
    """Where the parts with the most blocks begin, the hardest ones first."""
    return [t for n, t in sorted(_windows(parts, seconds), key=lambda w: (-w[0], w[1]))]


def calmest(parts, seconds):
    """The other way round, but something has to fall there."""
    return [t for n, t in sorted(_windows(parts, seconds)) if n >= 2 * len(parts)] or busiest(parts, seconds)[::-1]


def _add(song, parts, seats, versus, delay, track, speed, places):
    for place in places:
        start = place - RAMP
        last = start - LAG - max(0.0, delay)
        t = chart.put_special(song, parts, seats, versus, [last - 0.25 * n for n in range(7)], track)
        if t is not None:
            return Bend(start, t, speed)
    return Bend(None)


def add_blocks(song, parts, seats, versus, delay=0.0):
    """Puts the block with the clock and the one with the arrows into every region, each before its part of the song.
    Returns what they can start, [slow, fast]. delay: the sound delay in seconds."""
    seconds = song["seconds"]
    slow = _add(song, parts, seats, versus, delay, chart.SLOW, SLOWER, busiest(parts, seconds))
    free = [t for t in calmest(parts, seconds) if slow.start is None or t + HARD + RAMP + APART < slow.block or t - RAMP - LAG - 2 - delay > slow.end + APART]
    return [slow, _add(song, parts, seats, versus, delay, chart.FAST, FASTER, free)]


def add_echoes(song, parts, seats, versus, delay, luck, others):
    """Puts blocks with waves into every region, at other places every time, away from the parts at another speed."""
    made, seconds = [], song["seconds"]
    for n in range(max(1, min(3, round(seconds / ECHOES)))):
        for _ in range(12):
            start = luck.uniform(max(NOT_BEFORE, n * ECHOES), min((n + 1) * ECHOES, seconds - WET - 2))
            end, last = start + WET + TAIL, start - LAG - max(0.0, delay)
            if start < NOT_BEFORE or any(p.start is not None and last - 3 < p.end and p.block - 1.5 < end for p in [*others, *made]):
                continue
            t = chart.put_special(song, parts, seats, versus, [last - 0.25 * n for n in range(7)], chart.ECHO)
            if t is not None:
                made.append(Echo(start, t))
                break
    return made


def _room():
    """What one clap leaves in a large room, left and right: noise that dies away, without the lowest and the highest tones."""
    count, chance = int(TAIL * RATE), np.random.default_rng(7)
    t = np.arange(count) / RATE
    noise = chance.standard_normal((count, 2)) * (10 ** (-3 * t / ROOM) * np.minimum(1, t / 0.02))[:, None]
    tones = np.fft.rfft(noise, axis=0)
    f = np.fft.rfftfreq(count, 1 / RATE)
    tones *= (1 / np.sqrt(1 + (f / 4000) ** 2) * f / np.sqrt(f * f + 200 ** 2))[:, None]
    return np.fft.irfft(tones, count, axis=0)


class Echo:
    """A part of the song with reverb. Its speed stays the same."""
    speed, extra = 1.0, 0.0

    def __init__(self, start, block=None):
        self.start, self.block, self.end = start, block, start + WET + TAIL

    def moved(self, start):
        return Echo(start, self.block)

    def weight(self, t):
        """How much reverb there is: 0 to 1."""
        way = np.clip(np.minimum((t - self.start) / FADE, (self.end - t) / TAIL), 0, 1)
        return way * way * (3 - 2 * way)

    def rate(self, t):
        return t * 0.0 + 1.0

    def song(self, heard):
        return heard

    def pieces(self, tracks):
        first, count = round(self.start * RATE), round(self.end * RATE) - round(self.start * RATE)
        t = np.arange(count) / RATE
        sent = np.clip(np.minimum(t / FADE, (WET - t) / FADE), 0, 1)[:, None]          # what goes into the room
        close = np.clip((t[-1] - t) / 0.5, 0, 1)[:, None]                              # nothing is left at the end
        size = 1 << (count + int(TAIL * RATE)).bit_length()
        room, dry, wet = np.fft.rfft(_room(), size, axis=0), {}, {}
        for name, sound in tracks.items():
            part = np.zeros((count, 2))
            have = sound[first:first + count]
            part[:len(have)] = have
            dry[name] = part
            wet[name] = np.fft.irfft(np.fft.rfft(part * sent, size, axis=0) * room, size, axis=0)[:count] * close
        inside = slice(int(FADE * RATE), int(WET * RATE))
        loud = lambda parts: np.sqrt(np.mean(sum(parts.values())[inside] ** 2)) + 1e-9
        much = 0.9 * STRONG * loud(dry) / loud(wet)
        return {name: np.rint(np.clip(dry[name] * (1 - 0.4 * STRONG * sent) + much * wet[name], -32767, 32767)).astype(np.int16) for name in tracks}


class Bend:
    """One part of the song at another speed."""

    def __init__(self, start, block=None, speed=SLOWER):
        """start: the second of the song where the speed begins to change, or None for never.
        block: when the block that starts it falls."""
        self.start, self.block, self.speed, self.extra = start, block, speed, 0.0
        if start is None:
            return
        self.end = start + RAMP + HARD + RAMP
        step = 0.001
        self._song = start + np.arange(int(round((self.end - start) / step)) + 1) * step   # seconds of the song ...
        longer = 1 / self.rate(self._song) - 1                                             # each takes this much longer
        lost = np.concatenate([[0.0], np.cumsum((longer[1:] + longer[:-1]) / 2 * step)])
        self._heard, self.extra = self._song + lost, float(lost[-1])                       # ... and when they are heard

    def moved(self, start):
        return Bend(start, self.block, self.speed)

    def weight(self, t):
        """How far the speed has changed at this second of the song: glides from 0 to 1 and back."""
        if self.start is None:
            return t * 0.0
        way = np.clip(np.minimum(t - self.start, self.end - t) / RAMP, 0, 1)
        return way * way * way * (way * (6 * way - 15) + 10)

    def rate(self, t):
        """Seconds of the song that pass in one second."""
        return 1 - (1 - self.speed) * self.weight(t)

    def song(self, heard):
        """The second of the song that is heard at this moment, if this is the only part at another speed."""
        if self.start is None or heard <= self.start:
            return heard
        if heard >= self.end + self.extra:
            return heard - self.extra
        return float(np.interp(heard, self._heard, self._song))

    def pieces(self, tracks):
        """This part of every instrument at its new speed, like a record: slower is deeper, faster is higher."""
        if self.start is None:
            return {}
        first, last = round(self.start * RATE), round((self.end + self.extra) * RATE)
        at = np.interp(np.arange(first, last) / RATE, self._heard, self._song) * RATE - first       # which sample to play
        whole = at.astype(np.int64)
        share = (at - whole).astype(np.float32)[:, None]
        made = {}
        for name, sound in tracks.items():
            part = np.zeros((int(whole[-1]) + 2, 2), np.float32)
            have = sound[first:first + len(part)]
            part[:len(have)] = have
            made[name] = np.rint(part[whole] * (1 - share) + part[whole + 1] * share).astype(np.int16)
        return made


class Clock:
    """All parts that somebody has started, in the order of the song."""

    def __init__(self):
        self.bends = []

    def add(self, bend):
        self.bends.append(bend)

    def song(self, heard):
        """The second of the song that is heard at this moment."""
        for bend in self.bends:
            heard = bend.song(heard)
        return heard

    def rate(self, t):
        rate = 1.0
        for bend in self.bends:
            rate = rate * bend.rate(t)
        return rate

    def weight(self, t, slower=True):
        """How much slow motion there is, or how much of the opposite."""
        return max((float(b.weight(t)) for b in self.bends if (b.speed < 1 if slower else b.speed > 1)), default=0.0)

    def echo(self, t):
        """How much reverb there is."""
        return max((float(b.weight(t)) for b in self.bends if b.speed == 1), default=0.0)

    @property
    def extra(self):
        return sum(b.extra for b in self.bends)
