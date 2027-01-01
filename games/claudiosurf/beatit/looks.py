"""What makes the game prettier and can be turned down: backgrounds, reflections, sparks and the zoom."""
import numpy as np

from .vector import BLACK

BACKGROUNDS = ("Off", "Stars", "Tunnel", "Waves", "Grid")
LOOK = {"bloom": 0.25, "reflections": True, "background": 2, "rainbow": True, "catch": True, "zoom": 0.5}
QUALITY = ("Simple", "Normal", "Full")
PRESETS = ({"bloom": 0.0, "reflections": False, "background": 1, "rainbow": False, "catch": False, "zoom": 0.0},      # as before
           LOOK,
           {"bloom": 0.25, "reflections": True, "background": 2, "rainbow": True, "catch": True, "zoom": 0.75})
ZOOM = 0.02                  # how much the picture grows with the zoom at 100 %
KICK = 4.0                   # seconds that the picture zooms with the drums after a big moment
ATTACK, DECAY = 0.05, 0.10   # how fast one zoom comes and goes
POP = 0.16                   # seconds that a ship is bigger after a catch
SPARKS = 0.45


def modernise(settings):
    """Up to version 0.9 Normal and Full had more bloom: whoever chose one of them gets the new one."""
    old = {"reflections": True, "background": 2, "rainbow": True, "catch": True}
    if settings.get("bloom") in (0.4, 0.8) and all(settings.get(k, v) == v for k, v in old.items()) and settings.get("zoom", 0.5) == {0.4: 0.5, 0.8: 0.75}[settings["bloom"]]:
        settings["bloom"] = LOOK["bloom"]


def look(settings, key):
    return settings.get(key, LOOK[key])


class Background:
    """A dim picture behind everything that moves with the music."""

    def __init__(self, song):
        self.loud, self.bars = song["loudness"], np.asarray(song["bars"], float)
        draw = np.random.default_rng(4)
        self.stars = draw.random((90, 3)).astype(np.float32)

    def beat(self, now):
        """1 on a beat, falling to 0 before the next one."""
        i = int(np.searchsorted(self.bars, now, "right")) - 1
        if not 0 <= i < len(self.bars) - 1:
            return 0.0
        length = max(0.1, (self.bars[i + 1] - self.bars[i]) / 4)
        return float(np.exp(-5 * ((now - self.bars[i]) / length % 1)))

    def draw(self, c, kind, now, gone, chorus):
        if kind == 0:
            return
        u, w, h = c.u, c.w, c.h
        if kind == 1:
            speed = np.array([0.18, 0.3, 0.45])[(self.stars[:, 2] * 2.99).astype(int)]
            c.dots(self.stars[:, 0] * w, (self.stars[:, 1] + gone * speed) % 1 * h, (1.4 + 2.2 * self.stars[:, 2]) * u, (120, 136, 160), 0.55)
            return
        loud = float(np.interp(now, (np.arange(len(self.loud)) + 0.5) / 2, self.loud)) if now > 0 else 0.3
        beat = self.beat(now)
        power = min(1.0, (0.4 + 0.35 * loud + 0.25 * beat) * (1.45 if chorus else 1.0))
        colour = np.array((150, 72, 190) if chorus else (64, 104, 190), np.float32)
        if kind == 2:                                                          # tunnel
            cx, cy = w / 2, h * 0.42
            t = (np.arange(9) / 9 + gone * 0.22) % 1
            size = (0.02 + t ** 2.2) * w * 0.75 * (1 + 0.025 * beat)
            turn = np.arange(7) * np.pi / 3 + now * 0.06 + t[:, None] * 0.7
            x, y = cx + size[:, None] * np.cos(turn), cy + size[:, None] * np.sin(turn)
            rings = np.stack([x[:, :-1], y[:, :-1], x[:, 1:], y[:, 1:]], 2).reshape(-1, 4)
            fade = np.repeat(np.clip(t * 3, 0, 1) * (1 - t ** 4), 6)
            c.lines(rings, 2 * u, colour, 0.42 * power * fade, 0.6)
            far = np.arange(6) * np.pi / 3 + now * 0.06
            spokes = np.stack([cx + 0.02 * w * np.cos(far), cy + 0.02 * w * np.sin(far), cx + 0.8 * w * np.cos(far + 0.7), cy + 0.8 * w * np.sin(far + 0.7)], 1)
            c.lines(spokes, 1.2 * u, colour, 0.16 * power)
        elif kind == 3:                                                        # waves
            x = np.linspace(0, w, 49)
            for n in range(5):
                y = h * (0.2 + 0.16 * n) + np.sin(x / w * (7 + n) + gone * (5 + n) + n * 1.7) * h * (0.012 + 0.045 * loud + 0.02 * beat)
                c.lines(np.stack([x[:-1], y[:-1], x[1:], y[1:]], 1), 2 * u, colour, 0.3 * power, 0.6)
        else:                                                                  # grid
            cx, horizon = w / 2, h * 0.42
            n = np.arange(-8, 9)
            for low, side in ((h, 1), (0, -1)):                                # floor and, fainter, ceiling
                reach = abs(low - horizon)
                t = (np.arange(10) / 10 + gone * 0.35) % 1
                y = horizon + side * reach * t ** 2
                flat = np.stack([np.zeros(10), y, np.full(10, w), y], 1)
                part = 0.34 if side > 0 else 0.18
                c.lines(flat, 1.6 * u, colour, part * power * t, 0.4)
                down = np.stack([cx + n * w * 0.012, np.full(len(n), horizon), cx + n * w * 0.17, np.full(len(n), low)], 1)
                c.lines(down, 1.2 * u, colour, part * 0.55 * power)


class Drums:
    """The zoom after a big moment follows the bass drum and the snare drum of the song."""

    def __init__(self, song):
        hits = sorted((n[0], min(1.0, 0.6 + 0.6 * n[3])) for n in song["tracks"].get("drums", {"notes": ()})["notes"] if n[2] < 2 and n[4] <= 4)
        kept = []
        for t, strength in hits:                                               # a roll would only make the picture tremble
            if not kept or t - kept[-1][0] >= 0.17:
                kept.append((t, strength))
        self.times, self.strengths = (np.array([k[n] for k in kept]) for n in (0, 1))

    def zoom(self, now, since):
        """How far the picture is zoomed in, from 0 to 1. since: when the big moment was."""
        age = now - since
        if not 0 <= age < KICK:
            return 0.0
        a, b = np.searchsorted(self.times, (since, since + 1.0))
        if a == b:                                                             # no drums here: once is enough
            return float(np.sin(np.pi * age / 0.3)) if age < 0.3 else 0.0
        fade, best = min(1.0, KICK - age), 0.0
        i = int(np.searchsorted(self.times, now + ATTACK, "right"))
        for n in range(max(a, i - 3), i):                                      # it is widest exactly on the hit
            past = now - self.times[n]
            best = max(best, self.strengths[n] * (1 + past / ATTACK if past < 0 else np.exp(-past / DECAY)))
        return float(fade * best)


def reflect(c, rects, floor, reach):
    """rects: (x, w, bottom, top, colour) of blocks, heights above the floor. Their mirror image fades out below it."""
    found = [(x, w, low, min(high, reach), rgb) for x, w, low, high, rgb in rects if low < reach]
    if not found:
        return
    x, w, low, high, rgb = (np.array(v, np.float32) for v in zip(*found))
    c.fade(x, floor + low, w, high - low, rgb, 0.3 * (1 - low / reach), 0.3 * (1 - high / reach))


def sparks(c, x, y, rgb, age, seed):
    """Little points that fly from a catch and fall. age: from 0 to 1."""
    draw = np.random.default_rng(seed)
    n, u = 11, c.u
    way, speed = draw.uniform(-np.pi * 0.95, -np.pi * 0.05, n), draw.uniform(60, 170, n) * u
    px = x + np.cos(way) * speed * age
    py = y + np.sin(way) * speed * age + 130 * u * age * age
    c.dots(px, py, draw.uniform(3.5, 6.5, n) * u * (1 - 0.5 * age), rgb, (1 - age) ** 1.3)


def speed_lines(c, strength, now, top, line, colour):
    """Streaks at both edges of the field, while the song is faster."""
    if strength <= 0.01:
        return
    n = np.arange(26)
    x = np.where(n % 2, 0.002 + 0.07 * (n * 0.618 % 1) ** 2, 0.998 - 0.07 * (n * 0.618 % 1) ** 2) * c.w
    long, high = 0.16 * c.h, line - top
    y = top + (n * 0.377 + now * (1.6 + n * 0.29 % 0.9)) % 1 * (high + long) - long
    begin, end = np.maximum(y, top), np.minimum(y + long, line)
    seen = end > begin + 1
    c.lines(np.stack([x, begin, x, end], 1)[seen], 2.4 * c.u, colour, 0.8 * float(strength), 0.3)


def shade_edges(c, strength, top, floor):
    """The edges of the field get darker, during the slow motion. The names and points under it stay as they are."""
    if strength <= 0:
        return
    deep, high = 0.15 * c.w, floor - top
    a = 0.75 * float(strength)
    black = np.array(BLACK, np.float32)
    c.fade(0, top, deep, high, black, a, 0.0, across=True)
    c.fade(c.w - deep, top, deep, high, black, 0.0, a, across=True)
    c.fade(0, top, c.w, 0.16 * c.h, black, a, 0.0)
