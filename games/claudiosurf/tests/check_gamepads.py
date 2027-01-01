"""Gamepads that SDL makes up, through its real events: joining, choosing, steering, abilities, menus, and a pad that dies."""
import ctypes as C
import pathlib
import sys
import time

sys.path.insert(0, str(next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())))
from beatit import game, sdl, vector
from beatit.crew import FIRST_REPEAT, NEXT_REPEAT
from beatit.gamepads import Pads
from beatit.sdl import Event

NUMBER = dict(a=0, b=1, x=2, y=3, view=4, start=6, lb=9, rb=10, up=11, down=12, left=13, right=14)


class Shape(C.Structure):                                      # SDL_VirtualJoystickDesc
    _fields_ = [("version", C.c_uint32), ("type", C.c_uint16), ("pad", C.c_uint16), ("vendor", C.c_uint16), ("product", C.c_uint16),
                ("axes", C.c_uint16), ("buttons", C.c_uint16), ("balls", C.c_uint16), ("hats", C.c_uint16), ("touch", C.c_uint16),
                ("sensors", C.c_uint16), ("pad2", C.c_uint16 * 2), ("button_mask", C.c_uint32), ("axis_mask", C.c_uint32),
                ("name", C.c_char_p), ("touchpads", C.c_void_p), ("sensor", C.c_void_p), ("user", C.c_void_p), ("calls", C.c_void_p * 8)]


attach = sdl._link("AttachVirtualJoystick", C.c_uint32, C.c_void_p)
detach = sdl._link("DetachVirtualJoystick", C.c_bool, C.c_uint32)
opened = sdl._link("OpenJoystick", C.c_void_p, C.c_uint32)
set_button = sdl._link("SetJoystickVirtualButton", C.c_bool, C.c_void_p, C.c_int, C.c_bool)
set_axis = sdl._link("SetJoystickVirtualAxis", C.c_bool, C.c_void_p, C.c_int, C.c_int16)

sdl.SetHint(b"SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", b"1")     # the test window has no focus
sdl.start("ClaudioSurf check")
app = game.App(canvas=vector.Canvas("ClaudioSurf check", 1280, 720, driver=b"software"))
app.save, app.settings["delay"], app.colours, app.lanes = lambda: None, 0, 3, 5
app.versus, app.style = False, "Band"
seats = app.crew.seats


def frame():
    app.frame(sdl.events(), 1 / 60)
    app.c.show()


class Pad:
    def __init__(self):
        shape = Shape(version=C.sizeof(Shape), type=1, axes=6, buttons=15, name=b"Test pad")
        self.id = attach(C.byref(shape))
        assert self.id, sdl.GetError()
        frame()
        assert self.id in sdl.pads, "a new pad is opened at once"
        self.stick = opened(self.id)
        self.axis(4, -32768), self.axis(5, -32768)

    def set(self, name, down):
        assert set_button(self.stick, NUMBER[name], down)
        frame()

    def tap(self, *names):
        for name in names:
            self.set(name, True), self.set(name, False)

    def axis(self, number, value):
        assert set_axis(self.stick, number, value)
        frame()

    @property
    def seat(self):
        return app.crew.gamepad(self.id)


# The song list
pads = [Pad() for _ in range(8)]
one, two = pads[:2]
frame()
app.list.picked = None
one.tap("down")
first = app.list.picked
assert first
one.set("down", True)
until = time.monotonic() + 0.75
while time.monotonic() < until:
    frame()
one.set("down", False)
songs = [s.folder.name for s in app.list.songs()]
assert songs.index(app.list.picked) >= 3, "holding a direction goes on"
stays = app.list.picked
time.sleep(0.45), frame(), frame()
assert app.list.picked == stays
one.tap("y")
assert app.panel
one.tap("down"), one.tap("b")
assert not app.panel and app.running

# Getting ships and choosing
app.go(game.Join(app, max(app.shelf.entries.values(), key=lambda e: len(e.playable))))
for pad in pads:
    pad.tap("a")
assert len(seats) == 8 and [p.seat for p in pads] == seats and len({s.character for s in seats[:6]}) == 6
others = [(s.character, s.level, s.bundle) for s in seats[1:]]
was = one.seat.character
one.tap("right")
assert one.seat.character == (was + 1) % 6
one.tap("down", "right", "right", "right")
assert one.seat.level == 4
one.axis(1, 32000), one.axis(1, 0)                             # the stick chooses as well
assert one.seat.row == 2
bundle = one.seat.bundle
one.axis(0, 32000), one.axis(0, 0)
assert one.seat.bundle != bundle and others == [(s.character, s.level, s.bundle) for s in seats[1:]], "and only for this player"
lanes, colours, style = app.lanes, app.colours, app.style
two.tap("lb", "rb", "x")
assert app.lanes != lanes and app.colours != colours and app.style != style
two.tap("x", "x", "x")
app.lanes, app.colours = 5, 3
assert app.style == style and not app.versus
for pad in pads[2:]:
    pad.tap("b")
assert len(seats) == 2
two.tap("y")
assert app.panel
two.tap("view")
assert not app.panel

# In a song
names = [c.name for c in game.CHARACTERS]
one.seat.character, two.seat.character = names.index("Danielote"), names.index("Pepote")
for seat in seats:
    seat.level = 2
one.tap("start")
play = app.screen
assert isinstance(play, game.Play) and all(s.keyboard for s in seats)
until = time.monotonic() + 60
while play.band is None and time.monotonic() < until:
    frame()
assert play.band and not play.problem
frame()
start = one.seat.column, two.seat.column
one.tap("left")
assert (one.seat.column, two.seat.column) == (start[0] - 1, start[1]), "one press, one lane, one ship"
one.set("right", True), two.set("right", True), one.set("right", False)
assert one.seat._held == 0 and two.seat._held == 1, "the same button on two pads"
held, before = time.perf_counter(), two.seat.column
while time.perf_counter() < held + FIRST_REPEAT + 6 * NEXT_REPEAT:
    frame()
assert two.seat.column == 4 and 0 < two.seat.x < 1, "holding goes on to the edge of the region and no further"
two.set("right", False)
column = one.seat.column
one.axis(0, -32768)
assert one.seat.column == column - 1
one.set("left", True), one.axis(0, 0)
assert one.seat._held == -1, "the cross still holds it"
one.set("left", False)
assert one.seat._held == 0
for value in (16000, 14500, 16000, 14500):                     # a stick that trembles around the limit does nothing
    one.axis(0, value)
assert one.seat._held == 0
one.axis(0, 0)
for name, way in (("lb", -1), ("x", -1), ("rb", 1), ("b", 1)):
    one.set(name, True)
    assert one.seat.pushing == way and two.seat.pushing == 0
    one.set(name, False)
    assert one.seat.pushing == 0
for number, way in ((4, -1), (5, 1)):
    one.axis(number, 32000)
    assert one.seat.pushing == way
    one.axis(number, -32768)
    assert one.seat.pushing == 0
assert isinstance(app.screen, game.Play) and not play.paused

# Pause, and a pad that dies
two.tap("start")
assert play.paused
one.tap("b", "x")
assert app.screen is play and play.paused, "ability buttons do nothing in a pause"
one.tap("y")
assert app.panel
one.tap("b"), one.tap("a")
assert not app.panel and not play.paused
seat = one.seat
one.set("left", True)
assert detach(one.id)
frame(), frame()
assert play.paused and seat.absent and seat._held == 0 and one.id not in sdl.pads and len(play.seats) == 2
new = Pad()
new.tap("a")
assert new.seat is seat and not seat.absent and not play.paused, "another pad takes its place"
column = seat.column
new.tap("right")
assert seat.column == column + 1 and pads[2].seat is None
new.tap("start", "view")
assert isinstance(app.screen, game.Songs)

# On the preparation screen a pad that goes takes its player along. A mouse with the same number stays
app.go(game.Join(app, max(app.shelf.entries.values(), key=lambda e: len(e.playable))))
app.frame([Event("button", two.id, button=1)], 1 / 60)
assert len(seats) == 3
detach(two.id), frame(), frame()
assert len(seats) == 2 and not seats[1].pad
app.frame([Event("unplugged", new.id)], 1 / 60)
assert new.seat in app.crew.seats

# Every order of holding and letting go: a press always gets its release
import random
random.seed(3)
p, down = Pads(), set()
for _ in range(20000):
    found = p.button(1, random.choice((11, 12, 13, 14)), random.random() < 0.5) if random.random() < 0.5 else p.axis(1, random.choice((0, 1, 4, 5)), random.randint(-32768, 32767))
    for _, name, on in found:
        assert (name in down) != on
        down.add(name) if on else down.discard(name)
for _, name, on in p.forget(1):
    down.remove(name)
assert not down
print("eight gamepads: joining, choosing, steering, abilities, menus and pause, and a dead pad is replaced")
app.screen.leave()
