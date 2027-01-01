"""The options: a panel over whatever is on the screen, for the mouse and for the keyboard."""
from .looks import BACKGROUNDS, LOOK, PRESETS, QUALITY
from .sdl import Key
from .vector import BLACK, FAINT, QUIET, RULE, TEXT


class Slider:
    def __init__(self, name, key, low, high, step, unit="%", scale=100, start=1.0):
        self.name, self.key, self.low, self.high, self.step = name, key, low, high, step
        self.unit, self.scale, self.start = unit, scale, start

    def value(self, settings):
        return settings.get(self.key, self.start)

    def text(self, settings):
        return f"{self.value(settings) * self.scale:.0f}{self.unit}"

    def share(self, settings):
        return (self.value(settings) - self.low) / (self.high - self.low)

    def put(self, settings, value):
        steps = round((min(max(value, self.low), self.high) - self.low) / self.step)
        settings[self.key] = round(self.low + steps * self.step, 4)


class Switch(Slider):
    def __init__(self, name, key, start=False):
        super().__init__(name, key, 0, 1, 1, start=start)

    def text(self, settings):
        return "On" if self.value(settings) else "Off"

    def put(self, settings, value):
        settings[self.key] = value >= 0.5


class Choice(Slider):
    """One of a few names. A click goes to the next one."""

    def __init__(self, name, key, names, start=0):
        super().__init__(name, key, 0, len(names) - 1, 1, start=start)
        self.names = names

    def text(self, settings):
        return self.names[self.value(settings)]

    def next(self, settings):
        return (self.value(settings) + 1) % len(self.names)


class Quality(Choice):
    """Sets all the effects at once. It says Custom when they match none of its three sets."""

    def __init__(self):
        super().__init__("Quality", "quality", (*QUALITY, "Custom"), start=1)

    def value(self, settings):
        return next((n for n, preset in enumerate(PRESETS) if all(settings.get(k, LOOK[k]) == v for k, v in preset.items())), len(PRESETS))

    def put(self, settings, value):
        settings.update(PRESETS[int(min(max(value, 0), len(PRESETS) - 1))])

    def next(self, settings):
        return (self.value(settings) + 1) % len(PRESETS)


GROUPS = (("Sound", (Slider("Master volume", "master", 0, 1, 0.05), Slider("Song volume", "music", 0, 1, 0.05),
                     Slider("Sound effects", "effects", 0, 1, 0.05, start=0.7), Switch("Deep voice", "voice", True), Slider("Sound delay", "delay", -100, 500, 5, " ms", 1, 0))),
          ("Picture", (Switch("Full screen", "fullscreen"), Slider("Speed of the boxes", "pace", 0.5, 2, 0.1), Quality(),
                      Slider("Bloom", "bloom", 0, 1, 0.05, start=LOOK["bloom"]), Switch("Reflections", "reflections", LOOK["reflections"]),
                      Choice("Background", "background", BACKGROUNDS, LOOK["background"]), Switch("Rainbow white blocks", "rainbow", LOOK["rainbow"]),
                      Switch("Catch effects", "catch", LOOK["catch"]), Slider("Screen zoom", "zoom", 0, 1, 0.05, start=LOOK["zoom"]))))
ROWS = [row for _, rows in GROUPS for row in rows]


class Options:
    WIDTH, ROW = 980, 46

    def __init__(self, app, measure=None):
        """measure: opens the screen that measures the sound delay, where that is possible."""
        self.app, self.measure = app, measure
        self.at, self.dragging, self.mouse = 0, None, (-1, -1)
        self.places, self.button = [], None

    def handle(self, e):
        c = self.app.c
        if e.kind in ("move", "button", "button up"):
            self.mouse = (e.x * c.density, e.y * c.density)
        if e.kind == "button" and e.button == 1:
            x, y = self.mouse
            if self.button and self._inside(self.button):
                self.measure()
                return
            for k, (left, top, wide, high) in enumerate(self.places):
                if top <= y < top + high and left - 30 * c.u <= x < left + wide + 30 * c.u:
                    self.at, row = k, ROWS[k]
                    if isinstance(row, Switch):
                        self._put(row, 0 if row.value(self.app.settings) else 1)
                    elif isinstance(row, Choice):
                        self._put(row, row.next(self.app.settings))
                    else:
                        self.dragging = k
            if self.panel and not self._inside(self.panel):
                self.app.options(False)
        elif e.kind in ("button up", "blur"):
            if e.kind == "blur" or e.button == 1:
                self.dragging = None
        elif e.kind == "key":
            row, step = ROWS[self.at], {Key.LEFT: -1, Key.A: -1, Key.RIGHT: 1, Key.D: 1}.get(e.key)
            if e.key in (Key.UP, Key.W):
                self.at = (self.at - 1) % len(ROWS)
            elif e.key in (Key.DOWN, Key.S):
                self.at = (self.at + 1) % len(ROWS)
            elif step:
                self._put(row, row.value(self.app.settings) + step * row.step)
            elif not e.repeat and e.key in (Key.ENTER, Key.PAD_ENTER, Key.SPACE) and isinstance(row, Switch):
                self._put(row, 0 if row.value(self.app.settings) else 1)
            elif not e.repeat and e.key in (Key.ENTER, Key.PAD_ENTER, Key.SPACE) and isinstance(row, Choice):
                self._put(row, row.next(self.app.settings))
            elif not e.repeat and e.key in (Key.ESCAPE, Key.O, Key.ENTER, Key.PAD_ENTER):
                self.app.options(False)
        if self.dragging is not None:
            left, _, wide, _ = self.places[self.dragging]
            row = ROWS[self.dragging]
            self._put(row, row.low + (self.mouse[0] - left) / wide * (row.high - row.low))

    panel = None

    def _inside(self, box):
        x, y, w, h = box
        return x <= self.mouse[0] < x + w and y <= self.mouse[1] < y + h

    def _put(self, row, value):
        before = row.value(self.app.settings)
        row.put(self.app.settings, value)
        if row.value(self.app.settings) != before:
            self.app.changed(row.key)

    def draw(self):
        c, u, settings = self.app.c, self.app.c.u, self.app.settings
        wide, high = self.WIDTH * u, (250 + self.ROW * len(ROWS) + 64 * len(GROUPS)) * u
        x, y = (c.w - wide) / 2, (c.h - high) / 2
        self.panel = (x, y, wide, high)
        c.boxes(0, 0, c.w, c.h, BLACK, 0.72)
        c.boxes(x, y, wide, high, FAINT)
        c.boxes(x + 2 * u, y + 2 * u, wide - 4 * u, high - 4 * u, (10, 13, 19))
        c.text("Options", x + 56 * u, y + 46 * u, 36 * u, TEXT, glow=0.5)
        self.places, k, top = [], 0, y + 118 * u
        for title, rows in GROUPS:
            c.text(title, x + 56 * u, top + 16 * u, 13 * u, FAINT)
            c.boxes(x + 56 * u, top + 44 * u, wide - 112 * u, 1, RULE)
            top += 58 * u
            for row in rows:
                left, length, middle = x + 420 * u, 360 * u, top + self.ROW * u / 2
                chosen = k == self.at
                if chosen:
                    c.boxes(x + 36 * u, top + 3 * u, wide - 72 * u, (self.ROW - 6) * u, (22, 29, 41))
                c.text(row.name, x + 56 * u, middle - 9 * u, 18 * u, TEXT if chosen else QUIET)
                share = 0 if isinstance(row, Choice) else row.share(settings)
                if isinstance(row, Choice):
                    c.lines([(left + 10 * u, middle - 8 * u, left, middle), (left, middle, left + 10 * u, middle + 8 * u),
                             (left + length - 10 * u, middle - 8 * u, left + length, middle), (left + length, middle, left + length - 10 * u, middle + 8 * u)], 2 * u, QUIET)
                    c.text(row.text(settings), left + length / 2, middle - 9 * u, 18 * u, TEXT, "centre")
                elif isinstance(row, Switch):
                    c.boxes(left, middle - 13 * u, 52 * u, 26 * u, FAINT if share else RULE)
                    c.boxes(left + (28 if share else 4) * u, middle - 9 * u, 20 * u, 18 * u, TEXT if share else QUIET)
                else:
                    c.boxes(left, middle - 3 * u, length, 6 * u, RULE)
                    c.boxes(left, middle - 3 * u, length * share, 6 * u, QUIET)
                    c.boxes(left + length * share - 6 * u, middle - 14 * u, 12 * u, 28 * u, TEXT)
                if not isinstance(row, Choice):
                    c.text(row.text(settings), x + wide - 56 * u, middle - 9 * u, 18 * u, TEXT, "right")
                self.places.append((left, top, length, self.ROW * u))
                top += self.ROW * u
                k += 1
            top += 6 * u
        foot = y + high - 62 * u
        c.text("Esc: close    ↑ ↓ choose    ← → change", x + 56 * u, foot + 6 * u, 14 * u, QUIET)
        self.button = None
        if self.measure:
            w, h = 330 * u, 44 * u
            self.button = (x + wide - 56 * u - w, foot - 10 * u, w, h)
            c.boxes(*self.button, TEXT if self._inside(self.button) else (196, 206, 220))
            c.text("Measure the sound delay", self.button[0] + w / 2, foot + 5 * u, 14 * u, BLACK, "centre", weight=1.2)
