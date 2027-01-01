"""The sounds that players make: every caught box plays its own note, on top of the music.

Pitched boxes sound at the pitch of the note in the song, with a different voice per colour, and long ones ring for as
long as the player stays under them. Drum boxes sound as a kick, a snare or a hi-hat.
"""
import ctypes as C
import pathlib

import numpy as np

from . import sdl
from .sound import RATE

VOICES = 28
VOICE = pathlib.Path(__file__).resolve().parent / "data" / "voices"
LOUD, LEAST = 0.18, 0.12                   # a song this loud (RMS) gets the effects at full volume, and what a silent one gets


class Level:
    """How loud the song is at each moment, as a share of a loud song. The effects follow it."""
    STEP = 0.05

    def __init__(self, tracks):
        hop, length = int(self.STEP * RATE), max(len(t) for t in tracks.values())
        power = np.zeros(length // hop + 1, np.float32)
        for k in range(len(power)):                                      # in pieces: a whole song would need a lot of memory
            piece = np.zeros((hop, 2), np.float32)
            for t in tracks.values():
                part = t[k * hop:(k + 1) * hop]
                piece[:len(part)] += part
            power[k] = np.mean(piece * piece) / 32768 ** 2
        wide = np.ones(17, np.float32) / 17                              # over 0.85 seconds, so that it does not flutter
        self.shares = np.clip(np.sqrt(np.convolve(power, wide, "same")) / LOUD, LEAST, 1.0)

    def at(self, seconds):
        return float(np.interp(seconds / self.STEP, np.arange(len(self.shares)) + 0.5, self.shares))


def _time(seconds):
    return np.arange(int(seconds * RATE), dtype=np.float32) / RATE


def _shape(sound, attack=0.004, release=0.03):
    a, r = int(attack * RATE), int(release * RATE)
    sound[:a] *= np.linspace(0, 1, a, dtype=np.float32)
    sound[-r:] *= np.linspace(1, 0, r, dtype=np.float32)
    return sound


def tone(track, pitch, hold):
    """hold: how long the box is, 0 for a short one."""
    while pitch < (45 if track == "bass" else 57):               # small speakers do not play very low notes
        pitch += 12
    f = 440 * 2 ** ((pitch - 69) / 12)
    t = _time(hold + 0.16 if hold else 0.34)
    phase = 2 * np.pi * f * t
    if track == "vocals":
        phase = phase + 0.12 * np.sin(2 * np.pi * 5.5 * t) * np.minimum(1, t / 0.15)
        parts = (1, 0.25, 0.12)
    else:
        parts = {"bass": (1, 0.55, 0.3, 0.15), "piano": (1, 0.45, 0.2, 0.12, 0.06)}.get(track, (1, 0.5, 0.33, 0.25, 0.2, 0.14))
    wave = sum(a * np.sin((k + 1) * phase) * np.exp(-t * k * 2.5) for k, a in enumerate(parts) if f * (k + 1) < 15000)
    fall = 0.55 + 0.45 * np.exp(-t / 0.12) if hold else np.exp(-t / 0.10)
    return _shape(wave * fall * 0.62 / sum(parts) ** 0.5, 0.004, 0.10 if hold else 0.03)


def ribbon(track, tune, hold, swing):
    """A ribbon: one voice that glides through the notes it stands for. A wave (swing is not 0) also sways."""
    lift = 0
    while min(p for _, p in tune) + lift < (45 if track == "bass" else 57):
        lift += 12
    t = _time(hold + 0.16)
    pitch = np.full(len(t), float(tune[0][1]), np.float32)
    for (_, before), (at, after) in zip(tune, tune[1:]):
        pitch += (after - before) * np.clip((t - at) / 0.07 + 0.5, 0, 1)
    if swing:
        pitch += 0.7 * np.sin(2 * np.pi * t / swing)
    f = 440 * 2 ** ((pitch + lift - 69) / 12)
    phase = 2 * np.pi * np.cumsum(f, dtype=np.float64) / RATE
    parts = {"vocals": (1, 0.25, 0.12), "bass": (1, 0.55, 0.3, 0.15), "piano": (1, 0.45, 0.2, 0.12)}.get(track, (1, 0.5, 0.33, 0.25, 0.2))
    wave = sum(a * np.sin((k + 1) * phase) for k, a in enumerate(parts) if f.max() * (k + 1) < 15000)
    pulse = 0.8 + 0.2 * np.sin(2 * np.pi * 6 * t)
    return _shape((wave * pulse * (0.62 + 0.38 * np.exp(-t / 0.15)) * 0.5 / sum(parts) ** 0.5).astype(np.float32), 0.004, 0.12)


def voice(word):
    """A deep voice in a large hall, for a lot of points."""
    import soundfile
    if not (VOICE / f"{word}.ogg").exists():                     # an incomplete copy of the game: play on without it
        return np.zeros(1, np.float32)
    return soundfile.read(str(VOICE / f"{word}.ogg"), dtype="float32")[0]


def drum(pitch):
    noise = np.random.default_rng(pitch).normal(0, 1, RATE).astype(np.float32)
    if pitch == 0:
        t = _time(0.20)
        return _shape(np.sin(2 * np.pi * (52 * t + 5.2 * (1 - np.exp(-t / 0.028)))) * np.exp(-t / 0.065) * 0.80 + noise[:len(t)] * np.exp(-t / 0.003) * 0.10, 0.001)
    if pitch == 1:
        t = _time(0.17)
        return _shape(noise[:len(t)] * np.exp(-t / 0.045) * 0.20 + np.sin(2 * np.pi * 205 * t) * np.exp(-t / 0.035) * 0.5, 0.001)
    t = _time(0.07)
    bright = np.diff(np.diff(noise[:len(t) + 2]))
    return _shape(bright * np.exp(-t / 0.016) * 0.16, 0.001, 0.02)


def chime(units, cascade):
    """A group clears: a quick run upwards, longer for larger groups, higher for cascades."""
    steps = (0, 4, 7, 12, 16, 19, 24)[:min(7, max(3, units // 2 + 1))]
    total = np.zeros(int((0.055 * len(steps) + 0.40) * RATE), np.float32)
    for k, step in enumerate(steps):
        f, t, at = 659.3 * 2 ** ((step + 3 * min(cascade, 4)) / 12), _time(0.38), int(0.055 * k * RATE)
        total[at:at + len(t)] += (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t)) * np.exp(-t / 0.09) * 0.30
    return _shape(total)


def push():
    """A block slides to the next lane."""
    t = _time(0.09)
    f = 420 + 900 * t / 0.09
    return _shape(np.sin(2 * np.pi * np.cumsum(f) / RATE).astype(np.float32) * np.exp(-t / 0.04) * 0.30)


def ability():
    """A character does something special: two quick notes upwards."""
    t = _time(0.20)
    f = np.where(t < 0.07, 587.3, 880.0)
    return _shape((np.sin(2 * np.pi * np.cumsum(f) / RATE)).astype(np.float32) * np.exp(-t / 0.09) * 0.36)


def thunder():
    """A thunder block strikes: a crack and a long rumble."""
    t = _time(0.9)
    noise = np.random.default_rng(7).normal(0, 1, len(t)).astype(np.float32)
    low = np.convolve(noise, np.ones(90, np.float32) / 90, "same") * 5
    return _shape(np.clip(noise * np.exp(-t / 0.02) * 0.30 + low * np.exp(-t / 0.28) * 0.55, -0.9, 0.9).astype(np.float32), 0.001, 0.05)


def stomp():
    """Pepote stamps on the floor: a deep thud."""
    t = _time(0.32)
    f = 48 + 90 * np.exp(-t / 0.03)
    noise = np.random.default_rng(3).normal(0, 1, len(t)).astype(np.float32)
    return _shape((np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t / 0.10) * 0.70 + noise * np.exp(-t / 0.012) * 0.12).astype(np.float32), 0.001)


def slow():
    """The slow motion begins: a tone that glides down."""
    t = _time(0.8)
    f = 660 * 2 ** (-1.0 * np.minimum(t / 0.6, 1) ** 1.5)
    return _shape((np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t / 0.35) * 0.34).astype(np.float32), 0.01)


def fast():
    """The song speeds up: a tone that glides up."""
    t = _time(0.7)
    f = 440 * 2 ** (1.0 * np.minimum(t / 0.5, 1) ** 1.5)
    return _shape((np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t / 0.35) * 0.34).astype(np.float32), 0.01)


def echo():
    """The song gets reverb: one tone that comes back softer and softer."""
    t, sound = _time(1.1), 0
    for n in range(5):
        late = np.maximum(0, t - 0.17 * n)
        sound = sound + (t >= 0.17 * n) * np.sin(2 * np.pi * 988 * late) * np.exp(-late / 0.07) * 0.55 ** n
    return _shape((sound * 0.34).astype(np.float32), 0.004)


def toss():
    """The hot potato flies to somebody else: a short whistle upwards."""
    t = _time(0.3)
    f = 420 * 2 ** (1.4 * t / 0.3)
    return _shape((np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.sin(np.pi * t / 0.3) * 0.4).astype(np.float32), 0.01)


def tick():
    """The hot potato's last seconds."""
    t = _time(0.05)
    return _shape((np.sin(2 * np.pi * 1700 * t) * np.exp(-t / 0.012) * 0.45).astype(np.float32), 0.001)


def boom():
    """The hot potato explodes."""
    t = _time(1.2)
    f = 110 * np.exp(-t / 0.25) + 32
    noise = np.convolve(np.random.default_rng(3).standard_normal(len(t)), np.ones(24) / 5, "same")
    return _shape(np.clip(np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t / 0.4) + noise * np.exp(-t / 0.16) * 0.5, -1, 1).astype(np.float32) * 0.75, 0.002)


def crash():
    """A lane is lost: a tone that sinks."""
    t = _time(0.55)
    f = 190 * np.exp(-t / 0.35) + 45
    return _shape(np.sign(np.sin(2 * np.pi * np.cumsum(f) / RATE)).astype(np.float32) * np.exp(-t / 0.22) * 0.20)


class Effects:
    """Plays sounds on the band's sound card. Each one starts at once on a voice of its own."""

    def __init__(self, band, volume=0.7):
        self.device, self.volume = band.device, volume
        self.level, self.playing = 1.0, set()                    # level: how loud the song is right now, 0 to 1
        self.sounds, self.streams, self.order, self.fading = {}, [], [], {}
        self.soft = {}                                           # voices that are softer for a while, and how loud they are
        if self.device:
            spec = sdl.AudioSpec(sdl.S16, 2, RATE)
            self.streams = [sdl.CreateAudioStream(C.byref(spec), C.byref(spec)) for _ in range(VOICES)]
            sdl.BindAudioStreams(self.device, (C.c_void_p * VOICES)(*self.streams), VOICES)
            self.order = list(range(VOICES))

    def prepare(self, wanted):
        """Makes the sounds of a song in advance, so that none is late."""
        for key in wanted:
            self._sound(key)

    def _sound(self, key):
        if key not in self.sounds:
            kind, *rest = key
            mono = {"drums": lambda: drum(rest[0]), "chime": lambda: chime(*rest), "crash": crash, "push": push, "ability": ability, "thunder": thunder, "stomp": stomp, "slow": slow, "fast": fast, "echo": echo, "toss": toss, "tick": tick, "boom": boom, "ribbon": lambda: ribbon(*rest), "voice": lambda: voice(rest[0])}.get(kind, lambda: tone(kind, *rest))()
            self.sounds[key] = np.clip(mono, -1, 1)
        return self.sounds[key]

    @staticmethod
    def key(box):
        """The sound that belongs to a box."""
        if box.path:
            return "ribbon", box.track, box.path.tune, round(box.hold, 2), box.path.swing
        if box.track in ("white", "double", "thunder", "slow", "fast", "echo"):
            return "chime", 4, 0
        if box.track == "stone":
            return ("stomp",)
        return ("drums", box.pitch) if box.track == "drums" else (box.track, box.pitch, round(box.hold, 1))

    def play(self, key, pan=0.0, strength=1.0):
        """pan: -1 left to 1 right. Returns the voice, for hush()."""
        if not self.streams or self.volume <= 0:
            return None
        mono, voice = self._sound(key), self.order.pop(0)        # the voice that has been free the longest
        self.order.append(voice)
        self.fading.pop(voice, None)
        self.soft.pop(voice, None)
        sides = np.array([min(1, 1 - 0.7 * pan), min(1, 1 + 0.7 * pan)], np.float32) * (0.75 + 0.25 * strength) * 32000
        sound = (mono[:, None] * sides).astype(np.int16)
        stream = self.streams[voice]
        sdl.ClearAudioStream(stream)
        sdl.SetAudioStreamGain(stream, self.volume * self.level)
        self.playing.add(voice)
        sdl.PutAudioStreamData(stream, sound.ctypes.data, sound.nbytes)
        sdl.FlushAudioStream(stream)
        return voice

    def hush(self, voice):
        """The player left a long note: it dies away."""
        if voice is not None:
            self.fading[voice] = 1.0

    def soften(self, voice, share):
        """The ship is off a ribbon, or back on it: its sound gets softer, or as loud as before."""
        if voice is not None and voice not in self.fading and self.soft.get(voice, 1.0) != share:
            self.soft[voice] = share
            sdl.SetAudioStreamGain(self.streams[voice], self.volume * self.level * share)

    def tick(self, seconds, level=1.0):
        """level: how loud the song is. Sounds that still ring follow it."""
        if abs(level - self.level) > 0.004:
            self.level = level
            for voice in self.playing - set(self.fading):
                sdl.SetAudioStreamGain(self.streams[voice], self.volume * level * self.soft.get(voice, 1.0))
        for voice in list(self.fading):
            left = self.fading[voice] - seconds / 0.07
            if left <= 0:
                sdl.ClearAudioStream(self.streams[voice])
                del self.fading[voice]
            else:
                self.fading[voice] = left
                sdl.SetAudioStreamGain(self.streams[voice], self.volume * self.level * left * self.soft.get(voice, 1.0))

    def close(self):
        for stream in self.streams:
            sdl.DestroyAudioStream(stream)
        self.streams = []
