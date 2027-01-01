"""Windows only: reads the player keys of every keyboard separately.

SDL can say which keyboard a key came from, but it keeps one shared key state for all of them: when two
players hold the same key on two keyboards, it drops one player's releases. So the ten player keys are
taken straight from Windows' raw input, with a state per keyboard. Menu keys still come through SDL.
"""
import ctypes as C

from .sdl import Event, Key

RAW_INPUT, KEYBOARD, RELEASED, EXTENDED = 0x00FF, 1, 1, 2
KEYS = {(0x1E, 0): Key.A, (0x20, 0): Key.D, (0x11, 0): Key.W, (0x1F, 0): Key.S,               # by place, not by letter
        (0x10, 0): Key.Q, (0x12, 0): Key.E,
        (0x4B, 2): Key.LEFT, (0x4D, 2): Key.RIGHT, (0x48, 2): Key.UP, (0x50, 2): Key.DOWN}


class _Registration(C.Structure):
    _fields_ = [("page", C.c_ushort), ("usage", C.c_ushort), ("flags", C.c_uint32), ("window", C.c_void_p)]


class _Header(C.Structure):
    _fields_ = [("type", C.c_uint32), ("size", C.c_uint32), ("device", C.c_void_p), ("wparam", C.c_size_t)]


class _Raw(C.Structure):
    _fields_ = [("header", _Header), ("code", C.c_ushort), ("flags", C.c_ushort), ("reserved", C.c_ushort),
                ("vkey", C.c_ushort), ("message", C.c_uint32), ("extra", C.c_uint32), ("rest", C.c_uint8 * 64)]


class _Message(C.Structure):
    _fields_ = [("window", C.c_void_p), ("message", C.c_uint32), ("wparam", C.c_size_t), ("lparam", C.c_ssize_t),
                ("time", C.c_uint32), ("x", C.c_int32), ("y", C.c_int32)]


class Keyboards:
    def __init__(self):
        self.found, self.held, self.working = [], set(), False

    def listen(self, set_hook):
        """Asks Windows for raw keyboard input. `set_hook` is SDL's SetWindowsMessageHook."""
        user = C.WinDLL("user32", use_last_error=True)
        user.RegisterRawInputDevices.argtypes = [C.POINTER(_Registration), C.c_uint, C.c_uint]
        self._read = user.GetRawInputData
        self._read.argtypes = [C.c_void_p, C.c_uint, C.c_void_p, C.POINTER(C.c_uint), C.c_uint]
        self._read.restype = C.c_uint
        self._hook = C.CFUNCTYPE(C.c_bool, C.c_void_p, C.POINTER(_Message))(self._message)
        set_hook.restype, set_hook.argtypes = None, [C.c_void_p, C.c_void_p]
        set_hook(C.cast(self._hook, C.c_void_p), None)
        wanted = _Registration(1, 6, 0, None)                     # generic desktop, keyboard, follows the focus
        self.working = bool(user.RegisterRawInputDevices(C.byref(wanted), 1, C.sizeof(wanted)))
        return self.working

    def _message(self, _, message):
        try:
            if message.contents.message == RAW_INPUT:
                raw, size = _Raw(), C.c_uint(C.sizeof(_Raw))
                got = self._read(message.contents.lparam, 0x10000003, C.byref(raw), C.byref(size), C.sizeof(_Header))
                if got != 0xFFFFFFFF and raw.header.type == KEYBOARD:
                    self.heard((raw.header.device or 0) & 0xFFFFFFFF, raw.code, raw.flags)
        finally:
            return True                                           # SDL sees every message as usual

    def heard(self, device, code, flags):
        key = KEYS.get((code, flags & EXTENDED))
        if key is None:
            return
        if flags & RELEASED:
            self.held.discard((device, key))
            self.found.append(Event("key up", device, key=key))
        else:
            again = (device, key) in self.held
            self.held.add((device, key))
            self.found.append(Event("key", device, key=key, repeat=again))

    def take(self):
        found, self.found = self.found, []
        return found
