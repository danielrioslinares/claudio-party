"""A direct link to the official SDL3 library: windows, separate mice and keyboards, drawing, sound.

Only what the game uses is here. common/sdl3.py finds the library, and has the dialogs.
"""
import ctypes as C
import sys

import numpy as np

from common import sdl3
from common.sdl3 import AudioSpec, GetError, ask_folder, complain, link as _link

from . import VERSION
from .gamepads import Pads

_ptr, _bool, _int, _u32, _f32, _str = C.c_void_p, C.c_bool, C.c_int, C.c_uint32, C.c_float, C.c_char_p


class Rect(C.Structure):
    _fields_ = [("x", _int), ("y", _int), ("w", _int), ("h", _int)]


class _Mode(C.Structure):
    _fields_ = [("display", _u32), ("format", _u32), ("w", _int), ("h", _int), ("density", _f32), ("refresh_rate", _f32)]


class _Surface(C.Structure):
    _fields_ = [("flags", _u32), ("format", _u32), ("w", _int), ("h", _int), ("pitch", _int), ("pixels", _ptr)]


SetHint = _link("SetHint", _bool, _str, _str)
Init = _link("Init", _bool, _u32)
InitSubSystem = _link("InitSubSystem", _bool, _u32)
Quit = _link("Quit", None)
SetAppMetadata = _link("SetAppMetadata", _bool, _str, _str, _str)
CreateWindow = _link("CreateWindow", _ptr, _str, _int, _int, C.c_uint64)
DestroyWindow = _link("DestroyWindow", None, _ptr)
_surface_from = _link("CreateSurfaceFrom", C.POINTER(_Surface), _int, _int, _u32, _ptr, _int)
_set_icon = _link("SetWindowIcon", _bool, _ptr, C.POINTER(_Surface))
SetWindowFullscreen = _link("SetWindowFullscreen", _bool, _ptr, _bool)
SetWindowMinimumSize = _link("SetWindowMinimumSize", _bool, _ptr, _int, _int)
_display_of = _link("GetDisplayForWindow", _u32, _ptr)
_current_mode = _link("GetCurrentDisplayMode", C.POINTER(_Mode), _u32)
GetPrimaryDisplay = _link("GetPrimaryDisplay", _u32)
GetDisplayUsableBounds = _link("GetDisplayUsableBounds", _bool, _u32, C.POINTER(Rect))
GetWindowSize = _link("GetWindowSize", _bool, _ptr, C.POINTER(_int), C.POINTER(_int))
StartTextInput = _link("StartTextInput", _bool, _ptr)
StopTextInput = _link("StopTextInput", _bool, _ptr)
SetClipboardText = _link("SetClipboardText", _bool, _str)
GetClipboardText = _link("GetClipboardText", _ptr)
_free = _link("free", None, _ptr)
RaiseWindow = _link("RaiseWindow", _bool, _ptr)
SetWindowRelativeMouseMode = _link("SetWindowRelativeMouseMode", _bool, _ptr, _bool)
CreateRenderer = _link("CreateRenderer", _ptr, _ptr, _str)
GetRendererName = _link("GetRendererName", _str, _ptr)
SetRenderVSync = _link("SetRenderVSync", _bool, _ptr, _int)
GetRenderOutputSize = _link("GetRenderOutputSize", _bool, _ptr, C.POINTER(_int), C.POINTER(_int))
SetRenderDrawColor = _link("SetRenderDrawColor", _bool, _ptr, C.c_uint8, C.c_uint8, C.c_uint8, C.c_uint8)
RenderClear = _link("RenderClear", _bool, _ptr)
RenderPresent = _link("RenderPresent", _bool, _ptr)
RenderReadPixels = _link("RenderReadPixels", C.POINTER(_Surface), _ptr, _ptr)
DestroySurface = _link("DestroySurface", None, _ptr)
ConvertSurface = _link("ConvertSurface", C.POINTER(_Surface), _ptr, _u32)
CreateTexture = _link("CreateTexture", _ptr, _ptr, _u32, _int, _int, _int)
UpdateTexture = _link("UpdateTexture", _bool, _ptr, _ptr, _ptr, _int)
SetTextureBlendMode = _link("SetTextureBlendMode", _bool, _ptr, _u32)
SetTextureScaleMode = _link("SetTextureScaleMode", _bool, _ptr, _int)
RenderGeometryRaw = _link("RenderGeometryRaw", _bool, _ptr, _ptr, _ptr, _int, _ptr, _int, _ptr, _int, _int, _ptr, _int, _int)
PollEvent = _link("PollEvent", _bool, _ptr)
WaitEventTimeout = _link("WaitEventTimeout", _bool, _ptr, _int)
GetMouseNameForID = _link("GetMouseNameForID", _str, _u32)
GetKeyboardNameForID = _link("GetKeyboardNameForID", _str, _u32)
OpenGamepad = _link("OpenGamepad", _ptr, _u32)
CloseGamepad = _link("CloseGamepad", None, _ptr)
OpenAudioDevice = _link("OpenAudioDevice", _u32, _u32, C.POINTER(AudioSpec))
CloseAudioDevice = _link("CloseAudioDevice", None, _u32)
PauseAudioDevice = _link("PauseAudioDevice", _bool, _u32)
ResumeAudioDevice = _link("ResumeAudioDevice", _bool, _u32)
GetAudioDeviceFormat = _link("GetAudioDeviceFormat", _bool, _u32, C.POINTER(AudioSpec), C.POINTER(_int))
CreateAudioStream = _link("CreateAudioStream", _ptr, C.POINTER(AudioSpec), C.POINTER(AudioSpec))
DestroyAudioStream = _link("DestroyAudioStream", None, _ptr)
BindAudioStreams = _link("BindAudioStreams", _bool, _u32, C.POINTER(_ptr), _int)
PutAudioStreamData = _link("PutAudioStreamData", _bool, _ptr, _ptr, _int)
ClearAudioStream = _link("ClearAudioStream", _bool, _ptr)
FlushAudioStream = _link("FlushAudioStream", _bool, _ptr)
GetAudioStreamQueued = _link("GetAudioStreamQueued", _int, _ptr)
SetAudioStreamGain = _link("SetAudioStreamGain", _bool, _ptr, _f32)

INIT_AUDIO, INIT_VIDEO, INIT_GAMEPAD = 0x10, 0x20, 0x2000
FULLSCREEN, RESIZABLE, MAXIMIZED, HIGH_PIXEL_DENSITY = 0x1, 0x20, 0x80, 0x2000
PREMULTIPLIED, ABGR8888 = 0x10, 0x16762004
S16, SPEAKERS = 0x8010, 0xFFFFFFFF


class Key:
    A, C, D, E, F, H, I, L, M, N, O, P, Q, R, S, V, W = 4, 6, 7, 8, 9, 11, 12, 15, 16, 17, 18, 19, 20, 21, 22, 25, 26
    ONE, FOUR = 30, 33
    ENTER, ESCAPE, BACKSPACE, TAB, SPACE, MINUS, EQUALS = 40, 41, 42, 43, 44, 45, 46
    F1, F2, F3, F4, F5, F11, HOME, PAGE_UP, DELETE, END, PAGE_DOWN = 58, 59, 60, 61, 62, 68, 74, 75, 76, 77, 78
    RIGHT, LEFT, DOWN, UP = 79, 80, 81, 82
    PAD_MINUS, PAD_PLUS, PAD_ENTER = 86, 87, 88


PLAYER_KEYS = {Key.A, Key.D, Key.W, Key.S, Key.Q, Key.E, Key.LEFT, Key.RIGHT, Key.UP, Key.DOWN}
pads, _pads = {}, Pads()                                   # the open gamepads by number, and what is held on them
_keyboards = None                                          # reads keyboards one by one, on Windows


class Event:
    """One thing that happened. `device` tells which mouse, keyboard or gamepad it came from. For a mouse `button` is a
    number, for a gamepad ("pad", "pad up") a name, see gamepads.py."""
    __slots__ = ("kind", "device", "key", "repeat", "x", "y", "dx", "dy", "button", "clicks", "path")

    def __init__(self, kind, device=0, key=0, repeat=False, x=0.0, y=0.0, dx=0.0, dy=0.0, button=0, clicks=0, path=""):
        self.kind, self.device, self.key, self.repeat = kind, device, key, repeat
        self.x, self.y, self.dx, self.dy, self.button, self.clicks, self.path = x, y, dx, dy, button, clicks, path


_TYPES = {0x100: "quit", 0x210: "quit", 0x207: "resized", 0x20E: "focus", 0x20F: "blur", 0x300: "key", 0x301: "key up", 0x303: "text",
          0x400: "move", 0x401: "button", 0x402: "button up", 0x403: "wheel", 0x405: "unplugged", 0x306: "unplugged",
          0x650: "pad axis", 0x651: "pad", 0x652: "pad up", 0x653: "pad here", 0x654: "pad gone",
          0x1000: "drop", 0x1002: "drag", 0x1003: "drag end", 0x1004: "drag"}
_buffer = (C.c_uint8 * 128)()


def _read():
    get = lambda kind, at: kind.from_buffer(_buffer, at).value
    kind = _TYPES.get(get(_u32, 0))
    if kind is None:
        return None
    if kind in ("key", "key up"):
        return Event(kind, get(_u32, 20), key=get(_int, 24), repeat=bool(_buffer[37]))
    if kind == "move":
        return Event(kind, get(_u32, 20), x=get(_f32, 28), y=get(_f32, 32), dx=get(_f32, 36), dy=get(_f32, 40))
    if kind in ("button", "button up"):
        return Event(kind, get(_u32, 20), button=_buffer[24], clicks=_buffer[26], x=get(_f32, 28), y=get(_f32, 32))
    if kind == "wheel":
        return Event(kind, get(_u32, 20), dx=get(_f32, 24), dy=get(_f32, 28), x=get(_f32, 36), y=get(_f32, 40))
    if kind == "unplugged":
        return Event(kind, get(_u32, 16))
    if kind.startswith("pad"):
        return _pad(kind, get(_u32, 16), _buffer[20], get(C.c_int16, 24))
    if kind == "text":
        return Event(kind, path=(_str.from_buffer(_buffer, 24).value or b"").decode("utf-8", "replace"))
    if kind == "drop":
        data = _str.from_buffer(_buffer, 40).value
        return Event(kind, path=data.decode("utf-8", "replace") if data else "")
    return Event(kind)


def _pad(kind, pad, number, value):
    """A gamepad came, went, or something on it moved. Returns a list of events."""
    if kind == "pad here":
        if pad not in pads:
            pads[pad] = OpenGamepad(pad)                   # only an open one tells what is pressed
        return [Event(kind, pad)]
    if kind == "pad gone":
        if pads.get(pad):
            CloseGamepad(pads[pad])
        pads.pop(pad, None)
        found, end = _pads.forget(pad), [Event(kind, pad)]
    else:
        found, end = _pads.axis(pad, number, value) if kind == "pad axis" else _pads.button(pad, number, kind == "pad"), []
    return [Event("pad" if down else "pad up", p, button=name) for p, name, down in found] + end


def events(wait=0):
    """Everything that happened since the last call. With `wait`, sleeps up to that many milliseconds first."""
    found = []
    if wait and WaitEventTimeout(_buffer, wait):
        found.append(_read())
    while PollEvent(_buffer):
        found.append(_read())
    found = [e for group in found if group for e in (group if isinstance(group, list) else [group])]
    if _keyboards:                                         # Windows: the player keys come keyboard by keyboard
        found = [e for e in found if e.kind not in ("key", "key up") or e.key not in PLAYER_KEYS] + _keyboards.take()
        if any(e.kind == "blur" for e in found):
            _keyboards.held.clear()
    return found


def start(title):
    global _keyboards
    SetAppMetadata(title.encode(), VERSION.encode(), b"claudiosurf")
    SetHint(b"SDL_VIDEO_ALLOW_SCREENSAVER", b"0")
    SetHint(b"SDL_AUDIO_DEVICE_SAMPLE_FRAMES", b"512")    # small sound buffers, so the song clock is fine-grained
    SetHint(b"SDL_AUDIO_DEVICE_STREAM_ROLE", b"Game")
    if not Init(INIT_VIDEO):
        raise RuntimeError("SDL3 could not start: " + GetError().decode())
    InitSubSystem(INIT_GAMEPAD)                           # without it the game still works, only without gamepads
    if sys.platform == "win32":                            # its own place and icon in the taskbar, not Python's
        C.windll.shell32.SetCurrentProcessExplicitAppUserModelID(C.c_wchar_p(title))
    if sys.platform == "win32" and _keyboards is None:
        from .keyboards import Keyboards
        keyboards = Keyboards()
        if keyboards.listen(sdl3.library.SDL_SetWindowsMessageHook):
            _keyboards = keyboards


def set_icon(window, pixels):
    """pixels: (size, size, 4) bytes, red green blue opacity."""
    pixels = np.ascontiguousarray(pixels)
    surface = _surface_from(pixels.shape[1], pixels.shape[0], ABGR8888, pixels.ctypes.data, pixels.shape[1] * 4)
    if surface:
        _set_icon(window, surface)
        DestroySurface(surface)


def refresh_rate(window):
    """Pictures a second on the screen that the window is on, or 0 if unknown."""
    mode = _current_mode(_display_of(window))
    return mode.contents.refresh_rate if mode else 0.0


def pasted():
    """The text in the clipboard."""
    place = GetClipboardText()
    text = C.string_at(place).decode("utf-8", "replace") if place else ""
    _free(place)
    return text


def ask_files(window, on_chosen):
    sdl3.ask_files(window, ("mp3", "wav", "flac", "ogg"), on_chosen)


def screenshot(renderer):
    """The picture drawn so far, as an array of (height, width, 4) bytes. Used by the tests."""
    raw = RenderReadPixels(renderer, None)
    if not raw:
        raise RuntimeError(GetError().decode())
    good = ConvertSurface(raw, ABGR8888)
    s = good.contents
    data = np.ctypeslib.as_array(C.cast(s.pixels, C.POINTER(C.c_uint8)), (s.h, s.pitch)).copy()
    size = (s.h, s.w, 4)
    DestroySurface(good)
    DestroySurface(raw)
    return data[:, :size[1] * 4].reshape(size)
