"""The sounds: short and soft, like paper and a wooden table. They are computed here when the game starts, so there are no
files and no licences. SDL3 plays them (common/sdl3.py, as for the voice chat). On Android there is no SDL3 beside SDL2, so SDL2_mixer does it.
Without them or without a sound card: silence.

To add one: a function that gives back samples from -1 to 1, a place in SOUNDS, and sounds.play("name") in app.py.
"""
import array
import ctypes as C
import math
import os
import random

RATE = 24000
LOUD = .16                                       # of everything: 1 would be as loud as the PC can
STREAMS = 12                                     # sounds that can overlap


# ---------------------------------------------------------------- what they are made of
def paper(seconds, low, high, attack, fall, seed):
    """Something made of paper moves: noise around a pitch that goes from `low` to `high` Hz."""
    r, out, x1, x2, y1, y2 = random.Random(seed), [], 0.0, 0.0, 0.0, 0.0
    n = int(seconds * RATE)
    for i in range(n):
        t = i / RATE
        w = 2 * math.pi * low * (high / low) ** (i / n) / RATE
        a = math.sin(w) / 1.6
        x = r.uniform(-1, 1)
        y = (a * (x - x2) + 2 * math.cos(w) * y1 - (1 - a) * y2) / (1 + a)
        x1, x2, y1, y2 = x, x1, y, y1
        out.append(y * min(1, t / attack) * math.exp(-t / fall) * min(1, (n - i) / 240))
    return out


def wood(hz, seconds, fall, bright=.25):
    """A soft mallet on a wooden bar."""
    n = int(seconds * RATE)
    return [(math.sin(2 * math.pi * hz * i / RATE) * math.exp(-i / RATE / fall) + bright * math.sin(2 * math.pi * hz * 3.93 * i / RATE) * math.exp(-i / RATE / fall * 5))
            * min(1, i / 60) * min(1, (n - i) / 240) for i in range(n)]


def bell(hz, seconds, fall):
    """A tiny metal bell."""
    n = int(seconds * RATE)
    return [sum(a * math.sin(2 * math.pi * hz * m * i / RATE) * math.exp(-i / RATE / fall * d) for m, a, d in ((1, 1, 1), (2.76, .5, 1.6), (5.4, .2, 3)))
            * min(1, i / 40) * min(1, (n - i) / 240) for i in range(n)]


def mix(*parts):
    """parts: (sound, when it starts in seconds, how loud)"""
    out = [0.0] * max(int(at * RATE) + len(sound) for sound, at, _ in parts)
    for sound, at, loud in parts:
        first = int(at * RATE)
        for i, v in enumerate(sound):
            out[first + i] += v * loud
    return out


# ---------------------------------------------------------------- the sounds
def card(seed):
    """A card lands on the pile."""
    return mix((paper(.11, 2600, 1500, .002, .022, seed), 0, 1.5), (wood(150 + 6 * seed, .12, .03, .1), .004, .55))


def take(seed):
    """A card slides off the deck."""
    return paper(.16, 1500, 3600, .05, .09, 20 + seed)


def caught(seed):
    """Cheater! And it is true."""
    return mix((wood(392, .5, .13), 0, .8), (wood(587, .6, .16), .11, .8))


def innocent(seed):
    """Cheater! But they are not."""
    return mix((wood(392, .5, .13), 0, .8), (wood(277, .6, .15), .13, .8))


def turn(seed):
    """It is your turn."""
    return mix((wood(523, .4, .1, .15), 0, .7), (wood(659, .5, .13, .15), .13, .7))


def joker(seed):
    """A J: everybody has to react."""
    return mix(*((bell(hz, .35, .07), at, loud) for hz, at, loud in ((2093, 0, .5), (2637, .07, .45), (2349, .15, .4), (3136, .21, .3))))


def touch(seed):
    """A hand lands on the J."""
    return mix((wood(118, .14, .035, .05), 0, 1), (paper(.05, 900, 600, .002, .012, seed), 0, .5))


def cluno(seed):
    """CLUNO! Somebody has one card left."""
    return mix((wood(440, .3, .07), 0, .6), (wood(554, .3, .07), .1, .6), (wood(659, .5, .14), .2, .7))


def tick(seed):
    """One of the last seconds of your turn."""
    return wood(880, .08, .014, .3)


def dark(seed):
    """Somebody turns off the lights: an old switch, and a low hum that dies."""
    n = int(.5 * RATE)
    hum = [math.sin(2 * math.pi * (150 - 90 * i / n) * i / RATE) * math.exp(-i / RATE / .13) * min(1, i / 200) * min(1, (n - i) / 240) for i in range(n)]
    return mix((paper(.03, 3200, 1800, .001, .006, 31), 0, .8), (wood(240, .08, .012, .4), 0, .6), (hum, .03, .8))


def light(seed):
    """And on again."""
    return mix((paper(.03, 3600, 2400, .001, .006, 32), 0, .8), (wood(330, .08, .012, .4), 0, .7))


def win(seed):
    """Somebody has won the round."""
    return mix(*((wood(hz, .7, .18, .18), i * .13, .6) for i, hz in enumerate((392, 494, 587, 784))))


# How each is made, how many different ones there are (the same paper over and over gets on one's nerves), and how loud it is
SOUNDS = {"card": (card, 4, 1), "take": (take, 4, 1), "caught": (caught, 1, 1), "innocent": (innocent, 1, 1), "turn": (turn, 1, .8), "joker": (joker, 1, .45),
          "touch": (touch, 4, .8), "cluno": (cluno, 1, .9), "tick": (tick, 1, .4), "dark": (dark, 1, .9), "light": (light, 1, .6), "win": (win, 1, .9)}


def samples(make, seed, peak=1.0):
    """The finished sound as SDL takes it. Every sound has the same height, whatever it is made of."""
    sound = make(seed)
    top = max(map(abs, sound)) or 1
    return array.array("h", (int(v / top * peak * 32000) for v in sound)).tobytes()


class Mixer:
    """SDL2_mixer, which comes with SDL2 on Android."""

    def __init__(self, library):
        self.library, self.chunks = library, [None] * STREAMS

    @classmethod
    def start(cls):
        if "ANDROID_ARGUMENT" not in os.environ and "CLAUDIO_TOUCH" not in os.environ:
            return None
        try:
            import sdl2
            from sdl2 import sdlmixer as library
            if sdl2.SDL_InitSubSystem(sdl2.SDL_INIT_AUDIO) or library.Mix_OpenAudioDevice(RATE, sdl2.AUDIO_S16SYS, 1, 1024, None, 0):
                return None
            library.Mix_AllocateChannels(STREAMS)
            return cls(library)
        except Exception:                        # whatever is missing on this phone: silence
            return None

    def play(self, sound, loud):
        m = self.library
        channel = next((k for k in range(STREAMS) if not m.Mix_Playing(k)), None)
        if channel is None:
            return
        if self.chunks[channel]:
            m.Mix_FreeChunk(self.chunks[channel][0])
        data = (C.c_uint8 * len(sound)).from_buffer_copy(sound)               # has to live as long as it is heard
        self.chunks[channel] = m.Mix_QuickLoad_RAW(data, len(sound)), data
        m.Mix_Volume(channel, max(1, round(128 * loud)))
        m.Mix_PlayChannel(channel, self.chunks[channel][0], 0)

    def close(self):
        self.library.Mix_CloseAudio()


class Sounds:
    def __init__(self, on=True):
        self.on, self.streams, self.device, self.last, self.mixer = on, [], 0, {}, None
        self.ready = {name: [samples(make, seed) for seed in range(many)] for name, (make, many, _) in SOUNDS.items()}
        try:
            from common import sdl3
            link, ptr = sdl3.link, C.c_void_p
            spec = C.POINTER(sdl3.AudioSpec)
            self._end = link("QuitSubSystem", None, C.c_uint32)
            self._close = link("CloseAudioDevice", None, C.c_uint32)
            self._destroy = link("DestroyAudioStream", None, ptr)
            self._put = link("PutAudioStreamData", C.c_bool, ptr, ptr, C.c_int)
            self._queued = link("GetAudioStreamQueued", C.c_int, ptr)
            self._gain = link("SetAudioStreamGain", C.c_bool, ptr, C.c_float)
            if not link("InitSubSystem", C.c_bool, C.c_uint32)(0x10):
                return
            self.device = link("OpenAudioDevice", C.c_uint32, C.c_uint32, spec)(0xFFFFFFFF, None)
            create, bind = link("CreateAudioStream", ptr, spec, spec), link("BindAudioStream", C.c_bool, C.c_uint32, ptr)
            form = sdl3.AudioSpec(0x8010, 1, RATE)
            for _ in range(STREAMS if self.device else 0):
                stream = create(C.byref(form), C.byref(form))
                if stream and bind(self.device, stream):
                    self.streams.append(stream)
        except (OSError, AttributeError):        # no library: the game goes on in silence
            self.streams = []
        self.mixer = None if self.streams else Mixer.start()

    def play(self, name, loud=1.0, wait=0.0):
        """loud: 1 for what I do, less for the others. wait: seconds until it is heard."""
        if not self.on or not self.streams and not self.mixer:
            return
        many = len(self.ready[name])
        k = self.last[name] = (self.last.get(name, -1) + random.randint(1, max(1, many - 1))) % many       # not the same twice
        sound = bytes(int(wait * RATE) * 2) + self.ready[name][k]
        if self.mixer:
            return self.mixer.play(sound, LOUD * SOUNDS[name][2] * loud * random.uniform(.85, 1))
        stream = min(self.streams, key=self._queued)
        if not self._queued(stream):
            self._gain(stream, LOUD * SOUNDS[name][2] * loud * random.uniform(.85, 1))
            self._put(stream, sound, len(sound))

    def close(self):
        if self.mixer:
            self.mixer.close()
            self.mixer = None
        for stream in self.streams:
            self._destroy(stream)
        if self.device:
            self._close(self.device)
            self._end(0x10)
        self.streams, self.device = [], 0
