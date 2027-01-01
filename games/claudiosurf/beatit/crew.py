"""The players: which mouse, gamepad or half of a keyboard steers which ship."""
import time

from common import profile

from .sdl import Key

LAYOUTS = (("A D", Key.A, Key.D, Key.W, Key.S), ("← →", Key.LEFT, Key.RIGHT, Key.UP, Key.DOWN))
PUSHES = ({Key.Q: -1, Key.E: 1}, {Key.UP: -1, Key.DOWN: 1})        # keys that push a block to the next lane as it is caught
PAD = "pad"                                        # the layout of a gamepad, which hops from lane to lane like a keyboard
PAD_WAYS = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}
PAD_PUSHES = {"lb": -1, "lt": -1, "x": -1, "rb": 1, "rt": 1, "b": 1}
FIRST_REPEAT, NEXT_REPEAT = 0.17, 0.065            # holding a key keeps hopping
SPEEDS = (1.0, 0.75, 0.5, 0.35, 0.25, 2.0, 1.5)    # a click with the wheel goes to the next one


class Seat:
    """One player. `x` is the ship's place inside its own region, from 0 at the left to 1 at the right."""

    def __init__(self, keyboard, device, layout=0):
        """keyboard: it hops from lane to lane, which a gamepad does too. layout: which half of the keyboard, or PAD."""
        self.keyboard, self.device, self.layout = keyboard, device, layout
        self.absent = False                         # its gamepad is gone, in the middle of a song
        self.bundle, self.level = (), 2             # the instruments whose boxes this player gets
        self.number = None                         # in a game on several PCs: which player this is there, counted from 0
        self.name = ""                             # empty: P1, P2 and so on
        self._card = None
        self.character = 0                         # which one of characters.CHARACTERS
        self.y, self.row = 0.45, 0                 # on the preparation screen: height of the cursor, or a keyboard's row
        self.x, self.column, self.columns = 0.5, 1, 3
        self.speed = 1.0                           # how far the ship goes for the same hand movement
        self.margin = 0.05                         # keeps the whole ship inside the region
        self.lean = 0.0                            # only for show: the ship tilts as it moves
        self._held, self._next = 0, 0.0
        self._pushes = []                          # which push buttons are held down, the last one at the end

    @property
    def card(self):
        """Their profile in Claudio Party, if somebody on this PC has one with this name. See common/profile.py"""
        if self._card is None or self._card[0] != self.name:
            self._card = self.name, profile.card("claudiosurf", self.name)
        return self._card[1]

    def called(self, k):
        """The name to show for player number k, counted from 0."""
        return self.name or f"P{(k if self.number is None else self.number) + 1}"

    @property
    def pad(self):
        return self.layout == PAD

    @property
    def device_name(self):
        if self.pad:
            return "Gamepad"
        return LAYOUTS[self.layout][0] if self.keyboard else "Mouse"

    @property
    def pushing(self):
        """Which way the next block goes: -1 left, 1 right, 0 straight down."""
        return self._pushes[-1] if self._pushes else 0

    def set_columns(self, columns):
        if columns != self.columns:
            self.column = min(columns - 1, int((self.column + 0.5) / self.columns * columns))
            self.columns = columns
        if self.keyboard:
            self.x = (self.column + 0.5) / self.columns

    def slide(self, share):
        """Mouse: the ship goes exactly where the hand goes, at once, but never leaves its region."""
        before = self.x
        self.x = min(max(self.x + share * self.speed, self.margin), 1 - self.margin)
        self.lean += (self.x - before) * 9

    def hop(self, step):
        """Keyboard: one lane to the left or right."""
        self.column = min(max(self.column + step, 0), self.columns - 1)
        self.x = (self.column + 0.5) / self.columns
        self.lean += step * 0.5

    def press(self, step):
        self.hop(step)
        self._held, self._next = step, time.perf_counter() + FIRST_REPEAT

    def release(self, step):
        if self._held == step:
            self._held = 0

    def tick(self, seconds):
        self.lean *= max(0.0, 1 - 14 * seconds)
        self.lean = min(max(self.lean, -1.0), 1.0)
        now = time.perf_counter()
        while self._held and now >= self._next:
            self.hop(self._held)
            self._next += NEXT_REPEAT


class Crew:
    def __init__(self):
        self.seats = []
        self._travel = {}                          # how far each mouse without a ship has moved

    def _seat(self, keyboard, device, layout=0):
        for seat in self.seats:
            if seat.keyboard == keyboard and seat.device == device and (not keyboard or seat.layout == layout):
                return seat
        return None

    def join(self, event):
        """Gives a ship to a device that has none yet, once it clearly wants one. Returns the new seat."""
        if event.kind == "key" and not event.repeat:
            for k, (_, left, right, _, _) in enumerate(LAYOUTS):
                if event.key in (left, right) and not self._seat(True, event.device, k):
                    self.seats.append(Seat(True, event.device, k))
                    return self.seats[-1]
        elif event.kind == "pad" and event.button in ("a", *PAD_WAYS) and not self._seat(True, event.device, PAD):
            self.seats.append(Seat(True, event.device, PAD))
            return self.seats[-1]
        elif event.kind in ("move", "button") and not self._seat(False, event.device):
            travel = self._travel.get(event.device, 0.0) + abs(event.dx) + abs(event.dy)
            self._travel[event.device] = travel
            if travel > 250 or event.kind == "button":
                self._travel.pop(event.device, None)
                self.seats.append(Seat(False, event.device))
                return self.seats[-1]
        return None

    def pointer(self, device):
        """The player with this mouse."""
        return self._seat(False, device)

    def gamepad(self, device):
        """The player with this gamepad."""
        return self._seat(True, device, PAD)

    def watch(self, event):
        """Gamepads may stop and come back, with an empty battery for example. A pad without a player that presses something
        then takes the place of one that is gone."""
        if event.kind == "pad gone" and self.gamepad(event.device):
            seat = self.gamepad(event.device)
            seat.absent, seat.device, seat._held, seat._pushes = True, None, 0, []
        elif event.kind == "pad" and not self.gamepad(event.device):
            seat = next((s for s in self.seats if s.absent), None)
            if seat:
                seat.absent, seat.device = False, event.device

    def drop_absent(self):
        self.seats[:] = [s for s in self.seats if not s.absent]

    def choose(self, event):
        """The four keys of a player as a menu: (seat, steps to the right, steps down), or (None, 0, 0)."""
        if event.kind == "key":
            for k, (_, *keys) in enumerate(LAYOUTS):
                if event.key in keys:
                    return (self._seat(True, event.device, k), *((-1, 0), (1, 0), (0, -1), (0, 1))[keys.index(event.key)])
        if event.kind == "pad" and event.button in PAD_WAYS:
            return (self.gamepad(event.device), *PAD_WAYS[event.button])
        return None, 0, 0

    def steer(self, event, region_width, density=1.0):
        """Moves the ship that belongs to this event's device. Returns (seat, what it asks for besides moving)."""
        if event.kind == "move":
            seat = self._seat(False, event.device)
            if seat:
                seat.slide(event.dx * density / region_width)
            return seat, None
        if event.kind == "button":                 # not the wheel: Windows does not say whose wheel it was
            seat = self._seat(False, event.device)
            if seat and event.button == 2:
                seat.speed = SPEEDS[(SPEEDS.index(seat.speed) + 1) % len(SPEEDS)]
                return seat, "speed"
            return seat, {1: "bundle", 3: "level"}.get(event.button)
        if event.kind in ("pad", "pad up"):
            seat = self.gamepad(event.device)
            step = PAD_WAYS.get(event.button, (0, 0))[0]
            if seat and step:
                seat.press(step) if event.kind == "pad" else seat.release(step)
            return seat, None
        if event.kind in ("key", "key up"):
            for k, (_, left, right, up, down) in enumerate(LAYOUTS):
                if event.key in (left, right, up, down):
                    seat = self._seat(True, event.device, k)
                    if seat is None:
                        return None, None
                    step = -1 if event.key == left else 1
                    if event.key in (left, right):
                        if event.kind == "key up":
                            seat.release(step)
                        elif not event.repeat:
                            seat.press(step)
                        return seat, None
                    if event.kind == "key" and not event.repeat:
                        return seat, "bundle" if event.key == up else "level"
                    return seat, None
        return None, None

    def push(self, event):
        """The left or right button or a push key goes down or up. Returns (seat, -1 left or 1 right, whether it went
        down), or (None, 0, False) for any other event."""
        seat, step = None, 0
        if event.kind in ("button", "button up") and event.button in (1, 3):
            seat, step = self._seat(False, event.device), -1 if event.button == 1 else 1
        elif event.kind in ("key", "key up") and not event.repeat:
            for k, keys in enumerate(PUSHES):
                if event.key in keys:
                    seat, step = self._seat(True, event.device, k), keys[event.key]
        elif event.kind in ("pad", "pad up") and event.button in PAD_PUSHES:
            seat, step = self.gamepad(event.device), PAD_PUSHES[event.button]
        if seat is None:
            return None, 0, False
        down = event.kind in ("button", "key", "pad")
        seat._pushes = [s for s in seat._pushes if s != step] + [step] * down
        return seat, step, down

    def drop(self, device):
        """A mouse or keyboard was unplugged."""
        gone = [s for s in self.seats if s.device == device and not s.pad]
        self.seats = [s for s in self.seats if s not in gone]
        return gone

    def let_go(self):
        """The window lost the keyboard: nobody is holding a key any more."""
        for seat in self.seats:
            seat._held, seat._pushes = 0, []

    def tick(self, seconds):
        for seat in self.seats:
            seat.tick(seconds)
