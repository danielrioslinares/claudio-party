"""SDL3 through ctypes: the window, drawing, the keyboard, the mouse and sound. Only the standard library here.

common/sdl3.py finds the library, and has the file dialog.
"""
import ctypes as C

from common import sdl3
from common.sdl3 import AudioSpec as Spec, complain, link as _f, problem

U8, U16, U32, U64, I32, F32, P, S, B = C.c_uint8, C.c_uint16, C.c_uint32, C.c_uint64, C.c_int, C.c_float, C.c_void_p, C.c_char_p, C.c_bool


class FRect(C.Structure):
    _fields_ = [("x", F32), ("y", F32), ("w", F32), ("h", F32)]


HEAD = [("type", U32), ("reserved", U32), ("timestamp", U64), ("window", U32)]


class KeyData(C.Structure):
    _fields_ = HEAD + [("which", U32), ("scancode", I32), ("key", U32), ("mod", U16), ("raw", U16), ("down", B), ("repeat", B)]


class TextData(C.Structure):
    _fields_ = HEAD + [("text", S)]


class MotionData(C.Structure):
    _fields_ = HEAD + [("which", U32), ("state", U32), ("x", F32), ("y", F32)]


class ButtonData(C.Structure):
    _fields_ = HEAD + [("which", U32), ("button", U8), ("down", B), ("clicks", U8), ("padding", U8), ("x", F32), ("y", F32)]


class WheelData(C.Structure):
    _fields_ = HEAD + [("which", U32), ("x", F32), ("y", F32), ("direction", U32), ("mouse_x", F32), ("mouse_y", F32)]


class DropData(C.Structure):
    _fields_ = HEAD + [("x", F32), ("y", F32), ("source", S), ("data", S)]


class Raw(C.Union):
    _fields_ = [("type", U32), ("key", KeyData), ("text", TextData), ("motion", MotionData), ("button", ButtonData),
                ("wheel", WheelData), ("drop", DropData), ("padding", U8 * 128)]


AudioCallback = C.CFUNCTYPE(None, P, P, C.c_int, C.c_int)

Init, InitSubSystem, Quit = _f("Init", B, U32), _f("InitSubSystem", B, U32), _f("Quit", None)
SetHint = _f("SetHint", B, S, S)
CreateWindowAndRenderer = _f("CreateWindowAndRenderer", B, S, I32, I32, U64, C.POINTER(P), C.POINTER(P))
SetWindowFullscreen = _f("SetWindowFullscreen", B, P, B)
SetRenderVSync = _f("SetRenderVSync", B, P, I32)
SetLogical = _f("SetRenderLogicalPresentation", B, P, I32, I32, I32)
SetScale = _f("SetRenderScale", B, P, F32, F32)
SetColour = _f("SetRenderDrawColor", B, P, U8, U8, U8, U8)
Clear, Present = _f("RenderClear", B, P), _f("RenderPresent", B, P)
FillRect = _f("RenderFillRect", B, P, C.POINTER(FRect))
RenderLine = _f("RenderLine", B, P, F32, F32, F32, F32)
DebugText = _f("RenderDebugText", B, P, F32, F32, S)
ReadPixels, SaveBMP, DestroySurface = _f("RenderReadPixels", P, P, P), _f("SaveBMP", B, P, S), _f("DestroySurface", None, P)
PollEvent, ToLogical = _f("PollEvent", B, C.POINTER(Raw)), _f("ConvertEventToRenderCoordinates", B, P, C.POINTER(Raw))
PushEvent = _f("PushEvent", B, C.POINTER(Raw))
StartTextInput, StopTextInput = _f("StartTextInput", B, P), _f("StopTextInput", B, P)
GetModState, Delay = _f("GetModState", U16), _f("Delay", None, U32)
OpenAudio = _f("OpenAudioDeviceStream", P, U32, C.POINTER(Spec), AudioCallback, P)
ResumeAudio, DestroyAudio = _f("ResumeAudioStreamDevice", B, P), _f("DestroyAudioStream", None, P)
PutAudio = _f("PutAudioStreamData", B, P, P, C.c_int)
AudioDevice = _f("GetAudioStreamDevice", U32, P)
DeviceFormat = _f("GetAudioDeviceFormat", B, U32, C.POINTER(Spec), C.POINTER(C.c_int))


# ---------------------------------------------------------------------------------------- what happens
QUIT, KEYDOWN, KEYUP, TEXT, MOUSEMOTION, MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEWHEEL, DROPFILE = 0x100, 0x300, 0x301, 0x303, 0x400, 0x401, 0x402, 0x403, 0x1000
CTRL, ALT = 0x00C0, 0x0300


class Key:
    BACKSPACE, TAB, RETURN, ESCAPE, SPACE, PLUS, COMMA, MINUS, PERIOD, EQUALS, DELETE = 8, 9, 13, 27, 32, 43, 44, 45, 46, 61, 127
    A, B, C, G, K, M, N, O, R, T, U, V, X, Y, Z = (ord(c) for c in "abcgkmnortuvxyz")
    F11, HOME, PAGEUP, PAGEDOWN, RIGHT, LEFT, DOWN, UP = (0x40000000 + k for k in (68, 74, 75, 78, 79, 80, 81, 82))
    PAD_MINUS, PAD_PLUS, PAD_ENTER = (0x40000000 + k for k in (86, 87, 88))
    DIGITS = {**{48 + k: k for k in range(10)}, **{0x40000000 + 89 + k: (k + 1) % 10 for k in range(10)}}


class Event:
    def __init__(self, type, **what):
        self.type, self.key, self.mod, self.repeat, self.text = type, 0, 0, False, ""
        self.pos, self.button, self.y, self.file = (0, 0), 0, 0, ""
        self.__dict__.update(what)


class Rect:
    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h

    left = property(lambda s: s.x)
    top = property(lambda s: s.y)
    right = property(lambda s: s.x + s.w)
    bottom = property(lambda s: s.y + s.h)
    width = property(lambda s: s.w)
    height = property(lambda s: s.h)
    centerx = property(lambda s: s.x + s.w / 2)
    centery = property(lambda s: s.y + s.h / 2)

    def collidepoint(self, p):
        return self.x <= p[0] < self.right and self.y <= p[1] < self.bottom


# ---------------------------------------------------------------------------------------- the window
class Canvas:
    """A page of a fixed size that is stretched to whatever the window is, so it is also large on a television."""

    def __init__(self, title, width=1280, height=720):
        if not Init(0x20):
            raise OSError(problem())
        self.window, self.render = P(), P()
        if not CreateWindowAndRenderer(title.encode(), width, height, 0x20, C.byref(self.window), C.byref(self.render)):
            raise OSError(problem())
        SetRenderVSync(self.render, 1)
        SetLogical(self.render, width, height, 2)                # keeps the shape, with bars if needed
        self.w, self.h, self.full, self.mouse = width, height, False, (0, 0)

    def size(self):
        return self.w, self.h

    def fullscreen(self):
        self.full = not self.full
        SetWindowFullscreen(self.window, self.full)

    def typing(self, on):
        (StartTextInput if on else StopTextInput)(self.window)

    def colour(self, c):
        SetColour(self.render, c[0], c[1], c[2], 255)

    def fill(self, c):
        self.colour(c)
        Clear(self.render)

    def _box(self, x, y, w, h):
        FillRect(self.render, C.byref(FRect(x, y, w, h)))

    def rect(self, c, r, width=0):
        x, y, w, h = (r.x, r.y, r.w, r.h) if isinstance(r, Rect) else r
        self.colour(c)
        if not width:
            return self._box(x, y, w, h)
        for part in ((x, y, w, width), (x, y + h - width, w, width), (x, y, width, h), (x + w - width, y, width, h)):
            self._box(*part)

    def line(self, c, a, b, width=1):
        self.colour(c)
        if a[0] == b[0]:
            self._box(a[0] - width // 2, min(a[1], b[1]), width, abs(b[1] - a[1]))
        elif a[1] == b[1]:
            self._box(min(a[0], b[0]), a[1] - width // 2, abs(b[0] - a[0]), width)
        else:
            RenderLine(self.render, a[0], a[1], b[0], b[1])

    def circle(self, c, at, radius):
        self.colour(c)
        for dy in range(-radius, radius + 1):
            half = (radius * radius - dy * dy) ** 0.5
            self._box(at[0] - half, at[1] + dy, 2 * half, 1)

    @staticmethod
    def measure(s, size):
        return len(str(s)) * size * 0.8                          # every letter of SDL's built-in font is 8 wide

    def text(self, s, x, y, size=18, c=(255, 255, 255), side="left", bold=False):
        """y is the middle. Returns the width."""
        words, scale = str(s), size / 10
        wide = self.measure(words, size)
        x = x - wide / 2 if side == "middle" else x - wide if side == "right" else x
        self.colour(c)
        SetScale(self.render, scale, scale)
        data = words.encode("utf-8", "replace")
        for dx in (0, 1) if bold else (0,):
            DebugText(self.render, (x + dx) / scale, y / scale - 4, data)
        SetScale(self.render, 1, 1)
        return wide

    def present(self):
        Present(self.render)

    def shot(self, path):
        surface = ReadPixels(self.render, None)
        SaveBMP(surface, str(path).encode())
        DestroySurface(surface)

    def events(self):
        raw, found = Raw(), []
        while PollEvent(C.byref(raw)):
            ToLogical(self.render, C.byref(raw))
            kind = raw.type
            if kind in (QUIT, 0x210):
                found.append(Event(QUIT))
            elif kind in (KEYDOWN, KEYUP):
                k = raw.key
                found.append(Event(kind, key=k.key, mod=k.mod, repeat=k.repeat))
            elif kind == TEXT:
                found.append(Event(TEXT, text=raw.text.text.decode("utf-8", "replace")))
            elif kind == MOUSEMOTION:
                self.mouse = (raw.motion.x, raw.motion.y)
                found.append(Event(kind, pos=self.mouse))
            elif kind in (MOUSEBUTTONDOWN, MOUSEBUTTONUP):
                self.mouse = (raw.button.x, raw.button.y)
                found.append(Event(kind, pos=self.mouse, button=raw.button.button))
            elif kind == MOUSEWHEEL:
                self.wheeled = getattr(self, "wheeled", 0.0) + raw.wheel.y       # touchpads send fractions
                steps = int(self.wheeled)
                self.wheeled -= steps
                if steps:
                    found.append(Event(kind, y=steps))
            elif kind == DROPFILE and raw.drop.data:
                found.append(Event(kind, file=raw.drop.data.decode("utf-8", "replace")))
        return found

    def ask_files(self, extensions, got):
        """The window of the system to choose files. got(list of paths) is called when they are chosen."""
        sdl3.ask_files(self.window, [e.lstrip(".") for e in extensions], got)

    def close(self):
        Quit()


# ---------------------------------------------------------------------------------------- sound
class Speaker:
    """Calls pull(frames) for float32 stereo whenever the sound card wants more."""

    def __init__(self, pull, rate=44100):
        SetHint(b"SDL_AUDIO_DEVICE_SAMPLE_FRAMES", b"512")
        if not InitSubSystem(0x10):
            raise OSError(problem())

        def more(_, stream, needed, __):
            if needed > 0:
                sound = pull((needed + 7) // 8)
                PutAudio(stream, sound.ctypes.data, sound.nbytes)

        self._more = AudioCallback(more)
        self.stream = OpenAudio(0xFFFFFFFF, C.byref(Spec(0x8120, 2, rate)), self._more, None)
        if not self.stream:
            raise OSError(problem())
        spec, frames = Spec(), C.c_int()
        ok = DeviceFormat(AudioDevice(self.stream), C.byref(spec), C.byref(frames))
        self.latency = 3 * frames.value / spec.freq if ok and spec.freq else 0.05        # an estimate; + and - correct it
        ResumeAudio(self.stream)

    def close(self):
        DestroyAudio(self.stream)
