"""The game: choose a song, claim a ship, play, see the result.

    python -m beatit [--song folder-name]
"""
import argparse
import collections
import gc
import math
import random
import threading
import time

import numpy as np

from common import net, profile

from . import VERSION, badges, chart, figures, looks, paths, ribbons, sdl
from .abilities import ABILITIES
from .boss import FACE, Boss
from .characters import CHARACTERS
from .crew import SPEEDS, Crew, Seat
from .effects import Effects, Level
from .looks import look as look_of
from .options import Options
from .pace import Pace
from .potato import Potato
from .sdl import Key
from .preview import Preview
from .shelf import Jobs, Shelf
from .history import History, match, record
from .lobby import Lobby, strip
from .profiles import Profiles
from .scores import SLOTS, Scores
from .shared import LATER, Shared
from .stats import Numbers
from .slow import Clock, add_blocks, add_echoes
from .songlist import Button, SongList, clock
from .sound import RATE, Band, load_tracks
from .stack import GREY, LOCK, ROWS, STONE, Wall
from .vector import BLACK, FAINT, GAP, NAMES, QUIET, RULE, SHIP as SHIP_COLOUR, TEXT, WHITE, Canvas, text_width

STYLES = {"Band": "One band: everybody plays the song and the points add up",
          "Boss": "All against the song: clear blocks to beat it. What you miss comes back grey, and it strikes when its anger is full"}
LEAD_IN = 3.0                                                                   # seconds before the song begins
IN_HAND = 0.08                                                                  # a push still counts this long after the catch, and after letting go
STONE_WORTH = 500                                                               # points for a stone that reaches the bottom, times the multiplier
DOUBLED = 10.0                                                                  # seconds that a double block lasts
SLIDE = 0.12                                                                    # how long a pushed block slides before it falls
EARLY, LATE = 0.015, 0.075                                                      # how long a box can be caught, in seconds
BIG = 8                                                                        # units of a group that makes the picture zoom
GOLD, ALARM, BORDER = (248, 212, 78), (255, 140, 60), (78, 96, 122)
CLOCK, HURRY = (150, 255, 246), (184, 130, 255)                                 # of the blocks that slow the song down and speed it up
LINE, PHANTOM = (120, 176, 255), (255, 255, 255)
WAVES = (190, 255, 96)                                                           # of the block with reverb
TWICE, TREASURE = (255, 146, 48), (255, 196, 40)                                # of the double block and the golden one
GOLDEN_WORTH = 2000                                                             # points for a golden block, times the multiplier
NAME = 12                                                                       # letters in a name
PRAISE = ((70000, "excellent"), (25000, "sweet"), (9000, "nice"))              # points at once that bring a deep voice
HUSH = 5.0                                                                      # seconds from one of these words to the next
START = (Key.ENTER, Key.PAD_ENTER, Key.SPACE)


def wrap(text, size, width):
    """Splits a text into lines that fit."""
    lines = [""]
    for word in text.split():
        longer = f"{lines[-1]} {word}".strip()
        if lines[-1] and text_width(longer, size) > width:
            lines.append(word)
        else:
            lines[-1] = longer
    return lines


class Screen:
    captures = False                      # True hides the pointer and lets every mouse steer its own ship

    def __init__(self, app):
        self.app, self.c = app, app.c

    def handle(self, e): ...
    def draw(self, seconds): ...
    def changed(self, key): ...           # an option has a new value
    def ready_for_options(self): return True          # O was pressed
    def preview(self): return None        # the song to let the player hear
    typing = False                        # whether it takes letters. O does not open the options there
    pads = False                          # whether it reads gamepads itself. If not, they press keys, see PAD_KEYS
    def leave(self): ...
    def host_changed(self, mode): ...    # in a game on several PCs: the host chose something. mode: the mode is another one


# ---------------------------------------------------------------------------------------- songs
PAD_KEYS = {"up": Key.UP, "down": Key.DOWN, "left": Key.LEFT, "right": Key.RIGHT, "a": Key.ENTER, "start": Key.ENTER, "b": Key.ESCAPE,
            "view": Key.ESCAPE, "y": Key.O, "x": Key.TAB, "lb": Key.PAGE_UP, "rb": Key.PAGE_DOWN, "rt": Key.F2}           # a gamepad in the lists and menus


class Songs(Screen):
    typing = True

    def ready_for_options(self):
        return False                      # the letter belongs to the search

    def __init__(self, app):
        super().__init__(app)
        self.list = app.list
        self.list.on_play = lambda entry: app.go(Join(app, entry))
        self.inbox, self.dragging, self._checked, self._leaving = [], False, 0.0, -9.0
        self.by_key, self.pointed, self.since = True, None, 0.0      # the song that the mouse or the keys are on, since when
        self.buttons = [Button("Add songs", lambda: sdl.ask_files(self.c.window, self.inbox.extend), True),
                        Button("Add a folder", lambda: sdl.ask_folder(self.c.window, self.inbox.extend)),
                        Button("Players", lambda: app.go(Players(app))),
                        Button(f"Online: {len(app.net.pcs)} PCs" if app.net else "Play online", lambda: app.go(Online(app))),
                        Button("Options", lambda: app.options(True))]
        if app.net and app.net.host:
            app.net.choose(None)
        self.less, self.more = Button("-", lambda: self.change(-1)), Button("+", lambda: self.change(1))

    def change(self, step):
        jobs = self.app.jobs
        jobs.at_once = min(max(jobs.at_once + step, 1), jobs.most)

    def measure(self):
        self.app.go(Delay(self.app, lambda: self.app.go(Songs(self.app))))

    def preview(self):
        """The song under the mouse, or the one picked with the keys, once it has stayed for a moment."""
        row = None if self.by_key else self.list._row_at(*self.list.mouse)
        entry = row if hasattr(row, "song") else self.app.shelf.entries.get(self.list.picked)
        if entry is not self.pointed:
            self.pointed, self.since = entry, time.monotonic()
        return entry if time.monotonic() - self.since >= 0.4 else None

    def handle(self, e):
        if e.kind in ("key", "text", "move", "button", "wheel"):
            self.by_key = e.kind in ("key", "text")
        if e.kind == "key" and e.key == Key.F2 and not e.repeat:
            self.app.go(Players(self.app))
        elif e.kind == "key" and e.key == Key.F3 and not e.repeat:
            self.app.go(Online(self.app))
        elif e.kind == "key" and e.key == Key.ESCAPE and not e.repeat and self.list.search:
            self.list.find("")
        elif e.kind == "key" and e.key == Key.ESCAPE and not e.repeat:
            self.app.running = time.monotonic() - self._leaving > 3       # two presses, so nobody quits by accident
            self._leaving = time.monotonic()
            self.app.say("Press Esc again to quit")
        elif e.kind == "drop":
            self.inbox.append(e.path)
        elif e.kind in ("drag", "drag end"):
            self.dragging = e.kind == "drag"
        elif not self.list.handle(e, self.c.density) and e.kind == "button" and e.button == 1:
            for button in (*self.buttons, self.less, self.more):
                if button.over(self.list.mouse):
                    button.action()
                    break

    def draw(self, seconds):
        c, u = self.c, self.c.u
        if self.inbox:
            names, self.inbox[:] = list(self.inbox), []
            count = self.app.jobs.add(names)
            self.app.say(f"Added {count} song{'s' * (count != 1)}" if count else "No songs found there. It takes .mp3, .wav, .flac and .ogg")
        if time.monotonic() - self._checked > 1:
            self._checked = time.monotonic()
            self.app.shelf.refresh()
        left, right = 60 * u, c.w - 60 * u
        self.list.draw(c, left, 168 * u, right - left, c.h - 168 * u - 84 * u)
        c.boxes(0, 0, c.w, 158 * u, BLACK)
        size = 58 * u                                                        # the title, whose A is the ship
        x = left + c.text("Cl", left, 52 * u, size, TEXT, glow=0.8, weight=0.8) + GAP * size / 6
        c.lines(CHARACTERS[0].lines(x + size / 3, 52 * u + size / 2, size / 2), 0.085 * size * 0.8, SHIP_COLOUR, glow=1)
        c.text("udioSurf", x + size * (4 + GAP) / 6, 52 * u, size, TEXT, glow=0.8, weight=0.8)
        begin, x = x + size * (4 + GAP) / 6 + text_width("udioSurf", size) + 44 * u, right
        for button in reversed(self.buttons):
            x -= text_width(button.text, 15 * u) + 44 * u
            button.draw(c, x, 58 * u, self.list.mouse)
            x -= 14 * u
        wide = min(x - 16 * u - begin, 520 * u)
        self.list.draw_search(c, x - 16 * u - wide, 58 * u, wide, 46 * u)
        c.boxes(0, c.h - 76 * u, c.w, 76 * u, BLACK)
        c.boxes(left, c.h - 76 * u, right - left, 1, RULE)
        jobs, count = self.app.jobs, len(self.app.shelf.entries)
        running, waiting = len(jobs.running), len(jobs.waiting)
        status = f"{count} song{'s' * (count != 1)}. Click one to play it" if count else "No songs yet"
        if self.list.search:
            status = f"{len(self.list.songs())} of {count} songs. Esc: show all"
        if self.app.net and not self.list.search:
            others = [pc.called for pc in self.app.net.others]
            status = f"Choose a song for all {len(others) + 1} PCs" if others else "Nobody has joined yet. F3 shows the code"
            self.buttons[3].text = f"Online: {len(others) + 1} PC{'s' * bool(others)}"
        if running:
            status = f"Analysing {running} song{'s' * (running != 1)} at once" + (f", {waiting} waiting" if waiting else "") + ". You can play meanwhile"
        c.text(self.app.message or status, left, c.h - 46 * u, 14 * u, QUIET)
        x = right - c.text("Gamepad    A: play    X: favourite    RT: players    Y: options    B: quit" if sdl.pads else "Tab: favourite    F2: players    Delete: remove a song    F11: full screen    Esc: quit", right, c.h - 46 * u, 14 * u, FAINT, "right") - 90 * u
        self.more.draw(c, x, c.h - 62 * u, self.list.mouse)
        c.text(jobs.at_once, x - 28 * u, c.h - 47 * u, 16 * u, TEXT, "centre")
        self.less.draw(c, x - 106 * u, c.h - 62 * u, self.list.mouse)
        c.text("Songs at once", x - 122 * u, c.h - 46 * u, 14 * u, QUIET, "right")
        if not self.app.shelf.entries and not self.app.jobs.jobs or self.dragging:
            a, b = 230 * u, c.h - 130 * u
            c.boxes(left, a, right - left, b - a, BLACK)
            c.lines([(left, a, right, a), (right, a, right, b), (right, b, left, b), (left, b, left, a)], 2 * u,
                    TEXT if self.dragging else FAINT, glow=0.6 if self.dragging else 0)
            c.text("Drop songs or whole folders here", c.w / 2, c.h / 2 - 20 * u, 32 * u, TEXT, "centre")
            c.text(".mp3, .wav, .flac or .ogg. The first one also fetches Spleeter, once (180 MB)", c.w / 2, c.h / 2 + 44 * u, 14 * u, QUIET, "centre")


class Players(Profiles, Screen):
    """The profiles."""

    def __init__(self, app):
        Screen.__init__(self, app)
        self.start(app, lambda: app.go(Songs(app)))
        self.done = Button("Back", self.back)

    def handle(self, e):
        self.input(e, self.c.density)

    def draw(self, seconds):
        self.paint(self.c, self.done)


class Online(Lobby, Screen):
    """Host a game for other PCs, or join one."""

    def __init__(self, app):
        Screen.__init__(self, app)
        self.begin(app, lambda: app.go(Songs(app)))

    def handle(self, e):
        self.input(e, self.c.density)

    def draw(self, seconds):
        self.paint(self.c)


# ---------------------------------------------------------------------------------------- regions
class Regions(Screen):
    """What the join screen and the game share: one region per player, with a ship that cannot leave it."""
    captures = True

    def width(self, count):
        """Never more than half the screen, so that nobody has to travel far with the mouse."""
        return self.c.w / max(2, count)

    def region(self, k, count):
        width = self.width(count)
        return (self.c.w - width * count) / 2 + k * width, width

    def ship_size(self, width, columns):
        return min(26 * self.c.u, 0.62 * width / columns, width * 0.12)

    def place(self, seats, columns):
        for k, (seat, n) in enumerate(zip(seats, columns)):
            width = self.region(k, len(seats))[1]
            seat.margin = min(0.3, 0.9 * self.ship_size(width, n) / width)
            seat.set_columns(n)
            if not seat.keyboard:                          # the region may just have become narrower
                seat.x = min(max(seat.x, seat.margin), 1 - seat.margin)

    def borders(self, count, top, bottom):
        for k in range(count + 1 if count else 0):
            x = self.region(k, count)[0]
            if 1 < x < self.c.w - 1:
                wide = max(2, 3 * self.c.u)
                self.c.boxes(x - wide / 2, top, wide, bottom - top, BORDER)

    def lanes(self, x, width, columns, top, bottom):
        inner = x + np.arange(1, columns) * width / columns
        self.c.boxes(inner - 0.5, top, 1, bottom - top, RULE, 0.55)


# ---------------------------------------------------------------------------------------- join
class Spot:
    """Something on the preparation screen that a player can choose."""
    __slots__ = ("seat", "what", "value", "x", "y", "w", "h")

    def __init__(self, seat, what, value, x, y, w, h):
        self.seat, self.what, self.value, self.x, self.y, self.w, self.h = seat, what, value, x, y, w, h


class Join(Regions):
    pads = True

    def __init__(self, app, entry):
        super().__init__(app)
        app.crew.drop_absent()
        self.entry, self.song = entry, entry.song
        self.tracks, self.spots = entry.playable, []
        self.net = app.net
        self.led = self.net is not None and not self.net.host      # somebody else is the host, and decides the mode
        for seat in app.crew.seats:
            seat.number = None
        self._leaving = -9.0
        self.naming, self.draft = None, ""                         # who is getting another name, and what has been typed
        self.assign(self.app.crew.seats)
        if self.net and self.net.host:
            self.net.choose(entry)

    @property
    def typing(self):
        return self.naming is not None

    def host_changed(self, mode):
        """The host chose something: the mode counts for all, and in versus also difficulty and colours."""
        if mode:
            self.assign(self.app.crew.seats)
        self.follow_host()

    def follow_host(self):
        lead = self.net.lead if self.led and self.app.versus else None
        for seat in self.app.crew.seats if lead else ():
            seat.level, seat.bundle = lead["level"], tuple(t for t in self.tracks if t in lead["bundle"]) or seat.bundle

    def ready_for_options(self):
        return not self.typing                                     # the letter belongs to the name

    def names(self):
        """The names that were used before, the last ones first."""
        return self.app.settings.setdefault("names", [])

    def rename(self, seat):
        """Everything that is typed from now on is the name of this player, until Enter."""
        self.settle_name()
        self.naming, self.draft = seat, seat.name

    def settle_name(self, keep=True):
        seat, self.naming = self.naming, None
        if seat and keep:
            self.call(seat, self.draft.strip())

    def call(self, seat, name):
        known = self.names()
        name = next((n for n in known if n.casefold() == name.casefold()), name)       # ana is the same player as Ana
        seat.name = name
        if name:
            known[:] = [name, *(n for n in known if n != name)][:20]

    def write(self, e):
        """A key or a letter while somebody types a name."""
        if e.kind == "text":
            self.draft = (self.draft + "".join(c for c in e.path if c.isprintable()))[:NAME]
        elif e.key == Key.BACKSPACE:
            self.draft = self.draft[:-1]
        elif not e.repeat and e.key in (Key.ENTER, Key.PAD_ENTER, Key.ESCAPE):
            self.settle_name(e.key != Key.ESCAPE)

    def following(self):
        """The mode after this one: (versus, style, potato)."""
        app = self.app
        if app.versus:
            return (False, "Band", False) if app.potato else (True, "Band", True)
        return (False, "Boss", False) if app.style == "Band" else (True, "Band", False)

    def measure(self):
        self.app.go(Delay(self.app, lambda: self.app.go(Join(self.app, self.entry))))

    def preview(self):
        return self.entry

    def span(self):
        """From where to where the regions go on this screen."""
        return 244 * self.c.u, self.c.h - 190 * self.c.u

    def cursor(self, count):
        """The size of the ships that point here."""
        return min(20 * self.c.u, 0.05 * self.width(count))

    def pointing(self, k, x, y):
        """The strokes of a ship whose nose is at (x, y). It lies tilted, like the pointer of Windows, so that it does not
        cover what it points at."""
        size, tilt = self.cursor(len(self.app.crew.seats)), 0.7
        ship = CHARACTERS[self.app.crew.seats[k].character]
        return ship.lines(x + np.sin(tilt) * size, y + np.cos(tilt) * size, size, -tilt / 0.35)

    def tip(self, k):
        """Where the nose of a mouse player's ship points."""
        seats, (top, foot) = self.app.crew.seats, self.span()
        x, width = self.region(k, len(seats))
        return x + seats[k].x * width, top + seats[k].y * (foot - top)

    def pick(self, seat, what, value):
        """A player chooses something. In versus, difficulty and colours are the same for everyone."""
        if what == "name":
            self.rename(seat)
            return
        if self.led and self.app.versus and what in ("track", "level", "bundle"):
            self.app.say("In versus the host chooses difficulty and colours for everybody")
            return
        if what == "track":                                        # switches one colour on or off, but the last one stays
            kept = set(seat.bundle) ^ {value}
            if not kept:
                return
            what, value = "bundle", tuple(t for t in self.tracks if t in kept)
        if what == "speed":
            seat.speed = SPEEDS[(SPEEDS.index(seat.speed) + 1) % len(SPEEDS)]
        else:
            for other in self.app.crew.seats if self.app.versus and what != "character" else [seat]:
                setattr(other, what, value)

    def assign(self, seats):
        """Gives these players a bundle of colours, each as different from the others' as possible."""
        app = self.app
        for seat in seats:
            seat.bundle = ()
        for seat in seats:
            others = [s.bundle for s in app.crew.seats if s is not seat and s.bundle]
            seat.bundle = others[0] if app.versus and others else chart.fresh_bundle(self.tracks, app.colours, others)

    def handle(self, e):
        app, seats = self.app, self.app.crew.seats
        if e.kind == "unplugged":
            app.crew.drop(e.device)
            return
        if e.kind == "pad gone":
            app.crew.drop_absent()
            return
        if self.naming and self.naming not in seats:
            self.naming = None
        if self.naming and e.kind in ("key", "text", "key up"):
            self.write(e)
            return
        if self.naming and e.kind in ("button", "pad"):            # a click anywhere ends it
            self.settle_name()
            if e.kind == "pad":
                return
        joined = app.crew.join(e)
        if joined:
            before = app.settings.get("called", [])                # the name from last time in this place
            name = before[len(seats) - 1] if len(seats) <= len(before) else ""
            if len(seats) == 1 and app.owner:                      # who signed in to Claudio Party
                name = app.owner.name
            joined.name = "" if name in [s.name for s in seats[:-1]] else name
            joined.level = seats[0].level if app.versus and len(seats) > 1 else 2
            taken = [s.character for s in seats[:-1]]              # someone nobody else plays yet
            joined.character = min(range(len(CHARACTERS)), key=lambda n: (taken.count(n), n))
            self.assign([joined])
            self.follow_host()
            return
        if e.kind == "move":
            seat, _ = app.crew.steer(e, self.width(len(seats)), self.c.density)
            if seat:                                               # the cursor cannot leave the player's region either
                (top, foot), width = self.span(), self.width(len(seats))
                across, down = self.cursor(len(seats)) / width, self.cursor(len(seats)) / (foot - top)
                seat.x = min(max(seat.x, 0.6 * across), 1 - 1.95 * across)
                seat.y = min(max(seat.y + e.dy * self.c.density * seat.speed / (foot - top), 0.5 * down), 1 - 2.1 * down)
        elif e.kind == "button":
            seat = app.crew.pointer(e.device)
            if seat and e.button == 2:
                app.crew.steer(e, self.width(len(seats)))
            elif seat:
                x, y = self.tip(seats.index(seat))
                for spot in self.spots:
                    if spot.seat is seat and spot.x <= x < spot.x + spot.w and spot.y <= y < spot.y + spot.h:
                        self.pick(seat, spot.what, spot.value)
        elif e.kind in ("key", "pad"):
            seat, across, down = app.crew.choose(e)
            if seat:
                seat.row = (seat.row + down) % 4                   # 3 is the name, on top
                if across and seat.row == 3:                       # one of the names from before, or none
                    known = ["", *sorted(self.names(), key=str.lower)]
                    at = known.index(seat.name) if seat.name in known else 0
                    seat.name = known[(at + across) % len(known)]
                if across and seat.row == 0:
                    self.pick(seat, "character", (seat.character + across) % len(CHARACTERS))
                elif across and seat.row == 1:
                    self.pick(seat, "level", min(max(seat.level + across, 1), 4))
                elif across and self.tracks:
                    choices = chart.bundles(self.tracks, len(seat.bundle))
                    self.pick(seat, "bundle", choices[(choices.index(seat.bundle) + across) % len(choices)])
                return
        if e.kind == "pad" and e.button == "a" or e.kind == "key" and e.key in (Key.ENTER, Key.PAD_ENTER) and not e.repeat:
            seat = next((s for s in seats if s.keyboard and s.row == 3 and s.device == e.device and s.pad == (e.kind == "pad")), None)
            if seat:                                               # Enter or A on a name: type it
                self.rename(seat)
                return
        if e.kind == "pad" and e.button == "b" and app.crew.gamepad(e.device):
            seats.remove(app.crew.gamepad(e.device))
        elif e.kind == "pad":                                      # the keys for everybody, on a gamepad
            key = {"start": Key.ENTER, "view": Key.ESCAPE, "b": Key.ESCAPE, "x": Key.TAB, "lb": Key.L, "rb": Key.C, "rt": Key.I}.get(e.button)
            if e.button == "y":
                app.options(True)
            elif key:
                self.handle(sdl.Event("key", key=key))
        if e.kind == "key" and not e.repeat:
            if e.key == Key.ESCAPE and self.led:
                if self.net.ready:
                    self.net.ready = False
                elif time.monotonic() - self._leaving < 3:
                    app.hang_up()
                else:
                    self._leaving = time.monotonic()
                    app.say("Press Esc again to leave the game")
            elif e.key == Key.ESCAPE:
                app.go(Songs(app))
            elif e.key == Key.BACKSPACE and seats:
                seats.pop()
            elif self.led and e.key in (Key.TAB, Key.I, Key.L, Key.C):
                app.say("The host chooses the mode, the lanes and the colours")
            elif e.key == Key.TAB:                                 # band, boss, versus, hot potato, and round again
                before = app.versus
                app.versus, app.style, app.potato = self.following()
                if app.versus != before:
                    for other in seats:
                        other.level = seats[0].level if app.versus else other.level
                    self.assign(seats)
            elif e.key == Key.I:
                app.iron = not app.iron
            elif e.key == Key.L:
                app.lanes = chart.LANES[(chart.LANES.index(app.lanes) + 1) % len(chart.LANES)]
            elif e.key == Key.C:
                app.colours = app.colours % 5 + 1 if app.colours < min(5, len(self.tracks)) else 1
                self.assign(seats)
            elif e.key in START and seats and self.tracks:
                app.settings["called"] = [s.name for s in seats]
                app.save()
                begin = lambda: app.go(Play(app, self.entry))
                if self.led:
                    begin = self.get_ready
                elif self.net and self.net.others:
                    if self.net.missing():
                        app.say(f"Waiting for {self.net.missing()}")
                        return
                    begin = lambda: app.go(Play(app, self.entry, Shared(self.net, self.net.start())))
                begin() if "delay" in app.settings else app.go(Delay(app, begin))

    def get_ready(self):
        """A guest is ready, or not any more."""
        self.net.ready = not self.net.ready
        if self.app.screen is not self and self.net.song:          # it measured the sound delay first
            self.app.go(Join(self.app, self.net.song))

    def draw(self, seconds):
        c, u, app = self.c, self.c.u, self.app
        seats, palette = app.crew.seats, self.entry.palette
        colours = palette.colours
        app.crew.tick(seconds)
        self.place(seats, [app.lanes] * len(seats))
        c.text(self.entry.title, c.w / 2, 40 * u, 30 * u, TEXT, "centre", width=c.w * 0.5, squeeze=0.7, glow=0.4)
        best = app.scores.top(self.entry.folder.name, 4)
        for n, run in enumerate(best):                                   # the best runs on this song
            y = (30 + 22 * n) * u
            c.text(f"{n + 1}  {run['name']}", c.w * 0.785, y, 12.5 * u, GOLD if n == 0 else QUIET, width=c.w * 0.085)
            c.text(f"{run['score']:,}".replace(",", " "), c.w * 0.93, y, 12.5 * u, GOLD if n == 0 else QUIET, "right")
            c.text(badges.LEVELS[run["level"] - 1].name, c.w * 0.94, y, 12.5 * u, FAINT)
        if best:
            c.text("High scores", c.w * 0.785, 10 * u, 11 * u, FAINT)
        c.text("    ".join(t for t in (self.entry.artist, clock(self.entry.seconds), f"{self.entry.tempo:.0f} beats a minute") if t),
               c.w / 2, 88 * u, 14 * u, QUIET, "centre", width=c.w * 0.5)
        SongList.glance(c, self.entry, c.w * 0.1, 126 * u, c.w * 0.8, 84 * u)
        (top, foot), self.spots = self.span(), []
        c.boxes(0, top, c.w, 1, RULE)
        c.boxes(0, foot, c.w, 1, RULE)
        self.borders(len(seats), top, foot)
        for k in range(len(seats)):
            self._choices(k, top, foot)
        for k in range(len(seats) - 1):                                  # the colours that match across this border
            shared = [t for t in seats[k].bundle if t in seats[k + 1].bundle]
            x, chip = self.region(k + 1, len(seats))[0], min(14 * u, self.width(len(seats)) * 0.05)
            if shared:
                y = top + 470 * u + (np.arange(len(shared)) - len(shared) / 2) * 2 * chip
                c.boxes(x - 1.2 * chip, y[0] - chip, 2.4 * chip, y[-1] - y[0] + 3 * chip, BLACK)
                c.boxes(x - chip / 2, y, chip, chip, np.array([colours[t] for t in shared]))
        for k, seat in enumerate(seats):                                 # the cursors, on top of everything
            if seat.keyboard:
                what, values = (("character", (seat.character,)), ("level", (seat.level,)), ("track", seat.bundle), ("name", (None,)))[seat.row]
                chosen = [s for s in self.spots if s.seat is seat and s.what == what and s.value in values]
                if not chosen:
                    continue
                spot = chosen[0]
                x, y = spot.x + (0.6 if seat.row == 2 else 0.74) * spot.w, spot.y + 0.62 * spot.h
            else:
                x, y = self.tip(k)
            c.lines(self.pointing(k, x, y), 2.2 * u, WHITE, glow=0.5)
        if not self.tracks:
            c.text("No notes were found in this song", c.w / 2, c.h / 2, 26 * u, TEXT, "centre")
        elif not seats:
            c.text("Move a mouse, press a key or press A on a gamepad to get a ship", c.w / 2, c.h / 2 - 30 * u, 30 * u, TEXT, "centre", glow=0.5)
            c.text("Every mouse and every gamepad is a player. So are the keys A D, and the keys ← →, on every keyboard", c.w / 2, c.h / 2 + 34 * u, 15 * u, QUIET, "centre")
        left, right = 48 * u, c.w - 48 * u
        wide = c.text("Versus: Hot potato" if app.versus and app.potato else "Versus" if app.versus else f"Co-op: {app.style}", left, foot + 28 * u, 24 * u, TEXT)
        if app.iron:
            wide += c.text("+ Iron mode", left + wide + 18 * u, foot + 28 * u, 24 * u, ALARM, glow=0.4) + 36 * u
            c.text(f"A lost lane locks you for {LOCK:.0f} s: no points, no new blocks", left + wide, foot + 34 * u, 14 * u, QUIET, width=c.w * 0.3, squeeze=0.7)
        c.text(("Catch the hot potato to pass it on. Miss it and it breaks a block. When its time is up, it blows up your stack"
                if len(seats) > 1 else "The hot potato needs two players or more") if app.versus and app.potato else "The same boxes for everyone, in other lanes for each. The highest score wins" if app.versus else STYLES[app.style], left, foot + 72 * u, 14 * u, QUIET, width=c.w * 0.62, squeeze=0.7)
        goal = "Stack 4 or more units of one colour to clear them" + (", also across the border with your neighbour" if len(seats) > 1 else "")
        c.text(goal, left, foot + 106 * u, 14 * u, TEXT, width=c.w * 0.66, squeeze=0.8)
        c.text("Your character's ability is on the left and right button, on Q E, on ↑ ↓ or on LB RB. Rare colours are worth more", left, foot + 140 * u, 14 * u, TEXT, width=c.w * 0.62, squeeze=0.8)
        c.text(f"L: {app.lanes} lanes    C: {min(app.colours, max(1, len(self.tracks)))} colours    O: options", right, foot + 32 * u, 16 * u, TEXT, "right")
        if self.net:
            strip(self, left, 34 * u)
        if app.message:
            c.text(app.message, c.w / 2, top - 26 * u, 16 * u, GOLD, "centre", width=c.w * 0.8)
        if self.led:
            arriving = self.net.arriving
            c.text("The host decides the mode and starts the song", right, foot + 74 * u, 14 * u, QUIET, "right")
            text = f"The song is on its way: {100 * arriving.share:.0f}%" if arriving and not arriving.here else "Ready. Enter: not yet" if self.net.ready else "Enter: I am ready"
            c.text(text, right, foot + 108 * u, 20 * u, GOLD if self.net.ready else TEXT, "right", glow=0.4)
            c.text("Esc: leave the game", right, foot + 146 * u, 14 * u, QUIET, "right")
            return
        versus, style, potato = self.following()
        hints = [("Tab", "hot potato" if potato else "versus" if versus else f"co-op: {style.lower()}")]
        hints += [("I", "iron mode off" if app.iron else "iron mode")]
        hints += [("Backspace", f"remove {seats[-1].called(len(seats) - 1)}")] if seats else []
        c.text("    ".join(f"{key}: {what}" for key, what in hints), right, foot + 74 * u, 14 * u, QUIET, "right")
        waiting = self.net.missing() if self.net else ""
        c.text(f"Waiting for {waiting}" if waiting else "Enter: start    Esc: songs", right, foot + 116 * u, 14 * u, GOLD if waiting else QUIET, "right", width=0.4 * c.w)
        if sdl.pads:
            c.text("Gamepad    Start: start    X: mode    Y: options", right, foot + 143 * u, 12 * u, QUIET, "right")
            c.text("LB: lanes    RB: colours    RT: iron    View: songs", right, foot + 165 * u, 12 * u, QUIET, "right")

    def _choices(self, k, top, foot):
        """What one player can choose: character, difficulty, colours and mouse speed."""
        c, u, app = self.c, self.c.u, self.app
        seat, palette, (x, width) = app.crew.seats[k], self.entry.palette, self.region(k, len(app.crew.seats))
        middle, left, inner = x + width / 2, x + 0.08 * width, 0.84 * width
        inner = min(inner, 620 * u)
        left = middle - inner / 2
        pointer = None if seat.keyboard else self.tip(k)

        def spot(what, value, x, y, w, h, chosen):
            """A place to point at. Returns the colour for what is written there."""
            over = pointer and x <= pointer[0] < x + w and y <= pointer[1] < y + h
            self.spots.append(Spot(seat, what, value, x, y, w, h))
            if chosen or over:
                c.boxes(x + u, y, w - 2 * u, h, (32, 42, 58) if chosen else (17, 23, 32))
            return TEXT if chosen or over else FAINT

        def label(text, y, row):
            c.text(text, middle, top + y * u, min(11.5 * u, width * 0.05), TEXT if seat.keyboard and seat.row == row else FAINT, "centre")

        naming = self.naming is seat
        spot("name", None, left, top + 5 * u, inner, 42 * u, naming)
        name = self.draft + ("_" if time.monotonic() % 1 < 0.6 else " ") if naming else seat.called(k)
        c.text(name, middle, top + 13 * u, min(28 * u, width * 0.17), GOLD if naming else WHITE, "centre", glow=0.7, width=inner, squeeze=0.35)
        how = "Type the name, then Enter" if naming else f"{seat.device_name}    " + ("Up, then Enter: name" if seat.keyboard and not seat.pad else "Up, then A: name" if seat.pad else "Click the name to change it")
        c.text(how if naming or width > 300 * u else seat.device_name, middle, top + 53 * u, 12.5 * u, QUIET, "centre", width=0.96 * width, squeeze=0.8)

        label("Character", 78, 0)
        cell = inner / len(CHARACTERS)
        for n, character in enumerate(CHARACTERS):
            colour = spot("character", n, left + n * cell, top + 96 * u, cell, 66 * u, n == seat.character)
            size = min(21 * u, cell * 0.36)
            character.draw(c, left + (n + 0.5) * cell, top + 127 * u, size, colour, 1.0, 0.4 if n == seat.character else 0.0)
        who = CHARACTERS[seat.character]
        c.text(who.name, middle, top + 173 * u, min(20 * u, width * 0.09), TEXT, "centre", glow=0.4)
        if width > 260 * u:
            for n, line in enumerate(wrap(who.what, 13 * u, max(inner, 0.94 * width))[:3]):
                c.text(line, middle, top + (206 + 20 * n) * u, 13 * u, TEXT, "centre")

        label("Difficulty", 274, 1)
        cell = inner / len(badges.LEVELS)
        for n, level in enumerate(badges.LEVELS):
            chosen = n + 1 == seat.level
            colour = spot("level", n + 1, left + n * cell, top + 292 * u, cell, 74 * u, chosen)
            level.draw(c, left + (n + 0.5) * cell, top + 319 * u, min(18 * u, cell * 0.3), GOLD if chosen else colour, 1.0, 0.4 if chosen else 0.0)
            c.text(level.name, left + (n + 0.5) * cell, top + 348 * u, min(11.5 * u, cell * 0.17), colour, "centre")
        chosen = badges.LEVELS[seat.level - 1]
        c.text(f"{chosen.bonus} points at the end", middle, top + 375 * u, 12.5 * u, QUIET, "centre", width=inner, squeeze=0.6)

        label("Colours", 403, 2)
        for n, track in enumerate(self.tracks):
            chosen, y = track in seat.bundle, top + (420 + 27 * n) * u
            colour = spot("track", track, left, y, inner, 25 * u, chosen)
            chip = min(12 * u, width * 0.05)
            size, edge = min(13 * u, width * 0.06), (0.17 if width > 260 * u else 0.04) * inner
            c.boxes(left + edge, y + 12.5 * u - chip / 2, chip, chip, palette.colours[track], 1.0 if chosen else 0.45)
            wide = c.text(palette.worth(track), left + inner - edge, y + 6 * u, size, TEXT if chosen else colour, "right")
            c.text(NAMES[track], left + edge + 2 * chip, y + 6 * u, size, palette.colours[track] if chosen else colour, width=inner - 2 * edge - 2.6 * chip - wide, squeeze=0.6)

        if seat.pad:
            c.text("↑ ↓: up, down    ← →: change    B: leave", middle, top + 574 * u, 12.5 * u, FAINT, "centre", width=inner, squeeze=0.6)
        elif seat.keyboard:
            keys = (("W S", "A D"), ("↑ ↓", "← →"))[seat.layout]
            c.text(f"{keys[0]}: up, down    {keys[1]}: change", middle, top + 574 * u, 12.5 * u, FAINT, "centre", width=inner, squeeze=0.6)
        else:
            colour = spot("speed", None, left, top + 562 * u, inner, 36 * u, False)
            c.text(f"Mouse speed {seat.speed * 100:.0f}%", middle, top + 574 * u, 12.5 * u, colour if colour == TEXT else QUIET, "centre", width=inner, squeeze=0.6)


# ---------------------------------------------------------------------------------------- play
class Tally:
    """What one player has done so far."""

    def __init__(self, bundle, rare=None):
        self.score, self.caught, self.passed = 0.0, 0, 0
        self.cleared, self.largest, self.joined, self.lost, self.empty = 0, 0, 0, 0, 0      # joined: groups shared with a neighbour
        self.lanes, self.badges, self.level = 0, [], 1
        # For the badges
        self.bundle, self.colours, self.rare = bundle, len(bundle), rare
        self.got, self.seen, self.units = collections.Counter(), collections.Counter(), collections.Counter()      # per colour
        self.giant, self.chain, self.uses, self.encore, self.character, self.victory = 0, 0, 0, 0, 0, False
        self.until, self.doubled = -99.0, 0              # double points: until when, and how many they have brought
        self.colour = WHITE
        self.sources = collections.Counter()             # points by where they came from
        self.took = collections.Counter()                # special blocks, and what happened with the hot potato
        self.gained = collections.Counter()              # points per colour, for the favourite one
        self.flags = 0                                   # columns with all colours in order
        self.numbers = Numbers()                         # everything else that is counted, only for the statistics
        self.parts = np.zeros(SLOTS)                     # the points of each part of the song, for the map and the phantoms


class Hand:
    """The block a player has just caught. It waits a moment above the stack, and slides if it was pushed."""
    __slots__ = ("box", "track", "units", "lane", "x", "until")

    def __init__(self, box, units, x, until):
        self.box, self.track, self.units, self.lane, self.x, self.until = box, box.track, units, box.column + box.push, x, until


class Play(Regions):
    pads = True

    def __init__(self, app, entry, shared=None):
        """shared: the other PCs, see shared.py. Then the players at this PC come first, `own` of them, and only those are judged here."""
        super().__init__(app)
        self.entry, self.song, self.palette, self.shared = entry, entry.song, entry.palette, shared
        self.seats = shared.seats(app.crew.seats) if shared else list(app.crew.seats)
        self.versus, self.style, self.iron = app.versus, app.style, app.iron
        count = len(self.seats)
        self.own = shared.own if shared else count
        self.luck = random.Random(shared.start["seed"] if shared else app.settings.get("seed"))
        self.parts = chart.build(self.song, self.seats, self.versus, app.lanes, None if shared else [self.width(count)] * count, self.luck, bool(shared))
        self.choruses = chart.add_specials(self.song, self.parts, self.seats, self.versus, self.luck)
        self.slow = Clock()                                              # the song keeps its speed until somebody takes a block that changes it
        delay = LATER if shared else app.settings.get("delay", 0) / 1000
        self.plans = add_blocks(self.song, self.parts, self.seats, self.versus, delay)
        self.plans += add_echoes(self.song, self.parts, self.seats, self.versus, delay, self.luck, self.plans)
        chart.add_golden(self.song, self.parts, self.seats, self.versus, self.luck)
        chart.add_stones(self.song, self.parts, self.versus, self.luck)
        ribbons.add(self.song, self.parts, self.seats, self.versus, self.luck, [(p.start, p.end) for p in self.plans if p.start is not None and p.speed < 1])
        if shared:
            self.seats, self.parts = shared.sort(self.seats, self.parts)
            shared.game = self
        units = sum(b.units for p in self.parts for b in p.boxes if b.track not in (STONE, *chart.SPECIAL) and (not b.mate or b.column < b.mate.column))
        self.boss = Boss(units, count) if self.style == "Boss" and not self.versus else None
        self.fall = chart.Fall(self.song, app.settings.get("pace", 1.0))
        self.tallies = [Tally(s.bundle, max(s.bundle, key=self.palette.order.index, default=None)) for s in self.seats]
        for tally, seat in zip(self.tallies, self.seats):
            tally.level, tally.character = seat.level, seat.character
        self.phantoms = [app.scores.phantom(entry.folder.name, s.level, p.columns) if k < self.own else None for k, (s, p) in enumerate(zip(self.seats, self.parts))]
        self.loud = None                                                 # how loud the song is at each moment, once it is loaded
        self.maps = [chart.climb(self.song, p.boxes, p.columns) for p in self.parts]
        self.end = max((b.time + b.hold for p in self.parts for b in p.boxes), default=0.0)
        self.wall = Wall((p.columns for p in self.parts), self.palette.tenths, self.iron,
                         [[t for t in self.palette.order if t in s.bundle] for s in self.seats])      # all stacks, side by side
        self.wall.foreign = set(range(self.own, count))
        self.over, self._prepared = False, None                          # over: only the results of the other PCs are missing
        self.abilities = [ABILITIES[CHARACTERS[s.character].name](self, k) for k, s in enumerate(self.seats)]
        self.hands = [None] * count
        self.last = [(0, -99.0)] * count                                 # the push button each player let go last, and when
        self.bursts, self.shards, self.words = [], [], []
        self.paused, self.band, self.effects, self.note, self.note_until = False, None, None, "", 0.0
        self.first = [0] * count
        self.back, self.drums = looks.Background(self.song), looks.Drums(self.song)
        self.popped, self.kick = [-9.0] * count, -9.0              # when each player last caught, and the last big moment
        self.bars = self.fall(np.array(self.song["bars"]))
        self.looks = []
        for part in self.parts:
            boxes = part.boxes
            times, holds = np.array([b.time for b in boxes]), np.array([b.hold for b in boxes])
            look = {"drop": self.fall(times) if boxes else times, "end": self.fall(times + holds) if boxes else times,
                    "x": np.array([b.x for b in boxes]), "w": np.array([b.w for b in boxes]), "units": np.array([b.units for b in boxes]),
                    "rgb": np.array([self.shade(b.gift or b.track, 0.7 + 0.3 * min(1, b.strength * 1.3)) for b in boxes], np.float32).reshape(-1, 3),
                    "alpha": np.ones(len(boxes), np.float32), "holding": np.zeros(len(boxes), bool),
                    "white": np.array([b.track == chart.WHITE for b in boxes], bool), "plain": np.array([b.path is None for b in boxes], bool)}
            self.looks.append(look)
        self.said, self.memes, self.ahead = -99.0, [], None              # the last deep voice, the flags that are being shown, and who has the most points
        self.potato = Potato(self) if self.versus and app.potato and count > 1 else None
        self.share, self.problem, self.left, self.flash = 0.0, "", False, -9.0
        self.now = -3.0
        gc.collect()
        gc.disable()                      # no clean-up pauses in the middle of a song
        threading.Thread(target=self._load).start()                      # not a daemon: Python must not shut down under it

    def shade(self, track, light=1.0):
        special = {chart.DOUBLE: TWICE, chart.SLOW: CLOCK, chart.FAST: HURRY, chart.GOLDEN: TREASURE, chart.ECHO: WAVES}.get(track)
        if special:
            return np.array(special, np.float32)
        return np.array(WHITE if track == chart.WHITE else self.palette.colours[track], np.float32) * (1 if track == chart.WHITE else light)

    def _load(self):
        try:
            tracks = load_tracks(self.entry.folder, self.song, self._loaded)
            self._pieces = [plan.pieces(tracks) for plan in self.plans]
            self.loud = Level(tracks)
            self._tracks = tracks
        except Exception as problem:
            self.problem = f"The song could not be opened: {problem}"

    def _loaded(self, share):
        if self.left:
            raise InterruptedError("nobody waits for this song any more")
        self.share = share

    def region(self, k, count):
        """With players at other PCs: those at this one get more room, up to half the screen each, and stand at the left."""
        if not self.shared:
            return super().region(k, count)
        others = count - self.own
        mine = min(self.c.w / 2, self.c.w / (self.own + 0.5 * others)) if others else self.c.w / max(2, count)
        rest = min(mine, (self.c.w - mine * self.own) / max(1, others))
        start = (self.c.w - mine * self.own - rest * others) / 2
        return (start + k * mine, mine) if k < self.own else (start + self.own * mine + (k - self.own) * rest, rest)

    def leave(self):
        self.left = True
        gc.enable()
        if self._prepared:
            for one in self._prepared[::-1]:
                one.close()
        if self.effects:
            self.effects.close()
        if self.band:
            self.band.close()

    # ---------------------------------------------------------------------------- input
    def handle(self, e):
        if e.kind == "blur" and self.band and not self.paused:
            self.pause(True)
        if e.kind == "pad gone":
            if self.band and not self.paused and any(s.absent for s in self.seats):
                self.pause(True)
            return
        if e.kind == "pad" and (e.button == "start" or (self.paused or not self.band) and e.button in ("a", "y", "view")):
            if e.button == "y":                                          # B and X stay free, because hurried players press them
                if self.band:
                    self.app.options(True)
            elif e.button == "view" or self.band:
                self.handle(sdl.Event("key", key=Key.ESCAPE if e.button == "view" else Key.P if e.button == "start" else Key.ENTER))
            return
        if e.kind == "key" and not e.repeat:
            if e.key == Key.ESCAPE:
                if self.over:
                    pass
                elif self.shared and (self.paused or self.problem or not self.band):
                    self.shared.session.leave_song()
                    self.app.go(Songs(self.app) if self.shared.session.host or self.shared.session.closed else Online(self.app))
                elif self.paused or self.problem or not self.band:
                    self.app.go(Songs(self.app))
                else:
                    self.pause(True)
                return
            if self.paused and e.key in START:
                self.pause(False)
                return
            if e.key == Key.P and self.band:
                self.pause(not self.paused)
                return
            step = {Key.MINUS: -5, Key.PAD_MINUS: -5, Key.EQUALS: 5, Key.PAD_PLUS: 5}.get(e.key)
            if step and self.band:
                delay = self.app.settings.get("delay", 0) + step
                self.app.settings["delay"] = min(max(delay, -100), 500)
                self.app.changed("delay")
                self.tell(f"Sound delay {self.app.settings['delay']} ms")
                return
        seat, step, down = self.app.crew.push(e)                         # also in a pause, or a button would seem to be held
        if seat in self.seats:
            k = self.seats.index(seat)
            if not down:
                self.last[k] = (step, self.now)
            elif not self.paused and self.band:
                self.abilities[k].press(step)
                self.late(k)
            return
        if not self.paused:
            seat, wish = self.app.crew.steer(e, self.region(0, len(self.seats))[1], self.c.density)
            if wish == "speed":
                self.tell(f"{seat.called(self.seats.index(seat))}: mouse speed {seat.speed * 100:.0f}%")

    def ready_for_options(self):
        if self.band and not self.paused:                                # in the middle of a song, O pauses it first
            self.pause(True)
        return self.band is not None

    def changed(self, key):
        if key == "pace":
            self.pace(self.app.settings["pace"])
        elif key == "delay" and self.band:
            self.band.delay = self.app.settings["delay"] / 1000
        elif self.band:
            self.band.set_gain(self.app.gain("music"))
            self.effects.volume = self.app.gain("effects")

    def pace(self, speed):
        """Boxes fall faster or slower, and still arrive on time."""
        self.fall = chart.Fall(self.song, speed)
        self.bars = self.fall(np.array(self.song["bars"]))
        for part, look in zip(self.parts, self.looks):
            times, holds = np.array([b.time for b in part.boxes]), np.array([b.hold for b in part.boxes])
            look["drop"], look["end"] = (self.fall(times), self.fall(times + holds)) if part.boxes else (times, times)

    def tell(self, text):
        self.note, self.note_until = text, time.monotonic() + 1.5

    def pause(self, on):
        if self.shared and not self.shared.session.closed:               # for everybody
            if not self.over:
                self.shared.session.pause(on)
        else:
            self.hold(on)

    def hold(self, on):
        self.paused = on
        self.band.pause() if on else self.band.resume()
        self.app.capture(not on or self.captures)

    # ---------------------------------------------------------------------------- rules
    def sound(self, k, key, strength=1.0):
        count = len(self.seats)
        return self.effects.play(key, 0.0 if count == 1 else 1.6 * (k + 0.5) / count - 0.8, strength) if self.effects else None

    def catch(self, k, i, box, now):
        tally, look = self.tallies[k], self.looks[k]
        tally.caught += 1
        tally.passed += 1
        tally.got[box.track] += 1
        tally.seen[box.track] += 1
        points = self.earn(k, self.palette.tenths.get(box.track, 10) * box.units, now)
        tally.gained[box.track] += points
        tally.sources["caught"] += points
        tally.numbers.catch(box, self.seats[k], self.parts[k].columns)
        if box.half:                                         # it takes some aim
            sharp = self.earn(k, ribbons.SHARP * self.palette.tenths[box.track] * self.wall.times(k) // 10, now)
            tally.gained[box.track] += sharp
            tally.sources["half blocks"] += sharp
            if sharp:
                self.say(k, f"+{sharp:,}".replace(",", " "), box.column, self.palette.colours[box.track])
        tally.colour = look["rgb"][i]
        self.popped[k] = now
        if box.voice is None:                                # not heard yet
            box.voice = self.sound(k, Effects.key(box), box.strength)
        if box.mate:                                         # the choice is made
            other = self.parts[k].boxes.index(box.mate, max(0, i - 2), i + 3)
            box.mate.state = "gone"
            look["alpha"][other] = 0.12
        self.abilities[k].caught(box)
        self.push(k, box)
        if box.hold:
            box.state = "holding"
            look["holding"][i] = True
        else:
            self.land(k, i, box, box.units, now)
        self.bursts.append((now, k, box.x, box.w, look["rgb"][i]))

    def earn(self, k, points, now):
        """Points for a player, twice as many after a double block. Returns how many: none while the player is locked."""
        if self.wall.locked(k, now):
            return 0
        tally = self.tallies[k]
        if now < tally.until:
            tally.doubled += points
            points *= 2
        tally.score += points
        tally.parts[min(SLOTS - 1, max(0, int(now / self.song["seconds"] * SLOTS)))] += points
        return points

    def special(self, k, i, box, over, late, now):
        """A thunder, double or clock block is at the ship. It is not caught like others: it goes nowhere, it does something."""
        look = self.looks[k]
        if box.track == chart.GOLDEN:
            if over:
                points = self.earn(k, GOLDEN_WORTH * self.wall.times(k), now)
                self.tallies[k].sources["golden"] += points
                self.tallies[k].took["golden"] += 1
                if points:
                    self.say(k, f"+{points:,}".replace(",", " "), box.column, TREASURE)
                self.kick = now
                self.sound(k, ("chime", 12, 2))
                self.bursts += [(now, k, box.x, box.w * (2 + n), look["rgb"][i]) for n in range(3)]
            if over or late:
                box.state, look["alpha"][i] = "gone", 0.0 if over else 0.16
            return
        if box.track == chart.DOUBLE:
            if over:
                self.tallies[k].until = now + DOUBLED
                self.tallies[k].took["double"] += 1
                self.sound(k, ("ability",))
                self.bursts.append((now, k, box.x, box.w, look["rgb"][i]))
            if over or late:
                box.state, look["alpha"][i] = "gone", 0.0 if over else 0.16
            return
        if over and not box.held:
            box.held = 1.0
            self.bursts.append((now, k, box.x, box.w, look["rgb"][i]))
        team = box.team[:self.own]
        if all(b.held for b in team) or box.track in (chart.FAST, chart.ECHO) and box.held or now > box.time + LATE + 0.05:
            takers = [n for n, b in enumerate(team) if b.held]
            for n, b in enumerate(team):
                b.state = "gone"
                self.looks[n]["alpha"][self.parts[n].boxes.index(b)] = 0.0 if b.held else 0.16
            if self.shared:                                                    # the other PCs have a say
                self.shared.vote(box, takers)
                return
            if box.track == chart.SLOW:
                if len(takers) == len(box.team):
                    self.bend(self.plans[0], now)
                elif takers:                                                   # so that they know why nothing happens
                    for n in range(len(box.team)):
                        self.words.append((now, n, "All or nothing", QUIET, (self.parts[n].columns - 1) / 2, ROWS * 0.8))
            elif box.track in (chart.FAST, chart.ECHO):                        # one player is enough
                if takers:
                    self.bend(next(p for p in self.plans if p.block == box.time), now)
            elif takers and (self.versus or len(takers) == len(box.team)):
                self.strike(takers, box.gift, now)

    def praise(self, k, points, now):
        """A deep voice for a lot of points at once. One at a time, and not too often."""
        word = next((word for least, word in PRAISE if points >= least), None)
        if not word:
            return
        self.tallies[k].numbers.words[word] += 1
        if now - self.said >= HUSH and self.app.settings.get("voice", True):
            self.said = now
            self.sound(k, ("voice", word))
            self.words.append((now, k, word.capitalize(), GOLD, (self.parts[k].columns - 1) / 2, ROWS * 0.55))

    def follow(self, k, box, now, seconds):
        """A ribbon runs through the ship's line: points for every moment on it."""
        seat, columns = self.seats[k], self.parts[k].columns
        off = abs(seat.x - box.path.at(now))
        reach = 0.6 / columns if seat.keyboard else box.w / 2 + 0.14 * self.ship_size(self.region(k, len(self.seats))[1], columns) / self.region(k, len(self.seats))[1]
        box.on = off <= reach
        self.tallies[k].numbers.follow(box, seconds)
        if box.on:
            points = self.earn(k, ribbons.FOLLOW * seconds * self.palette.tenths[box.track] / 10 * self.wall.times(k), now)
            box.gain += points
            self.tallies[k].gained[box.track] += points
            self.tallies[k].sources["ribbons"] += points
        if self.effects:
            self.effects.soften(box.voice, 1.0 if box.on else 0.12)
        return box.on

    def bend(self, plan, now):
        """Slow motion in the hardest part, a faster stretch in a calm one, or reverb, for everybody, music and all."""
        text, colour, sound = ("Reverb", WAVES, "echo") if plan.speed == 1 else ("Slow motion", CLOCK, "slow") if plan.speed < 1 else ("Speed up", HURRY, "fast")
        pieces = self._pieces[self.plans.index(plan)] if hasattr(self, "_pieces") else None
        handed = self.slow.song(self.band.position / RATE)
        if handed > plan.start:                                                # with a longer sound delay than at the start: a bit later
            plan = plan.moved(handed + 0.1)
            pieces = plan.pieces(self.band.tracks)
        self.band.detour(plan, pieces)
        self.slow.add(plan)
        for k in range(len(self.seats)):
            self.say(k, text, colour=colour)
        self.sound((len(self.seats) - 1) / 2, (sound,))

    def say(self, k, text, lane=None, colour=WHITE):
        """A word that rises from a player's stack: over a lane, or in the middle."""
        self.words.append((self.now, k, text, colour, (self.parts[k].columns - 1) / 2 if lane is None else lane, ROWS * 0.8))

    def strike(self, takers, colour, now):
        """Thunder: two rows of its colour for whoever took it. In versus, a row of random colours for the others."""
        for k in range(self.own):
            if k in takers:
                self.wall.shower(k, colour, 2, now)
            else:
                for lane in range(self.parts[k].columns):
                    self.wall.drop(k, lane, self.luck.choice(self.palette.order), 1, now)
            self.words.append((now, k, "Thunder", self.palette.colours[colour] if k in takers else QUIET, (self.parts[k].columns - 1) / 2, ROWS * 0.8))
        self.flash = self.kick = now
        self.sound((len(self.seats) - 1) / 2, ("thunder",))

    def land(self, k, i, box, units, now):
        box.state = "caught"
        self.looks[k]["alpha"][i] = 0
        self.let_fall(k, now)                                 # the one before, if it still waits
        if self.abilities[k].carry(box, units):
            return
        self.hands[k] = Hand(box, units, float(box.column + (box.push if box.hold else 0)), now + (SLIDE if box.push and not box.hold else IN_HAND))

    def let_fall(self, k, now):
        hand, self.hands[k] = self.hands[k], None
        if hand and not self.abilities[k].place(hand, now):
            self.wall.drop(k, hand.lane, hand.track, hand.units, now)

    def arrow(self, k):
        """Which button player k holds: -1 left, 1 right, 0 none. It lasts a moment after letting go."""
        step, since = self.last[k]
        return self.seats[k].pushing or (step if 0 <= self.now - since < IN_HAND else 0)

    def lane(self, k):
        """The lane that player k is in."""
        columns = self.parts[k].columns
        return min(columns - 1, max(0, int(self.seats[k].x * columns)))

    def push(self, k, box):
        """If the player holds a button, the character's ability does something to this box."""
        step = self.arrow(k)
        return bool(step) and self.abilities[k].take(box, step)

    def late(self, k):
        """A button went down a moment after the catch: that still counts."""
        hand = self.hands[k]
        held = next((b for b in self.parts[k].boxes[self.first[k]:self.first[k] + 6] if b.state == "holding"), None)
        if held:
            if self.now - held.time < LATE + IN_HAND:
                self.push(k, held)
        elif hand and not hand.box.hold and self.push(k, hand.box):
            if self.abilities[k].carry(hand.box, hand.units):
                self.hands[k] = None
            elif hand.box.push:
                hand.lane, hand.until = hand.box.column + hand.box.push, self.now + SLIDE

    def pass_by(self, k, i, box):
        """A box reaches a player who is locked: it goes by, and it counts neither as caught nor as missed."""
        for gone in (box, box.mate):
            if gone:
                gone.state = "gone"
                self.looks[k]["alpha"][self.parts[k].boxes.index(gone, max(0, i - 2), i + 3)] = 0.16
        if box.partner:                                        # the neighbour can now take their half alone
            box.partner.partner = None

    def miss(self, k, i, box):
        tally = self.tallies[k]
        box.state = "missed"
        self.looks[k]["alpha"][i] = 0.16
        if box.track == STONE:                                # nobody has to take one
            return
        tally.passed += 1
        tally.numbers.miss(box)
        if self.boss and self.boss.miss(k):                   # it comes back grey
            self.wall.drop(k, box.column, GREY, 1, self.now)
        if box.mate:
            box.mate.state = "gone"
            self.looks[k]["alpha"][self.parts[k].boxes.index(box.mate, max(0, i - 2), i + 3)] = 0.16
        for missed in (box, box.mate):
            if missed:
                tally.seen[missed.track] += 1

    def advance(self, now, seconds):
        width = self.region(0, len(self.seats))[1]
        early = min(0.16, max(0.0, self.band.latency + self.band.delay)) * self.slow.rate(now) if self.effects else 0.0
        for k, seat in enumerate(self.seats[:self.own]):
            boxes, look = self.parts[k].boxes, self.looks[k]
            reach = 0.35 * self.ship_size(width, self.parts[k].columns) / width
            i = self.first[k]
            while i < len(boxes) and boxes[i].time <= now + max(EARLY, early):
                box = boxes[i]
                aim = box.path.at(now) if box.path else box.x
                over = abs(seat.x - aim) <= (0.5 / self.parts[k].columns if box.path and seat.keyboard else box.w / 2 + (0 if seat.keyboard else reach * (0.4 if box.track == chart.GOLDEN or box.half or box.path else 1)))
                if self.potato and box is self.potato.box:
                    if box.time <= now + EARLY:
                        self.potato.arrive(over, now > box.time + LATE, now)
                elif box.state == "coming" and box.track in chart.SPECIAL:
                    if box.time <= now + EARLY:
                        self.special(k, i, box, over, now > box.time + LATE, now)
                elif box.state == "coming" and self.wall.locked(k, now):
                    if box.time <= now + EARLY:
                        self.pass_by(k, i, box)
                elif box.state == "coming":
                    late = now > box.time + (box.hold / 2 if box.path else LATE)          # half of a ribbon is better than none
                    if over and box.voice is None and not box.partner and not (box.mate and box.mate.voice is not None):
                        # Sound takes a moment to come out, so it starts as soon as the ship waits in the right place
                        box.voice = self.sound(k, Effects.key(box), box.strength)
                    if box.time > now + EARLY:
                        pass
                    elif box.partner is not None:                     # a white box on a border needs both neighbours
                        box.held = 1.0 if over else box.held
                        if box.held and box.partner.held:
                            self.catch(k, i, box, now)
                        elif late and now > box.time + LATE + 0.05:
                            self.miss(k, i, box)
                    elif over:
                        self.catch(k, i, box, now)
                    elif late:
                        self.miss(k, i, box)
                elif box.state == "holding" and box.path:
                    on = self.follow(k, box, now, seconds * self.slow.rate(now))
                    look["holding"][i] = on
                    box.held += seconds * self.slow.rate(now) * on
                    if now >= box.time + box.hold:
                        box.on = False
                        if self.effects:
                            self.effects.hush(box.voice)
                        if box.gain >= 1:
                            self.say(k, f"+{int(box.gain):,}".replace(",", " "), box.column, self.palette.colours[box.track])
                        self.land(k, i, box, min(3, max(1, round(3.4 * box.held / box.hold))), now)
                elif box.state == "holding":
                    look["holding"][i] = over
                    box.held, box.away = box.held + (seconds * self.slow.rate(now) if over else 0), 0.0 if over else box.away + seconds
                    if now >= box.time + box.hold:
                        whole = box.held > 0.75 * box.hold
                        self.land(k, i, box, box.units if whole else max(1, round(box.units * box.held / box.hold)), now)
                    elif box.away > 0.12:                             # left too soon: only what was held counts
                        if self.effects:
                            self.effects.hush(box.voice)
                        self.land(k, i, box, max(1, round(box.units * box.held / box.hold)), now)
                i += 1
            while self.first[k] < len(boxes) and boxes[self.first[k]].state in ("caught", "missed", "gone"):
                self.first[k] += 1
            hand = self.hands[k]
            if hand:
                hand.x += (hand.lane - hand.x) * min(1.0, 28 * seconds)
                if now >= hand.until:
                    self.let_fall(k, now)
        if self.potato:
            self.potato.tick(now)
        lead = max(range(len(self.seats)), key=lambda k: self.tallies[k].score) if self.versus and len(self.seats) > 1 else None
        if lead is not None and self.tallies[lead].score > 0:
            if self.ahead not in (None, lead):
                self.tallies[lead].numbers.overtook += 1
            self.ahead = lead
        for k, seat in enumerate(self.seats[:self.own]):
            if 0 < now < self.song["seconds"]:
                self.tallies[k].numbers.moment(seconds * self.slow.rate(now), seat.x * self.parts[k].columns, self.wall.times(k),
                                               sum(b.units for pile in self.wall.piles(k) for b in pile) / (ROWS * self.parts[k].columns), lead == k)
        if self.boss and now > 0 and self.boss.tick(seconds, any(a <= now < b for a, b in self.choruses)):
            for k in range(self.own):
                self.wall.drop(k, self.lane(k), GREY, 1, now)
            self.flash = self.kick = now
            self.sound((len(self.seats) - 1) / 2, ("crash",))
        self.settle(self.wall.tick(now, seconds), now)

    def settle(self, events, now):
        """Groups that cleared, perhaps of several players together, and lanes that were lost."""
        at_once = collections.Counter()
        for event in events:
            if event[0] == "flag":
                _, k, lane, cells = event
                self.tallies[k].flags += 1
                self.memes.append((now, k, lane))
                self.kick = now
                self.sound(k, ("chime", 14, 4))
            elif event[0] == "clear":
                _, track, units, cascade, shares, cells = event
                flag = len({c[0] for c in cells} - {chart.WHITE, GREY}) > 1          # several colours in one group
                if units >= BIG:
                    self.kick = now
                for k, (own, points) in shares.items():
                    tally, mine = self.tallies[k], [c for c in cells if c[2] == k]
                    points = self.earn(k, points, now)
                    at_once[k] += points
                    tally.gained[track] += points
                    tally.sources["flags" if flag else "cleared"] += points
                    tally.numbers.clear(own, points, cascade)
                    tally.cleared += own
                    tally.largest = max(tally.largest, units)
                    tally.joined += len(shares) > 1
                    if flag:
                        tally.units.update({c[0]: 0 for c in mine if c[0] != GREY})           # more than one colour: no monochrome
                        for c in mine:
                            tally.units[c[0]] += c[1] * (c[0] != GREY)
                    else:
                        tally.units[track] += own
                    tally.giant, tally.chain = max(tally.giant, own), max(tally.chain, cascade)
                    if now >= self.end - badges.LAST:
                        tally.encore = max(tally.encore, own)
                    if points:
                        self.words.append((now, k, f"+{points:,}".replace(",", " "), self.palette.colours[track], np.mean([c[3] for c in mine]), np.mean([c[4] + c[1] / 2 for c in mine])))
                if self.boss and self.shared:
                    self.shared.tell({"k": "h", "n": units})
                if self.boss and self.boss.hit(units, now):
                    self.beaten(now)
                self.sound(sum(shares) / len(shares), ("chime", min(units, 14), min(cascade, 4)))
            elif event[0] == "sunk":
                _, k, lane, units = event
                points = self.earn(k, STONE_WORTH * self.wall.times(k), now)
                self.tallies[k].sources["stone"] += points
                if points:
                    self.words.append((now, k, f"+{points:,}".replace(",", " "), WHITE, lane, 0.5))
                cells = [(STONE, units, k, lane, 0)]
                self.sound(k, ("chime", 6, 0))
            else:
                what, k, lane, cells = event
                self.tallies[k].lost += 1
                self.words.append((now, k, "Lane lost", ALARM, lane, ROWS / 2))
                self.sound(k, ("crash",))
            self.shards += [(now, *cell) for cell in cells]
        for k, points in at_once.items():
            self.praise(k, points, now)

    def beaten(self, now):
        """The song is beaten: all its grey blocks go."""
        for k, tally in enumerate(self.tallies):
            tally.victory = True
            self.words.append((now, k, "The song is beaten", GOLD, (self.parts[k].columns - 1) / 2, ROWS - 1))
        self.shards += [(now, *cell) for cell in self.wall.sweep(now)]
        self.flash = self.kick = now

    def finish(self):
        for k in range(self.own):
            self.let_fall(k, self.now)
        self.settle(self.wall.finish(self.now), self.now)
        for k, tally in enumerate(self.tallies[:self.own]):
            piles = self.wall.piles(k)
            tally.lanes, tally.empty = len(piles), sum(1 for pile in piles if not pile)
            tally.score += 1000 * tally.empty * self.wall.times(k)
            tally.numbers.before = tally.score
            badges.award(tally)
        game = record(self, VERSION)
        if self.shared:                                                  # the history waits for the other PCs
            self.over = True
            self.shared.end(game)
        else:
            self.keep(game, self.seats, self.tallies)

    def keep(self, game, seats, tallies):
        """The song is over for everybody: into the history and the high scores, and on to the results."""
        mode = ("Hot potato" if self.potato else "Versus" if self.versus else self.style) + (" iron" if self.iron else "")
        runs = [self.app.scores.add(self.entry.folder.name, s.called(k), CHARACTERS[s.character].name, s.level, self.parts[0].columns, t.score, t.parts, mode)
                for k, (s, t) in enumerate(zip(seats, tallies))]
        self.app.history.add(game)
        cards = [s["card"] for pc in self.shared.session.pcs.values() for s in pc.seats] if self.shared else []
        profile.keep(match(game), cards)
        for seat in self.app.crew.seats:                                 # the ELO may be another one now
            seat._card = None
        self.app.go(Results(self.app, self.entry, seats, tallies, self.versus, self.style, runs, game))

    def together(self):
        """Everybody's results are here: (seats, tallies), in the order of the history. Those of other PCs are made from what they sent."""
        seats, tallies, own, me = [], [], 0, self.shared.session.me
        for p in self.shared.final["players"]:
            if p["pc"] == me:
                seats.append(self.seats[own])
                tallies.append(self.tallies[own])
                own += 1
                continue
            seat, t = Seat(False, None), Tally(tuple(p["colours"]))
            seat.name, seat.level, seat.bundle, t.level = p["name"], p["level"], tuple(p["colours"]), p["level"]
            seat.character = t.character = next(n for n, c in enumerate(CHARACTERS) if c.name == p["character"])
            for what in ("score", "caught", "passed", "cleared", "largest", "joined", "lost", "empty"):
                setattr(t, what, p[what])
            t.gained.update(p["gained"])
            t.parts[:], t.badges = p["parts"], [b for b in badges.BADGES if b.name in p["badges"]]
            t.victory = bool(self.boss and self.boss.beaten)
            seats.append(seat)
            tallies.append(t)
        return seats, tallies

    # ---------------------------------------------------------------------------- drawing
    def draw(self, seconds):
        c, u, app = self.c, self.c.u, self.app
        app.crew.tick(seconds)
        if self.band is None and self._prepared is None and hasattr(self, "_tracks"):
            band = Band(self._tracks, lead=LEAD_IN, delay=app.settings.get("delay", 0) / 1000, gain=app.gain("music"))
            effects = Effects(band, app.gain("effects"))
            effects.prepare({Effects.key(b) for p in self.parts[:self.own] for b in p.boxes} | {("crash",), ("push",), ("ability",), ("thunder",), ("stomp",), ("slow",), ("fast",), ("echo",), ("toss",), ("tick",), ("boom",), ("chime", 12, 2), ("chime", 14, 4), *(("voice", word) for _, word in PRAISE)})
            self._prepared = band, effects
        if self.shared:
            self.shared.loaded = self._prepared is not None or self.band is not None
            if self.over:
                self.shared.gather()
                if self.shared.final:
                    self.shared.session.finished()
                    self.keep(self.shared.final, *self.together())
                    return
            if self.paused and self.shared.resume is not None and self.shared.session.now() >= self.shared.resume:
                self.shared.resume = None
                self.hold(False)
        due = self.shared.due if self.shared else 0.0                    # on several PCs the host says when it begins
        if self.band is None and self._prepared and due is not None and due >= 0:
            (self.band, self.effects), self._prepared = self._prepared, None
            if self.shared:
                self.band.wait(max(1.5, LEAD_IN - due))
                self.shared.waiting = False
            self.band.start()
        if self.band and not self.paused and not self.over:
            # Just before a block that changes the speed, little sound may be handed over
            waits = any(p.start is not None and p not in self.slow.bends and p.block - 1 < self.now < (p.start - 0.1 if self.shared else p.block + 0.2) for p in self.plans)
            self.band.ahead = Band.CLOSE if waits else Band.AHEAD
            self.band.feed()
            self.now = self.slow.song(self.band.now())
            self.advance(self.now, seconds)
            if self.shared:
                if not self.shared.set and self.now > 0.6 - LEAD_IN:     # sound cards start at different speeds: once more by the host's clock
                    self.shared.set = True
                    self.band.nudge(min(0.5, max(-0.5, self.now - (self.shared.due - LEAD_IN))))
                self.shared.tick(self.now, seconds)
            self.effects.tick(seconds, self.loud.at(self.now) if self.loud else 1.0)
            if self.now > self.song["seconds"] + 0.8:
                self.finish()
                return
        now, count = self.now, len(self.seats)
        self.place(self.seats, [p.columns for p in self.parts])
        gone = float(self.fall(now))
        cell = 34 * u
        floor = c.h - 74 * u                                             # what the stacks stand on
        line, top = floor - ROWS * cell - 78 * u, (176 if self.boss else 112) * u                # where the ships' noses are, and where the maps end
        field = line - top
        self.back.draw(c, look_of(app.settings, "background"), now, gone, any(a <= now < b for a, b in self.choruses))
        if look_of(app.settings, "reflections"):
            self._mirror(floor, cell, count)
        if not self.paused and not app.panel:
            c.zoom = 1 + looks.ZOOM * look_of(app.settings, "zoom") * self.drums.zoom(now, self.kick)
        near = self.bars[(self.bars > gone) & (self.bars < gone + 1.05)]
        start, width = self.region(0, count)
        if len(near):
            c.boxes(start, line - (near - gone) * field, width * count, max(1, 1.5 * u), RULE)
        self._catch_line(now, line, size=5 * u, count=count)
        self.borders(count, 0, floor - ROWS * cell)                      # the stacks below are one wall
        self.borders(count, floor, c.h)
        for k in range(1, count):                                        # thinner there, because blocks match across it
            c.boxes(self.region(k, count)[0] - u, floor - ROWS * cell, 2 * u, ROWS * cell, BORDER, 0.6)
        for k in range(count):
            self._stack(k, now, floor, cell, count)
        self._bridges(now, floor, cell, count)
        self._flags(now, line, floor, cell, count)                       # behind the blocks that fall
        for k, seat in enumerate(self.seats):
            self._region(k, seat, now, gone, line, field, floor, count)
        if self.potato:
            self.potato.draw(c, now, gone, line, field, top, count)
        self._bursts(now, line, floor, cell, count)
        looks.shade_edges(c, self.slow.weight(now), top, floor)
        looks.speed_lines(c, self.slow.weight(now, False), now, top, line, HURRY)
        c.boxes(0, 0, c.w, top, BLACK)
        c.boxes(0, top - u, c.w, 2 * u, RULE)
        self.borders(count, 0, 112 * u)
        for k in range(count):
            self._map(k, now, 112 * u, count)
        if self.boss:
            self._boss(now, 112 * u, top)
        if 0 <= now - self.flash < 0.25:                                 # thunder, or the song strikes
            c.boxes(0, top, c.w, c.h - top, WHITE, 0.16 * (1 - (now - self.flash) / 0.25))
        if self.band is None:
            c.text(self.problem or ("Waiting for the others" if self._prepared else "Getting the song ready"), c.w / 2, c.h * 0.3, 28 * u, TEXT, "centre", width=c.w * 0.9)
            if not self.problem:
                c.boxes(c.w * 0.35, c.h * 0.3 + 60 * u, c.w * 0.3, 6 * u, RULE)
                c.boxes(c.w * 0.35, c.h * 0.3 + 60 * u, c.w * 0.3 * self.share, 6 * u, TEXT)
        elif self.paused:
            c.boxes(0, 0, c.w, c.h, BLACK, 0.72)
            c.text("Paused", c.w / 2, c.h * 0.4, 60 * u, TEXT, "centre", glow=0.8)
            if self.shared and self.shared.by:
                c.text(f"by {self.shared.by}", c.w / 2, c.h * 0.4 + 70 * u, 18 * u, TEXT, "centre")
            c.text("Enter: go on    O: options    Esc: " + ("stop the song for everybody" if self.shared and self.shared.session.host else "leave the song" if self.shared else "back to the songs"), c.w / 2, c.h * 0.4 + 104 * u, 18 * u, QUIET, "centre")
            if sdl.pads:
                c.text("Gamepad    A: go on    Y: options    View: back to the songs", c.w / 2, c.h * 0.4 + 140 * u, 18 * u, QUIET, "centre")
            absent = " and ".join(s.called(k) for k, s in enumerate(self.seats) if s.absent)
            if absent:
                c.text(f"The gamepad of {absent} is gone. Connect it, or another one, and press a button on it", c.w / 2, c.h * 0.4 - 60 * u, 20 * u, GOLD, "centre")
        if self.over:
            c.boxes(0, 0, c.w, c.h, BLACK, 0.6)
            c.text("Waiting for the others to finish", c.w / 2, c.h * 0.45, 28 * u, TEXT, "centre")
        if self.note and time.monotonic() < self.note_until:
            c.text(self.note, c.w / 2, top + 24 * u, 18 * u, TEXT, "centre")

    def _flags(self, now, line, floor, cell, count):
        """Somebody made the flag: it waves over their region for a moment."""
        c, u = self.c, self.c.u
        self.memes = [m for m in self.memes if now - m[0] < 2.6]
        for t, k, lane in self.memes[-count:]:
            x, width = self.region(k, count)
            age, stripes = now - t, badges.SCALE[::-1]
            alpha = min(1.0, age / 0.12, (2.6 - age) / 0.5)
            wide, high = min(0.62 * width, 420 * u), min(0.26 * width, 176 * u)
            left, top = x + (width - wide) / 2, line - 330 * u - high / 2
            across = np.linspace(0, 1, 33)
            wave = 9 * u * np.sin(9 * across - 7 * now) * (0.25 + 0.75 * across)
            c.halo(left, top, wide, high, (255, 255, 255), 0.22 * alpha, 60 * u)
            for n, colour in enumerate(stripes):
                y = top + high * n / len(stripes) + wave
                px, tall = left + wide * across, high / len(stripes) + 1
                c.quads(np.stack([np.stack([px[:-1], y[:-1]], 1), np.stack([px[:-1], y[:-1] + tall], 1), np.stack([px[1:], y[1:]], 1), np.stack([px[1:], y[1:] + tall], 1)], 1), colour, 0.6 * alpha)
            c.lines([(left - 5 * u, top - 14 * u, left - 5 * u, top + high + 70 * u)], 5 * u, WHITE, alpha, 0.4)
            c.text("why r u gay?", x + width / 2, top - 62 * u, min(34 * u, 0.09 * width), WHITE, "centre", round(alpha, 2), glow=0.7, width=0.94 * width, squeeze=0.4)
            c.text("You made the gay flag", x + width / 2, top + high + 24 * u, min(17 * u, 0.05 * width), TEXT, "centre", round(alpha, 2), width=0.94 * width, squeeze=0.4)

    def _catch_line(self, now, line, size, count):
        """Where blocks are caught: a bright line, brighter where a ship is, and it flashes at every catch. What falls below
        it is gone, so it is darker there."""
        c, u = self.c, self.c.u
        for k, seat in enumerate(self.seats):
            x, width = self.region(k, count)
            c.fade(x, line, width, 46 * u, np.array(LINE, np.float32), 0.20, 0.0)
            c.boxes(x, line - size / 2, width, size, LINE, 0.62)
            half = self.ship_size(width, self.parts[k].columns) * 1.5
            left, right = max(x, x + seat.x * width - half), min(x + width, x + seat.x * width + half)
            c.halo(np.array([left]), np.array([line - size / 2]), right - left, np.array([size]), np.array([LINE], np.float32), 0.5, 16 * u)
            c.boxes(left, line - size / 2, right - left, size, WHITE)
            flash = 1 - (now - self.popped[k]) / 0.16
            if 0 < flash <= 1:
                c.boxes(x, line - size, width, 2 * size, WHITE, 0.7 * flash)

    def _bars(self, k, now, x, width, low, high):
        """How many points each part of the song has brought, under the climb. The tallest bar of all players fills the
        height, and the others are drawn by the square root, or one large group would flatten all the rest. Gold: nobody made more there. The mark is what the phantom made."""
        c, u = self.c, self.c.u
        everyone = np.array([t.parts for t in self.tallies])
        most, here = max(1.0, everyone.max()), int(np.clip(now / self.song["seconds"] * SLOTS, 0, SLOTS - 1))
        mine, step = everyone[k], width / SLOTS
        left, tall = x + (np.arange(SLOTS) + 0.12) * step, np.sqrt(mine / most) * (low - high)
        won = (mine > 0) & (mine >= everyone.max(0)) & (len(self.seats) > 1)
        for best, colour in ((False, (58, 82, 124)), (True, (176, 142, 44))):
            some = (mine > 0) & (won == best)
            if some.any():
                c.boxes(left[some], low - tall[some], 0.76 * step, tall[some], colour, 0.85)
        phantom = self.phantoms[k]
        if phantom and now > 0:
            then = np.array(phantom["parts"], float)
            at = np.arange(here + 1)
            c.boxes(left[at] - 0.06 * step, low - np.sqrt(np.minimum(then[at] / most, 1.0)) * (low - high) - u, 0.88 * step, 2 * u, PHANTOM, 0.9)
            share = now / self.song["seconds"] * SLOTS - here
            ahead = int(mine.sum() - then[:here].sum() - then[here] * min(1.0, share))
            c.text(f"{phantom['name']} {'+' if ahead >= 0 else '-'}{abs(ahead):,}".replace(",", " "), x, 8 * u, 11.5 * u, (120, 230, 150) if ahead >= 0 else (255, 130, 120), width=0.6 * width)

    def _map(self, k, now, top, count):
        """The whole song as a climb: steep where it is hard, flat where it rests. The ship shows how far it is."""
        c, u = self.c, self.c.u
        x, width = self.region(k, count)
        times, heights = self.maps[k]
        left, wide, low, high = x + 0.05 * width, 0.9 * width, top - 16 * u, 22 * u
        self._bars(k, now, left, wide, low, high + 4 * u)
        px, py = left + times / times[-1] * wide, low - heights * (low - high)
        here = min(max(now, 0.0), times[-1])
        at, tall = left + here / times[-1] * wide, low - np.interp(here, times, heights) * (low - high)
        for done, colour in ((False, (92, 106, 128)), (True, TEXT)):
            keep = px < at if done else px > at
            ex, ey = (np.append(px[keep], at), np.append(py[keep], tall)) if done else (np.append(at, px[keep]), np.append(tall, py[keep]))
            if len(ex) > 1:
                c.lines(np.stack([ex[:-1], ey[:-1], ex[1:], ey[1:]], 1), (2.4 if done else 1.8) * u, colour, glow=0.3 if done else 0.0)
        size = min(11 * u, 0.05 * width)
        CHARACTERS[self.seats[k].character].draw(c, at, tall, size, self.tallies[k].colour, 1.0, 0.6)

    def _mirror(self, floor, cell, count):
        """The stacks reflected in the floor."""
        u, found = self.c.u, []
        for k in range(count):
            x, width = self.region(k, count)
            piles = self.wall.piles(k)
            lane, gap = width / len(piles), max(1.0, 1.5 * u)
            for n, pile in enumerate(piles):
                for b in pile:
                    found.append((x + (n + b.x) * lane + 3 * gap, lane - 6 * gap, b.y * cell + 2 * u + gap, (b.y + b.units) * cell, self.palette.stones[b.track]))
        looks.reflect(self.c, found, floor, 70 * u)

    def _white(self, x, y, w, h, now, lift=0.0, alpha=1.0):
        """A white block, in the colours of the rainbow."""
        self.c.rainbow(x, y, w, h, now * 0.35, lift, alpha)

    def _stack(self, k, now, floor, cell, count):
        """The blocks a player has caught, right under the lanes they fell in."""
        c, u, piles = self.c, self.c.u, self.wall.piles(k)
        x, width = self.region(k, count)
        lane, gap = width / len(piles), max(1.0, 1.5 * u)
        ceiling = floor - ROWS * cell
        self.lanes(x, width, len(piles), 0, floor)
        c.boxes(x, floor, width, 2 * u, FAINT)
        c.boxes(x, ceiling, width, 1, RULE)
        rows = [(x + (n + b.x) * lane, b) for n, pile in enumerate(piles) for b in pile]
        if rows:
            left, y, high = (np.array(v, np.float32) for v in ([r[0] for r in rows], [r[1].y for r in rows], [r[1].units for r in rows]))
            at, tall = floor - (y + high) * cell + gap, high * cell - 2 * gap
            stones, bloom = self._stones([b for _, b in rows], now), look_of(self.app.settings, "bloom")
            if bloom:
                c.halo(left + 3 * gap, at, lane - 6 * gap, tall, stones, 0.3 * bloom, 14 * u)
            half = np.array([0.2 * lane * b.half for _, b in rows], np.float32)        # half a block is narrower
            c.boxes(left + 3 * gap + half, at, lane - 6 * gap - 2 * half, tall, stones)
            white = np.array([b.track == chart.WHITE for _, b in rows])
            if white.any() and look_of(self.app.settings, "rainbow"):
                self._white(left[white] + 3 * gap, at[white], lane - 6 * gap, tall[white], now,
                            [0.65 * (0.5 + 0.5 * np.sin(now * 16)) if b.lit else 0.0 for _, b in rows if b.track == chart.WHITE])
            self._arrows([(left[n] + lane / 2, at[n] + tall[n] / 2) for n, (_, b) in enumerate(rows) if b.track == STONE], min(0.3 * lane, 0.3 * cell))
        # The block in the player's hands, and where it is going to land
        hand, shown = self.hands[k], None
        if hand:
            shown = hand.box, hand.lane, hand.units, hand.track
            c.boxes(x + hand.x * lane + 3 * gap, ceiling - hand.units * cell * 0.45, lane - 6 * gap, hand.units * cell * 0.45, self.palette.stones[hand.track])
            if hand.track == chart.WHITE and look_of(self.app.settings, "rainbow"):
                self._white(x + hand.x * lane + 3 * gap, ceiling - hand.units * cell * 0.45, lane - 6 * gap, hand.units * cell * 0.45, now)
        else:
            box = next((b for b in self.parts[k].boxes[self.first[k]:self.first[k] + 6] if b.state == "holding"), None)
            if box:
                shown = box, box.column + box.push, box.units, box.track
        for n, units in self.abilities[k].landing(*shown[:3]) if shown else ():
            track = shown[3]
            low = floor - self.wall.height(k, n) * cell - 2 * gap
            high, a, b = max(ceiling, low - units * cell + 4 * gap), x + n * lane + 5 * gap, x + (n + 1) * lane - 5 * gap
            c.lines([(a, low, b, low), (b, low, b, high), (b, high, a, high), (a, high, a, low)], 1.6 * u, self.palette.stones[track], 0.75)
        for n in range(len(piles)):
            if self.wall.height(k, n) >= ROWS - 2:                              # nearly full
                c.boxes(x + n * lane, ceiling - 1.5 * u, lane, 3 * u, ALARM, 0.5 + 0.5 * np.sin(now * 12) ** 2)
        left = self.wall.locked(k, now)
        if left:                                                                # iron mode: the stack is shut for a while
            c.boxes(x, ceiling, width, floor - ceiling, BLACK, 0.72)
            middle, half = x + width / 2, ceiling + (floor - ceiling) / 2
            c.text("Locked", middle, half - 46 * u, min(34 * u, width * 0.13), ALARM, "centre", glow=0.6)
            c.text(int(np.ceil(left)), middle, half, min(54 * u, width * 0.2), TEXT, "centre", glow=0.4)
            c.boxes(x + 0.15 * width, half + 72 * u, 0.7 * width * left / LOCK, 7 * u, ALARM)
            c.lines([(x + u, ceiling, x + width - u, ceiling), (x + width - u, ceiling, x + width - u, floor),
                     (x + u, floor, x + u, ceiling)], 3 * u, ALARM, 0.8)

    def _arrows(self, places, size):
        """A stone carries an arrow: it has to get to the bottom."""
        self.c.lines([s for x, y in places for s in ((x - size, y - size / 2, x, y + size / 2), (x, y + size / 2, x + size, y - size / 2))], 0.36 * size, BLACK)

    def _stones(self, blocks, now):
        """The colours of these blocks. Those in a finished group pulse."""
        lit = np.array([b.lit for b in blocks], np.float32)[:, None] * 0.65 * (0.5 + 0.5 * np.sin(now * 16))
        return np.array([self.palette.stones[b.track] for b in blocks], np.float32) * (1 - lit) + 255 * lit

    def _bridges(self, now, floor, cell, count):
        """Blocks of two neighbours that match across the border grow together."""
        found, gap = [], max(1.0, 1.5 * self.c.u)
        for k in range(self.own - 1):
            x = self.region(k + 1, count)[0]
            for a in self.wall.piles(k)[-1]:
                for b in self.wall.piles(k + 1)[0]:
                    low, high = max(a.row, b.row), min(a.row + a.units, b.row + b.units)
                    same = not {GREY, STONE} & {a.track, b.track} and (a.track == b.track or chart.WHITE in (a.track, b.track))
                    if low < high and same and a.y == a.row and b.y == b.row and not a.x and not b.x:
                        found.append((x, low, high, b if a.track == chart.WHITE else a))
        if found:
            x, low, high = (np.array(v, np.float32) for v in zip(*(f[:3] for f in found)))
            self.c.boxes(x - 3 * gap, floor - high * cell + gap, 6 * gap, (high - low) * cell - 2 * gap, self._stones([f[3] for f in found], now))
            white = np.array([f[3].track == chart.WHITE for f in found])
            if white.any() and look_of(self.app.settings, "rainbow"):
                self._white(x[white] - 3 * gap, floor - high[white] * cell + gap, 6 * gap, (high - low)[white] * cell - 2 * gap, now)

    def _region(self, k, seat, now, gone, line, field, floor, count):
        c, u = self.c, self.c.u
        x, width = self.region(k, count)
        part, look, tally = self.parts[k], self.looks[k], self.tallies[k]
        size = self.ship_size(width, part.columns)
        # Boxes: only those on screen
        a = np.searchsorted(look["drop"], gone - 1.6)
        b = np.searchsorted(look["drop"], gone + 1.05)
        if b > a:
            thick = 20 * u
            low = line - (look["drop"][a:b] - gone) * field
            high = line - (look["end"][a:b] - gone) * field - thick
            low = np.where(look["holding"][a:b], np.minimum(low, line), low)
            w = look["w"][a:b] * width
            alpha = look["alpha"][a:b] * np.clip(1 - (low - line - 6 * u) / (60 * u), 0, 1)     # missed ones fade before the stack
            seen = (alpha > 0) & (high < c.h) & (low > high + 1) & look["plain"][a:b]
            if seen.any():
                left = x + look["x"][a:b] * width - w / 2
                bloom = look_of(self.app.settings, "bloom")
                if bloom:
                    c.halo(left[seen], high[seen], w[seen], (low - high)[seen], look["rgb"][a:b][seen], 0.55 * bloom * alpha[seen], 18 * u)
                echo = self.slow.echo(now)
                for n in (3, 2, 1) if echo > 0.01 else ():               # reverb: every block leaves echoes behind
                    c.boxes(left[seen], high[seen] - 26 * u * n, w[seen], thick, look["rgb"][a:b][seen], alpha[seen] * echo * 0.42 / n)
                c.boxes(left[seen], high[seen], w[seen], (low - high)[seen], look["rgb"][a:b][seen], alpha[seen])
                white = seen & look["white"][a:b]
                if white.any() and look_of(self.app.settings, "rainbow"):
                    self._white(left[white], high[white], w[white], (low - high)[white], now, 0.0, alpha[white])
                units = look["units"][a:b]                               # cuts show how many units a long one is worth
                for n in (1, 2):
                    cut = seen & (units > n)
                    if cut.any():
                        whole = (look["end"][a:b] - look["drop"][a:b]) * field + thick
                        at = high + whole * n / units
                        cut &= at < low - 2
                        c.boxes(left[cut], at[cut] - 1.5 * u, w[cut], 3 * u, BLACK)
        for i in range(self.first[k], min(b, len(part.boxes))):
            if part.boxes[i].path:
                ribbons.draw(c, self, part.boxes[i], float(look["alpha"][i]), x, width, line, field, gone, now, look["rgb"][i])
        lean = seat.lean + (0.5 * np.sin(now * 22) if self.abilities[k].wobbles else 0.0)
        grown = size
        pop = (now - self.popped[k]) / looks.POP
        if 0 <= pop < 1 and look_of(self.app.settings, "catch"):
            grown = size * (1 + 0.3 * float(np.sin(np.pi * pop)))
        ship, colour, glow = CHARACTERS[seat.character].lines(x + seat.x * width, line + grown, grown, lean), tally.colour, 2.0 * look_of(self.app.settings, "bloom")
        kept = self.abilities[k].kept
        if kept:                                                         # Bigote wears the colour of the block he saves, and pulsates
            beat = 0.5 + 0.5 * np.sin(now * 7)
            colour, glow = np.array(self.palette.colours[kept[0]], np.float32), 0.2 + 0.7 * beat
            wide, high = 0.9 * grown, 1.2 * grown
            c.halo(x + seat.x * width - wide / 2, line + grown - high / 2, wide, high, colour, 0.05 + 0.4 * beat, 1.5 * grown)
        c.lines(ship, 2.6 * u, colour, glow=glow)
        for box in part.boxes[self.first[k]:self.first[k] + 40]:
            if box.track in chart.SPECIAL and box.state == "coming" and float(self.fall(box.time)) < gone + 1.05:
                self._special(x + box.x * width, box.w * width, line - (float(self.fall(box.time)) - gone) * field, box, now)
            if box.track == STONE and box.state == "coming" and float(self.fall(box.time)) < gone + 1.05:
                self._arrows([(x + box.x * width, line - (float(self.fall(box.time)) - gone) * field - 10 * u)], 10 * u)
        if k < self.own:
            self._ability(k, x, width, seat.x * width, line, size)
        left = (tally.until - now) / DOUBLED
        if left > 0:                                                     # double points: the bar runs empty
            y = floor - ROWS * 34 * u
            c.boxes(x + 0.05 * width, y - 4 * u, 0.9 * width, 8 * u, RULE)
            c.boxes(x + 0.05 * width, y - 4 * u, 0.9 * width * min(1, left), 8 * u, TWICE)
            c.text("Points ×2", x + 0.05 * width, y - 24 * u, min(13 * u, width * 0.06), TWICE, glow=0.4)
        middle, foot = x + width / 2, floor + 20 * u
        chip, small = min(12 * u, width * 0.04), min(16 * u, width * 0.08)
        wide = c.text(seat.called(k), x + 0.04 * width, foot, small, TEXT, width=0.26 * width, squeeze=0.7)
        c.boxes(x + 0.04 * width + wide + (np.arange(len(seat.bundle)) * 1.5 + 0.8) * chip, foot + (small - chip) / 2, chip, chip,
                np.array([self.palette.colours[t] for t in seat.bundle]))
        c.text(f"{int(tally.score):,}".replace(",", " "), x + 0.96 * width, foot - 3 * u, min(22 * u, width * 0.1), TEXT, "right")
        times = self.wall.times(k)
        if times > 1:
            c.text(f"×{times}", middle, foot - 3 * u, min(22 * u, width * 0.1), TEXT, "centre", glow=0.3 * (times - 1))
        i = self.first[k]
        following = part.boxes[i].time if i < len(part.boxes) else None
        if self.shared and k in self.shared.left:
            c.text("Left the game", middle, line - 130 * u, min(18 * u, width * 0.08), ALARM, "centre", width=width * 0.9)
        elif following is not None and following - now > 4.5 and now > -1:
            c.text(f"Rest {following - now:.0f}", middle, line - 130 * u, min(18 * u, width * 0.08), QUIET, "centre", width=width * 0.9)

    def _special(self, x, wide, y, box, now):
        """What makes a special block easy to tell apart: a lightning, a 2, or a clock."""
        c, u = self.c, self.c.u
        if box.track == chart.GOLDEN:                                    # narrow, and it glitters
            beat, high = 0.5 + 0.5 * np.sin(now * 11), 34 * u
            left, top = x - wide / 2, y - 10 * u - high / 2
            c.halo(left, top, wide, high, TREASURE, 0.6 + 0.4 * beat, 34 * u)
            c.boxes(left, top, wide, high, TREASURE)
            c.boxes(left + 0.2 * wide, top + 0.12 * high, 0.22 * wide, 0.76 * high, (255, 244, 200), 0.6 + 0.4 * beat)
            far = (26 + 6 * beat) * u + wide / 2
            middle = y - 10 * u
            c.lines([(x - far, middle, x - far + 12 * u, middle), (x + far - 12 * u, middle, x + far, middle), (x, middle - 34 * u, x, middle - 24 * u), (x, middle + 24 * u, x, middle + 34 * u)], 2 * u, TREASURE, glow=0.6)
            return
        if box.track == chart.ECHO:                                      # waves that spread from a point
            beat, middle, high = 0.5 + 0.5 * np.sin(now * 7), y - 10 * u, 46 * u
            left, top = x - wide / 2, middle - high / 2
            c.halo(left, top, wide, high, WAVES, 0.35 + 0.35 * beat, 46 * u)
            c.boxes(left, top, wide, high, (26, 42, 14))
            c.lines([(left, top, left + wide, top), (left + wide, top, left + wide, top + high), (left + wide, top + high, left, top + high), (left, top + high, left, top)], 4 * u, WAVES, glow=0.6)
            bend, room = np.linspace(-0.8, 0.8, 9), min(1.0, 0.4 * wide / (48 * u))
            c.lines([(x, middle - 5 * u, x, middle + 5 * u)], 8 * u, WHITE)
            for n in range(3):
                r, bright = (15 + 13 * n) * u * room, 1 - 0.8 * ((n / 3 - now * 1.4) % 1)
                for side in (-1, 1):
                    arc = np.stack([x + side * r * np.cos(bend), middle + min(r, 21 * u) * np.sin(bend)], 1)
                    c.lines(np.concatenate([arc[:-1], arc[1:]], 1), 3.6 * u, WHITE, bright, glow=0.4)
            return
        if box.track == chart.FAST:                                      # two arrows downwards
            beat, middle, high = 0.5 + 0.5 * np.sin(now * 15), y - 10 * u, 46 * u
            left, top = x - wide / 2, middle - high / 2
            c.halo(left, top, wide, high, HURRY, 0.45 + 0.4 * beat, 46 * u)
            c.boxes(left, top, wide, high, (36, 20, 60))
            c.lines([(left, top, left + wide, top), (left + wide, top, left + wide, top + high), (left + wide, top + high, left, top + high), (left, top + high, left, top)], 4 * u, HURRY, glow=0.6)
            r = min(15 * u, 0.3 * wide)
            c.lines([s for d in (-0.62, 0.5) for s in ((x - r, middle + d * r - r / 3, x, middle + d * r + r / 2), (x, middle + d * r + r / 2, x + r, middle + d * r - r / 3))], 4.4 * u, WHITE, glow=0.5)
            return
        if box.track == chart.SLOW:                                      # larger than all others, and it shines and beats
            beat, middle, high = 0.5 + 0.5 * np.sin(now * 9), y - 10 * u, 46 * u
            wide += 6 * u * beat
            left, top = x - wide / 2, middle - high / 2
            c.halo(left, top, wide, high, CLOCK, 0.45 + 0.4 * beat, 46 * u)
            c.boxes(left, top, wide, high, (12, 44, 48))
            c.lines([(left, top, left + wide, top), (left + wide, top, left + wide, top + high), (left + wide, top + high, left, top + high), (left, top + high, left, top)], 4 * u, CLOCK, glow=0.6)
            r, turn = min(30 * u, 0.36 * wide), np.linspace(0, 2 * np.pi, 33)
            c.dots(x, middle, 2.2 * r, CLOCK, 0.35 + 0.25 * beat)
            across = np.linspace(-1, 1, 25)                              # the face, in thin slices
            half = r * np.sqrt(np.maximum(0, 1 - across ** 2))
            c.boxes(x - half, middle + across * r - r / 24, 2 * half, r / 11, BLACK)
            ring = np.stack([x + r * np.sin(turn), middle - r * np.cos(turn)], 1)
            c.lines(np.concatenate([ring[:-1], ring[1:]], 1), 3.6 * u, WHITE, glow=0.4)
            hours = np.arange(12) * np.pi / 6
            c.lines(np.stack([x + 0.76 * r * np.sin(hours), middle - 0.76 * r * np.cos(hours), x + 0.86 * r * np.sin(hours), middle - 0.86 * r * np.cos(hours)], 1), 1.6 * u, CLOCK)
            for speed, length, thick in ((2.6, 0.62, 2.6), (0.22, 0.42, 3.4)):
                c.lines([(x, middle, x + length * r * np.sin(now * speed), middle - length * r * np.cos(now * speed))], thick * u, WHITE)
            return
        if box.track == chart.DOUBLE:
            c.text("×2", x, y - 17 * u, 14 * u, BLACK, "centre", weight=1.6)
            return
        beat = 0.6 + 0.4 * np.sin(now * 14)
        bolt = np.array([(5, -30, -9, -6), (-9, -6, 7, -10), (7, -10, -5, 14)], np.float32) * u
        c.lines(bolt + np.array([x, y - 6 * u, x, y - 6 * u], np.float32), 3.4 * u, WHITE, glow=0.5 * beat)

    def _boss(self, now, high, low):
        """The song's face, its health, and its anger."""
        c, u, boss = self.c, self.c.u, self.boss
        c.boxes(0, high - u, c.w, 2 * u, RULE)
        shake = 3 * u * np.sin(now * 60) * max(0.0, 1 - (now - boss.hurt) / 0.3) if now >= boss.hurt else 0.0
        size, middle = 21 * u, (high + low) / 2
        face = GOLD if boss.beaten else ALARM
        c.lines(FACE * size + np.array([48 * u + shake, middle] * 2, np.float32), 2.6 * u, face, glow=0.4 + 0.8 * boss.anger)
        left, wide = 92 * u, c.w - 140 * u
        if boss.beaten:
            c.text("The song is beaten", left, middle - 9 * u, 18 * u, GOLD, glow=0.5)
            return
        c.boxes(left, middle - 15 * u, wide, 16 * u, RULE)
        c.boxes(left, middle - 15 * u, wide * boss.health / boss.full, 16 * u, ALARM)
        c.boxes(left, middle + 8 * u, wide, 6 * u, RULE)
        c.boxes(left, middle + 8 * u, wide * boss.anger, 6 * u, WHITE, 0.5 + 0.5 * boss.anger)

    def _ability(self, k, left, width, at, line, size):
        """Next to the ship: what a held button does to the next block, and the circle that shows if the ability is ready."""
        c, u, ability, step = self.c, self.c.u, self.abilities[k], self.arrow(k)
        sign = step and ability.sign(step)
        if sign:
            tip = left + min(max(at + step * 2.0 * size, 0.6 * size), width - 0.6 * size)
            middle, tall, wide = line + 1.1 * size, 0.62 * size, 0.45 * size
            back = tip - step * wide
            if sign == "push":                                           # < or >: where the block goes
                strokes = [(back, middle - tall, tip, middle), (tip, middle, back, middle + tall)]
            elif sign == "keep":                                         # a pocket
                a, b = min(tip, back) - 0.1 * size, max(tip, back) + 0.1 * size
                strokes = [(a, middle - 0.35 * size, a, middle + 0.35 * size), (a, middle + 0.35 * size, b, middle + 0.35 * size), (b, middle + 0.35 * size, b, middle - 0.35 * size)]
            else:                                                        # < and >, one on each side, the larger part larger
                strokes = []
                for side in (-1, 1):
                    much = 1.0 if side == step else 0.6
                    tip = left + min(max(at + side * 2.0 * size, 0.6 * size), width - 0.6 * size)
                    back = tip - side * wide * much
                    strokes += [(back, middle - tall * much, tip, middle), (tip, middle, back, middle + tall * much)]
            c.lines(strokes, 3.2 * u, WHITE, glow=0.8)
        circles, r, count = ability.circles, 0.45 * size, 24
        for side, ready, kept in circles:
            y = line - 0.12 * size                                       # at the top right of the ship, or on both sides
            if len(circles) > 1:
                x = min(max(at + side * 1.32 * size, 0.55 * size), width - 0.55 * size)
                y -= 1.3 * max(0.0, 1.32 * size - abs(x - at))           # no room at the edge: it goes above the ship
            else:
                x = at + 1.32 * size if at + 1.85 * size < width else at - 1.32 * size
            x += left
            turn = np.linspace(0, 2 * np.pi, count + 1)
            ring = np.stack([x + r * np.sin(turn), y - r * np.cos(turn)], 1)
            strokes, full = np.concatenate([ring[:-1], ring[1:]], 1), int(ready * count + 1e-6)
            if kept:                                                     # the block in the moustache, one bar per unit
                track, units = kept
                c.lines(strokes, 2 * u, WHITE)
                bar = 0.26 * r
                c.boxes(x - 0.5 * r, y + (np.arange(units) - units / 2) * 1.5 * bar + 0.25 * bar, r, bar, self.palette.colours[track])
                continue
            c.lines(strokes, 1.6 * u, FAINT)
            c.lines(strokes[:full], 2.6 * u, GOLD if ready >= 1 else QUIET, glow=0.25 if ready >= 1 else 0.0)

    def _bursts(self, now, line, floor, cell, count):
        """A caught box breaks into its four edges, and so do the blocks of a group that clears."""
        c, u = self.c, self.c.u
        lively = look_of(self.app.settings, "catch")
        self.bursts = [b for b in self.bursts if 0 <= now - b[0] < looks.SPARKS]
        self.shards = [b for b in self.shards if 0 <= now - b[0] < 0.45]
        self.words = [w for w in self.words if 0 <= now - w[0] < 1.1]
        parts = []
        for t, k, bx, bw, rgb in self.bursts:
            x, width = self.region(k, count)
            if lively:
                flown = (now - t) / looks.SPARKS
                looks.sparks(c, x + bx * width, line - 9 * u, rgb, flown, (int(t * 1000) + k) & 0xffff)
                if now - t < 0.14:                                       # the block swells and is gone
                    swell = (now - t) / 0.14
                    wide, high = bw * width * (1 + 0.5 * swell), 18 * u * (1 + 1.4 * swell)
                    c.boxes(x + bx * width - wide / 2, line - 9 * u - high / 2, wide, high, rgb, 0.75 * (1 - swell), True)
            if now - t >= 0.32:
                continue
            age = (now - t) / 0.32
            parts.append((x + bx * width, line - 9 * u, bw * width / 2, 9 * u, (8 + 40 * age) * u, age, *rgb))
        for t, track, units, k, lane, row in self.shards:
            x, width = self.region(k, count)
            step, age = width / self.parts[k].columns, (now - t) / 0.45
            parts.append((x + (lane + 0.5) * step, floor - (row + units / 2) * cell, 0.45 * step, units * cell / 2, 50 * age * u, age, *self.palette.stones[track]))
        if parts:
            cx, cy, w, h, far, age, *rgb = np.array(parts, np.float32).T
            edges = np.stack([np.stack(e, 1) for e in ((cx - w, cy - h - far, cx + w, cy - h - far), (cx - w, cy + h + far * 0.3, cx + w, cy + h + far * 0.3),
                                                       (cx - w - far, cy - h, cx - w - far, cy + h), (cx + w + far, cy - h, cx + w + far, cy + h))], 1)
            c.lines(edges.reshape(-1, 4), 2.2 * u, np.repeat(np.stack(rgb, 1), 4, 0), np.repeat((1 - age) ** 1.5, 4), 0.5)
        for t, k, text, rgb, lane, row in self.words:
            x, width = self.region(k, count)
            step, age = width / self.parts[k].columns, (now - t) / 1.1
            c.text(text, x + (lane + 0.5) * step, floor - row * cell - (12 + 60 * age) * u, min(26 * u, width * 0.09), rgb, "centre", round(1 - age ** 3, 2), glow=0.6)


# ---------------------------------------------------------------------------------------- results
class Results(Screen):
    """Points and badges. Every player has a cursor, their own ship, that goes over the whole screen."""
    captures = pads = True

    def __init__(self, app, entry, seats, tallies, versus, style, runs=(), game=None):
        """runs: those that got into the high scores just now. game: what the history keeps of it, for the statistics."""
        super().__init__(app)
        self.game, self.page = game, 0                                    # page: 0 for the badges, then those of the statistics
        self.runs = [r for r in runs if r]
        self.led = app.net is not None and not app.net.host               # the host decides what comes next
        self.buttons = [] if self.led else [Button("Play again", lambda: app.go(Join(app, entry)), True), Button("Songs", lambda: app.go(Songs(app)))]
        if game:
            self.buttons.append(Button("Statistics", self.turn))
        self.at = [(app.c.w / 2 + (k - (len(seats) - 1) / 2) * 90 * app.c.u, app.c.h - 190 * app.c.u) for k in range(len(seats))]     # where each cursor points
        self.entry, self.seats, self.tallies, self.versus, self.style = entry, seats, tallies, versus, style
        self.since, self.icons = time.monotonic(), []
        self.likes = [badges.Favourite(t, entry.palette, NAMES) for t in tallies]
        for tally, like in zip(tallies, self.likes):
            tally.colour = like.rgb or WHITE                                # the cursors and the characters wear it
        # The best result is kept for the same song, players, difficulty, lanes and colours
        self.total = int(max(t.score for t in tallies) if versus else sum(t.score for t in tallies))
        self.iron = app.iron
        key = "|".join(map(str, ("0.8", entry.folder.name, "potato" if versus and app.potato else "versus" if versus else style, *sorted(s.level for s in seats), app.lanes, app.colours,
                                 *["iron"] * app.iron)))
        best = app.settings.setdefault("best", {})
        self.before = best.get(key, 0)
        best[key] = max(self.before, self.total)
        app.save()

    def handle(self, e):
        crew, c = self.app.crew, self.c
        seat = crew.pointer(e.device) if e.kind in ("move", "button") else None
        if seat in self.seats:
            k = self.seats.index(seat)
            if e.kind == "move":
                x, y = self.at[k]
                self.at[k] = (min(max(x + e.dx * c.density * seat.speed, 0), c.w - 14 * c.u), min(max(y + e.dy * c.density * seat.speed, 0), c.h - 14 * c.u))
            elif e.button == 1 and time.monotonic() - self.since > 0.6:   # someone may still be clicking for an ability
                for button in self.buttons:
                    if button.over(self.at[k]):
                        button.action()
                        return
        if e.kind in ("key", "pad"):
            seat, across, down = crew.choose(e)
            if seat in self.seats and self.icons:
                self.step(self.seats.index(seat), across, down)
                return
        if e.kind == "pad" and e.button == "y" and self.game:
            self.turn()
            return
        if e.kind == "pad" and e.button in ("a", "start", "view"):        # not B: someone may still be pressing it for an ability
            e = sdl.Event("key", key=Key.ESCAPE if e.button == "view" else Key.ENTER)
        if e.kind == "key" and not e.repeat and time.monotonic() - self.since > 0.6:
            if e.key == Key.TAB and self.game:
                self.turn()
            elif self.led and not self.app.net:                            # the host has gone meanwhile
                self.app.go(Songs(self.app))
            elif self.led:
                return
            elif e.key in START:
                self.app.go(Join(self.app, self.entry))
            elif e.key == Key.ESCAPE:
                self.app.go(Songs(self.app))

    def turn(self):
        """To the statistics, and back to the badges."""
        self.page = (self.page + 1) % (1 + len(self._pages()[0]))
        self.buttons[-1].text = "Statistics" if self.page == 0 else "Badges" if self.page == len(self._pages()[0]) else "More statistics"
        self.icons = []

    def _pages(self):
        return figures.pages(len(self.seats), self.c.h - 560 * self.c.u, self.c.u)

    def _numbers(self):
        """The statistics of this game, one column for each player."""
        c, u = self.c, self.c.u
        x, w = 70 * u, c.w - 140 * u
        heads = [(p["name"], figures.LINES[k % len(figures.LINES)]) for k, p in enumerate(self.game["players"])]
        figures.race(c, [(*head, p["parts"]) for head, p in zip(heads, self.game["players"])], x, 152 * u, w, 200 * u)
        pages, across = self._pages()
        figures.table(c, pages[min(self.page, len(pages)) - 1], across, heads, [[(self.game, p)] for p in self.game["players"]], x, 384 * u, w, True)

    def step(self, k, across, down):
        """A keyboard or a gamepad goes from badge to badge."""
        x, y = self.at[k]
        places = [(i[0] + i[2] / 2, i[1] + i[3] / 2) for i in self.icons]
        columns = len(self.icons) // len(self.seats)
        now = min(range(len(places)), key=lambda n: (places[n][0] - x) ** 2 + (places[n][1] - y) ** 2)
        if any(i[0] <= x < i[0] + i[2] and i[1] <= y < i[1] + i[3] for i in self.icons):         # else it goes to the nearest one
            row, column = divmod(now, columns)
            now = (row + down) % len(self.seats) * columns + (column + across) % columns
        self.at[k] = places[now]

    def draw(self, seconds):
        c, u = self.c, self.c.u
        number = lambda n: f"{int(n):,}".replace(",", " ")
        c.text(self.entry.title, c.w / 2, 70 * u, 26 * u, QUIET, "centre", width=c.w * 0.8)
        if self.iron:
            c.text("Iron mode", c.w / 2, 40 * u, 17 * u, ALARM, "centre", glow=0.4)
        if self.page:
            self._numbers()
        else:
            self._badges(u, number)
        x = c.w / 2 - 250 * u
        for button in self.buttons:
            pointer = next((at for at in self.at if button.over(at)), (-1, -1))
            x += button.draw(c, x, c.h - 128 * u, pointer) + 16 * u
        c.text(("The host chooses the next song    Tab: statistics" if self.app.net else "The host is gone. Enter: your own songs") if self.led else "Enter: play again    Tab: statistics    Esc: songs" + ("        Gamepad    A: play again    Y: statistics    View: songs" if sdl.pads else ""), c.w / 2, c.h - 52 * u, 15 * u, QUIET, "centre")
        if not self.page:
            self._explain(min(u, c.w / 1840))
        for k, (x, y) in enumerate(self.at):
            if self.seats[k] not in self.app.crew.seats:                   # somebody at another PC
                continue
            size, tilt = 20 * u, 0.7                                       # tilted like the pointer of Windows, its nose at (x, y)
            ship = CHARACTERS[self.seats[k].character].lines(x + np.sin(tilt) * size, y + np.cos(tilt) * size, size, -tilt / 0.35)
            c.lines(ship, 2.2 * u, self.tallies[k].colour, glow=0.6)
            if len(self.seats) > 1:
                c.text(self.seats[k].called(k), x + 34 * u, y + 40 * u, 10.5 * u, QUIET)

    def _badges(self, u, number):
        """Who won, the main numbers and the badges."""
        c = self.c
        ranked = sorted(range(len(self.seats)), key=lambda k: -self.tallies[k].score)
        if self.versus and len(ranked) > 1:
            tie = int(self.tallies[ranked[0]].score) == int(self.tallies[ranked[1]].score)
            head = "A draw" if tie else f"{self.seats[ranked[0]].called(ranked[0])} wins"
        else:
            head = number(self.total)
        if self.style == "Boss" and not self.versus:
            won = self.tallies[0].victory
            c.text("You beat the song" if won else "The song wins", c.w / 2, 128 * u, 26 * u, GOLD if won else ALARM, "centre", glow=0.6)
        c.text(head, c.w / 2, 180 * u, 110 * u, TEXT, "centre", glow=1, weight=0.7, width=0.9 * c.w, squeeze=0.4)
        new = self.total > self.before
        c.text(("New best" if self.before else "First result for this set-up") if new else f"Best so far: {number(self.before)}",
               c.w / 2, 338 * u, 19 * u, GOLD if new else QUIET, "centre")
        shown = ranked if self.versus else range(len(self.seats))
        v = min(u, c.w / 1840)                                              # the table also fits a narrow window
        row = min(64 * v, (c.h - 690 * u) / max(1, len(self.seats)))
        left, icons = c.w / 2 - 860 * v, 1070
        spots = {"Player": 0, "Score": 360, "Caught": 465, "Cleared": 575, "Largest": 680, "Joint": 775, "Lanes lost": 910, "Empty": 1010}
        for name, at in spots.items():
            c.text(name, left + at * v, 440 * u, 12.5 * v, FAINT, "left" if at == 0 else "right")
        c.text("Badges", left + icons * v, 440 * u, 12.5 * v, FAINT)
        c.boxes(left, 470 * u, 1720 * v, 1, RULE)
        self.icons = []
        for n, k in enumerate(shown):
            y, t, seat = 492 * u + n * row, self.tallies[k], self.seats[k]
            size = min(20 * v, row * 0.42)
            wide = c.text(seat.called(k), left, y, size, TEXT, width=150 * v, squeeze=0.6)
            c.boxes(left + wide + (np.arange(len(seat.bundle)) * 1.4 + 1) * size * 0.7, y + 0.15 * size, size * 0.7, size * 0.7, np.array([self.entry.palette.colours[b] for b in seat.bundle]))
            for name, value in (("Score", number(t.score)), ("Caught", f"{100 * t.caught / max(1, t.passed):.0f}%"), ("Cleared", t.cleared),
                                ("Largest", t.largest), ("Joint", t.joined), ("Lanes lost", t.lost), ("Empty", t.empty)):
                c.text(value, left + spots[name] * v, y, size, TEXT, "right")
            own = (CHARACTERS[seat.character], badges.LEVELS[t.level - 1], self.likes[k])      # who it was, how hard, and with which colour: everybody has these
            for m, badge in enumerate((*own, *badges.BADGES)):                 # the others: bright if earned, faint if not
                x, middle, earned = left + (icons + 18 + 48 * m + 14 * (m > 2)) * v, y + size / 2, m < 3 or badge in t.badges
                badge.draw(c, x, middle, 0.8 * size, t.colour if m in (0, 2) else GOLD if earned else FAINT, 1.0 if earned else 0.55, 0.5 if earned else 0.0)
                self.icons.append((x - 24 * v, middle - row / 2, 48 * v, row, badge, earned, k))
        foot = 492 * u + len(self.seats) * row + 10 * u
        x = left + c.text("High scores", left, foot, 12.5 * v, FAINT) + 24 * v
        for n, run in enumerate(self.app.scores.top(self.entry.folder.name, 5)):
            x += c.text(f"{n + 1} {run['name']} {number(run['score'])}", x, foot, 12.5 * v, GOLD if run in self.runs else QUIET) + 34 * v
        c.text("Point at a badge to see what it means", left + 1720 * v, foot, 12.5 * v, FAINT, "right")

    def _explain(self, v):
        """What the badges under the cursors mean. Two cursors on one badge share the text, and no text covers another."""
        c, taken = self.c, []
        for icon in self.icons:
            x, y, w, h, badge, earned, k = icon
            if not any(x <= mx < x + w and y <= my < y + h for (mx, my), s in zip(self.at, self.seats) if s in self.app.crew.seats):
                continue
            who = self.seats[k].called(k)
            state = f"{who} earned it" if earned else f"{who} did not earn it"
            if badge in CHARACTERS or badge in badges.LEVELS:
                state = f"{who} played {'as ' * (badge in CHARACTERS)}{badge.name}"
            mine = self.tallies[k].colour if badge in CHARACTERS or badge is self.likes[k] else GOLD      # the colour of the icon
            if badge is self.likes[k]:
                state = f"{who} got {int(badge.points):,} points with it".replace(",", " ")
            name, size = f"{badge.name}  {badge.bonus}", 15 * v
            wide = max(text_width(badge.what, size), text_width(name, 20 * v), text_width(state, 13 * v)) + 150 * v
            high = 132 * v
            left = min(max(x + w / 2 - wide / 2, 12 * v), c.w - wide - 12 * v)
            top = y - high - 8 * v
            meets = lambda t: any(left < a + p and a < left + wide and t < b + q and b < t + high for a, b, p, q in taken)
            while meets(top) and top > high:
                top -= high + 8 * v
            if meets(top):                                                 # no room above: below
                top = y + h + 60 * v
                while meets(top) and top < c.h - 2 * high:
                    top += high + 8 * v
            taken.append((left, top, wide, high))
            c.boxes(left, top, wide, high, GOLD if earned else FAINT)
            c.boxes(left + 2 * v, top + 2 * v, wide - 4 * v, high - 4 * v, (10, 13, 19))
            badge.draw(c, left + 60 * v, top + high / 2, 32 * v, mine if earned else QUIET, 1.0, 0.5 if earned else 0.0)
            c.text(name, left + 118 * v, top + 24 * v, 20 * v, GOLD if earned else TEXT)
            c.text(badge.what, left + 118 * v, top + 62 * v, size, TEXT)
            c.text(state, left + 118 * v, top + 94 * v, 13 * v, QUIET)


# ---------------------------------------------------------------------------------------- delay
class Delay(Screen):
    """Measures how late the sound reaches the player's ears: tap along, and the picture is moved to match."""
    captures = pads = True
    GAP = 0.6

    def __init__(self, app, then):
        super().__init__(app)
        self.then, self.taps, self.flash = then, [], 0.0
        total = np.zeros((int(60 * RATE), 2), np.float32)
        t = np.arange(int(0.05 * RATE)) / RATE
        for k in range(int(60 / self.GAP)):
            pitch = 1320 if k % 4 == 0 else 880
            at = int(k * self.GAP * RATE)
            total[at:at + len(t)] += (0.5 * np.sin(2 * np.pi * pitch * t) * np.exp(-t / 0.012))[:, None]
        self.band = Band({"click": (total * 32767).astype(np.int16)}, lead=1.2, gain=max(0.2, app.gain("master")))
        self.band.start()

    def leave(self):
        self.band.close()

    def ready_for_options(self):
        return False

    @property
    def result(self):
        return int(round(float(np.median(self.taps[-16:])) * 200)) * 5 if len(self.taps) >= 6 else None

    def handle(self, e):
        if e.kind == "key" and e.key == Key.ESCAPE:
            self.app.settings.setdefault("delay", 0)
            self.app.save()
            self.then()
        elif e.kind == "key" and e.key in (Key.ENTER, Key.PAD_ENTER) and self.result is not None:
            self.app.settings["delay"] = self.result
            self.app.save()
            self.then()
        elif e.kind == "pad" and e.button in ("start", "view"):
            self.handle(sdl.Event("key", key=Key.ENTER if e.button == "start" else Key.ESCAPE))
        elif (e.kind == "key" and not e.repeat or e.kind in ("button", "pad")) and e.key not in (Key.ENTER, Key.PAD_ENTER, Key.F11):
            now = self.band.now()
            off = (now + 0.15) % self.GAP - 0.15                    # from 150 ms early to 450 ms late
            if now > 0.3:
                self.taps.append(off)
                self.flash = 1.0

    def draw(self, seconds):
        c, u = self.c, self.c.u
        self.band.feed()
        if self.band.finished:
            self.band.close()
            self.__init__(self.app, self.then)
        self.flash = max(0.0, self.flash - seconds * 5)
        c.text("Tap along with the clicks", c.w / 2, 210 * u, 40 * u, TEXT, "centre", glow=0.6)
        c.text("Press any key, mouse button or gamepad button in time with what you hear", c.w / 2, 290 * u, 17 * u, QUIET, "centre")
        c.lines(CHARACTERS[0].lines(c.w / 2, 520 * u, (52 + 16 * self.flash) * u), 3.4 * u, SHIP_COLOUR, glow=0.7 + self.flash)
        count = min(len(self.taps), 6)
        c.boxes(c.w / 2 + (np.arange(6) - 2.5) * 34 * u - 9 * u, 640 * u, 18 * u, 18 * u, np.where(np.arange(6)[:, None] < count, np.array(TEXT), np.array(RULE)))
        if self.result is None:
            c.text("The picture is then moved to match your speakers or headphones", c.w / 2, 720 * u, 15 * u, QUIET, "centre")
            c.text(f"Now {self.app.settings.get('delay', 0)} ms    Esc: leave it", c.w / 2, c.h - 90 * u, 16 * u, QUIET, "centre")
        else:
            c.text(f"{self.result} ms", c.w / 2, 712 * u, 44 * u, TEXT, "centre", glow=0.5)
            c.text("Enter: use this    Esc: leave it    or keep tapping", c.w / 2, c.h - 90 * u, 16 * u, QUIET, "centre")


# ---------------------------------------------------------------------------------------- app
class App:
    def __init__(self, song=None, canvas=None):
        sdl.start("ClaudioSurf")
        self.settings = paths.read_json(paths.settings(), {})
        if self.settings.get("stars") is False:                      # the switch of earlier versions
            self.settings.setdefault("background", 0)
        self.settings.pop("stars", None)
        looks.modernise(self.settings)
        self.c = canvas or Canvas("ClaudioSurf", fullscreen=self.settings.get("fullscreen", False))
        self.scores = Scores(paths.scores())
        self.history = History(paths.history(), paths.history_copy())
        self.shelf, self.jobs, self.crew = Shelf(), Jobs(), Crew()
        self.list = SongList(self.shelf, self.jobs, None, self.settings.setdefault("favourites", []), self.save, self.settings.setdefault("sorted", {}))
        self.style = self.settings.get("style") if self.settings.get("style") in STYLES else "Band"
        self.versus = self.settings.get("versus", False)
        self.iron = self.settings.get("iron", False) is True
        self.potato = self.settings.get("potato", False) is True            # versus with the hot potato
        self.lanes = self.settings.get("lanes", 3) if self.settings.get("lanes", 3) in chart.LANES else 3
        self.colours = self.settings.get("instruments", 5)              # all of them. Until 0.21 it was "colours", 3 at first
        self.running, self._message, self._until = True, "", 0.0
        self.told = 0.0                                                 # until when a song shows the switches of the voice chat
        self.net = None                                                # the game on several PCs: an online.Host or online.Guest
        self.screen = Songs(self)
        self.typing = False                                            # whether Windows sends us letters
        self.player, self.away = Preview(), False        # away: another window is in front, so no preview
        self.held = None                                               # (gamepad, button, when it repeats) in a list or menu
        self.panel = None                                              # the options, while they are open
        self.owner = profile.current()                                 # who is signed in to Claudio Party
        if song and song in self.shelf.entries:
            self.go(Join(self, self.shelf.entries[song]))
        what, where = net.wish()                                       # of the launcher
        if what:
            self.go(Online(self))
            self.screen.host() if what == "host" else self.screen.join(*where)

    @property
    def message(self):
        return self._message if time.monotonic() < self._until else ""

    def say(self, text):
        self._message, self._until = text, time.monotonic() + 5

    def gain(self, kind):
        """How loud something is: its own volume times the master volume. The song leaves room for the effects."""
        master = self.settings.get("master", 1.0)
        return master if kind == "master" else master * self.settings.get(kind, 0.7 if kind == "effects" else 1.0) * (0.8 if kind == "music" else 1)

    def options(self, on):
        if on:
            self.panel = Options(self, getattr(self.screen, "measure", None))
        else:
            self.panel = None
            self.crew.let_go()
            self.save()
        self.capture(self.screen.captures and not on)

    def changed(self, key):
        """An option has a new value: it counts at once."""
        self.screen.changed(key)
        if not self.panel:
            self.save()

    def resize(self):
        """Full screen or not: only between two frames, because the picture gets another size."""
        want = self.settings.get("fullscreen", False)
        if want != self.c.fullscreen:
            self.c.set_fullscreen(want)

    def capture(self, on):
        sdl.SetWindowRelativeMouseMode(self.c.window, on)

    def go(self, screen):
        self.panel = None
        self.screen.leave()
        self.screen = screen
        self.capture(screen.captures)

    # ------------------------------------------------------------------ a game on several PCs
    def host_chose(self, entry):
        """The host is on the preparation screen of a song, or went back to the songs (None)."""
        self.go(Join(self, entry) if entry else Online(self))

    def host_starts(self, entry, start):
        self.go(Play(self, entry, Shared(self.net, start)))

    def lost_host(self, why):
        """The connection is over. Whoever is in a song, or looks at the results, can go on."""
        play = getattr(self.screen, "shared", None)
        self.net = None
        self.say(why)
        if play:
            play.lost()
            self.screen.tell(why)
        elif not isinstance(self.screen, Results):
            self.go(Online(self))

    def hang_up(self):
        """This PC leaves the game with the others, or, as the host, ends it."""
        net, self.net = self.net, None
        if net:
            net.close()
        self.go(Songs(self))

    def save(self):
        own = getattr(self.net, "saved", None) or {"versus": self.versus, "style": self.style, "iron": self.iron, "potato": self.potato, "lanes": self.lanes, "colours": self.colours}
        self.settings.update({name if name != "colours" else "instruments": value for name, value in own.items()})       # a guest keeps the mode from before
        try:
            paths.write_json(paths.settings(), self.settings)
            self.scores.save()
            self.history.save()
        except OSError:
            pass

    def as_key(self, e):
        """In the lists and menus a gamepad presses keys. Holding a direction repeats it."""
        key = PAD_KEYS.get(e.button)
        if e.kind == "pad up":
            self.held = None if self.held and self.held[:2] == (e.device, e.button) else self.held
            return None
        if e.button in ("up", "down", "left", "right"):
            self.held = e.device, e.button, time.monotonic() + (0.08 if e.repeat else 0.4)
        return sdl.Event("key", key=key, repeat=e.repeat, path="pad") if key else None

    def frame(self, events, seconds):
        if self.net:
            self.net.tick()
        if self.held and time.monotonic() >= self.held[2]:
            events = [*events, sdl.Event("pad", self.held[0], button=self.held[1], repeat=True)]
        for e in events:
            self.crew.watch(e)
            self.away = e.kind == "blur" or self.away and e.kind != "focus"
            if e.kind in ("pad", "pad up") and (self.panel or not self.screen.pads):
                e = self.as_key(e)
                if e is None:
                    continue
            elif e.kind == "pad" and e.repeat:                          # another screen came meanwhile
                self.held = None
                continue
            if e.kind == "quit":
                self.running = False
            elif e.kind == "key" and e.key == Key.F11 and not e.repeat:
                self.settings["fullscreen"] = not self.settings.get("fullscreen", False)
                self.changed("fullscreen")
            elif e.kind == "key" and e.key in (Key.F4, Key.F5) and self.net and self.net.talk:
                if not e.repeat:
                    self.net.talk.key("f4" if e.key == Key.F4 else "f5")
                    self.told = time.monotonic() + 3
            elif self.panel:
                self.panel.handle(e)
            elif e.kind == "key" and e.key == Key.O and not e.repeat and (e.path == "pad" or self.screen.ready_for_options()):
                self.options(True)
            else:
                if e.kind == "blur":
                    self.crew.let_go()
                self.screen.handle(e)
        if self.typing != (self.screen.typing and not self.panel):
            self.typing = not self.typing
            (sdl.StartTextInput if self.typing else sdl.StopTextInput)(self.c.window)
        self.jobs.tick()
        self.c.begin()
        self.screen.draw(seconds)
        if self.panel:
            self.panel.draw()
        if self.net and self.net.talk:
            self.voices()
        self.player.want(None if self.away else self.screen.preview(), self.gain("music"))
        self.c.end()

    def voices(self):
        """Who is talking, and, outside of a song, the keys for it."""
        c, u, talk = self.c, self.c.u, self.net.talk
        playing = isinstance(self.screen, Play) and not self.screen.paused
        x, y = 8 * u, 4 * u                                              # one row at the top edge, so that it never hides a block
        for name in self.net.talking():
            wide = min(0.14 * c.w, text_width(name, 11 * u))
            c.boxes(x, y, wide + 42 * u, 22 * u, BLACK, 0.8)
            for k, high in enumerate((6, 12, 9)):                        # three bars that move like a voice
                high *= u * (0.7 + 0.3 * math.sin(time.monotonic() * 13 + 2 * k))
                c.boxes(x + (8 + 6 * k) * u, y + 11 * u - high / 2, 3.5 * u, high, GOLD)
            c.text(name, x + 32 * u, y + 5.5 * u, 11 * u, TEXT, width=0.14 * c.w, squeeze=0.7)
            x += wide + 48 * u
        if not playing or time.monotonic() < self.told:
            text = {"on": "F4: microphone on", "off": "F4: microphone off", "none": "No microphone found"}[talk.mic] + f"    F5: voices {'on' if talk.sound else 'off'}"
            wide = text_width(text, 11 * u)
            c.boxes(c.w - wide - 32 * u, 4 * u, wide + 24 * u, 22 * u, BLACK, 0.8)
            c.text(text, c.w - 20 * u, 9.5 * u, 11 * u, QUIET if talk.mic == "on" and talk.sound else GOLD, "right")

    def run(self):
        last, pace, checked = time.perf_counter(), Pace(sdl.refresh_rate(self.c.window)), time.monotonic()
        while self.running:
            pace.wait()
            now = time.perf_counter()
            self.frame(sdl.events(), min(0.1, now - last))
            last = now
            pace.ready()
            self.c.show()
            pace.shown()
            self.resize()
            if time.monotonic() - checked > 3:                         # the window may have moved to another screen
                checked, rate = time.monotonic(), sdl.refresh_rate(self.c.window)
                if rate and abs(1 / rate - pace.period) > 1e-4:
                    pace = Pace(rate)
        self.screen.leave()
        self.player.close()
        self.save()
        if self.net:
            self.net.close()
        self.jobs.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--song")
    choices = parser.parse_args()
    try:
        App(choices.song).run()
    except Exception as problem:
        import traceback
        (paths.BASE / "last error.txt").write_text(traceback.format_exc(), "utf-8")
        sdl.complain("ClaudioSurf", f"Something went wrong: {problem}\n\nDetails are in {paths.BASE / 'last error.txt'}")
        raise
    finally:
        sdl.Quit()
