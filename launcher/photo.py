"""Profile pictures: choosing a file, turning it upright, cutting a square out of it, and the small version for the games."""
import base64
import os
import pathlib
import struct

import pygame as pg

from common.profile import SIDE

KINDS = "*.jpg;*.jpeg;*.png;*.webp;*.gif;*.bmp"
COLOURS = ((47, 125, 255), (232, 84, 150), (47, 158, 98), (255, 138, 61), (130, 92, 214), (28, 158, 168), (196, 78, 62), (196, 120, 52))


def ask():
    """Lets the player choose a file in the window that Windows has for it. None if they closed it, or on other systems."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes as w

    class Question(ctypes.Structure):                            # OPENFILENAMEW
        _fields_ = [("size", w.DWORD), ("owner", w.HWND), ("instance", w.HINSTANCE), ("filter", w.LPCWSTR), ("own_filter", w.LPWSTR), ("most_own", w.DWORD),
                    ("index", w.DWORD), ("file", w.LPWSTR), ("most", w.DWORD), ("title", w.LPWSTR), ("most_title", w.DWORD), ("folder", w.LPCWSTR),
                    ("caption", w.LPCWSTR), ("flags", w.DWORD), ("offset", w.WORD), ("extension", w.WORD), ("default", w.LPCWSTR), ("data", w.LPARAM),
                    ("hook", ctypes.c_void_p), ("template", w.LPCWSTR), ("reserved", ctypes.c_void_p), ("reserved2", w.DWORD), ("more", w.DWORD)]
    room = ctypes.create_unicode_buffer(4096)
    q = Question(owner=pg.display.get_wm_info().get("window"), filter="Pictures\0" + KINDS + "\0", file=ctypes.cast(room, w.LPWSTR), most=4096,
                 folder=str(pathlib.Path.home() / "Pictures"), caption="Choose your picture", flags=0x1000 | 0x8 | 0x80000)          # must exist, keep the folder, new look
    q.size = ctypes.sizeof(q)
    return room.value if ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(q)) else None


def turned(path):
    """How a phone held the camera: the number that it wrote into the file, from 1 (upright) to 8."""
    with open(path, "rb") as file:
        data = file.read(1 << 17)
    at = data.find(b"Exif\0\0")
    try:
        if data[:2] != b"\xff\xd8" or at < 0:
            return 1
        data = data[at + 6:]
        way = "<" if data[:2] == b"II" else ">"
        first = struct.unpack_from(way + "I", data, 4)[0]
        for n in range(struct.unpack_from(way + "H", data, first)[0]):
            tag, _, _, value = struct.unpack_from(way + "HHIH", data, first + 2 + 12 * n)
            if tag == 0x0112:
                return value if 1 <= value <= 8 else 1
    except struct.error:
        pass
    return 1


def load(path):
    """The picture, upright and not larger than it has to be. Raises pygame.error or OSError."""
    s, turn = pg.image.load(path), turned(path)
    k = max(1024 / max(s.get_size()), 300 / min(s.get_size()))
    if k < 1:
        s = pg.transform.smoothscale(s.convert_alpha(), (round(s.get_width() * k), round(s.get_height() * k)))
    s = pg.transform.rotate(s, {3: 180, 4: 180, 5: -90, 6: -90, 7: 90, 8: 90}.get(turn, 0))
    s = pg.transform.flip(s, True, False) if turn in (2, 4, 5, 7) else s
    full = pg.Surface(s.get_size())
    full.fill((255, 255, 255))
    full.blit(s, (0, 0))
    return full


class Cut:
    """A square out of a picture, which the player moves and resizes."""

    def __init__(self, picture):
        self.picture, (self.w, self.h) = picture, picture.get_size()
        self.size = min(self.w, self.h)
        self.x, self.y = (self.w - self.size) / 2, (self.h - self.size) * 0.25        # faces are rather at the top

    def move(self, dx, dy):
        """In parts of the square."""
        self.x = min(max(0, self.x - dx * self.size), self.w - self.size)
        self.y = min(max(0, self.y - dy * self.size), self.h - self.size)

    def zoom(self, k):
        new = min(max(min(self.w, self.h) / 6, self.size / k), min(self.w, self.h))
        self.x, self.y, self.size = self.x + (self.size - new) / 2, self.y + (self.size - new) / 2, new
        self.move(0, 0)

    def square(self, side):
        n = max(1, int(self.size))
        return pg.transform.smoothscale(self.picture.subsurface((min(int(self.x), self.w - n), min(int(self.y), self.h - n), n, n)), (side, side))


def small(square):
    """The picture as it travels to the other PCs."""
    return base64.b64encode(pg.image.tobytes(pg.transform.smoothscale(square, (SIDE, SIDE)), "RGB")).decode("ascii")


def face(text):
    """The other way round. None if there is no picture."""
    data = base64.b64decode(text) if text else b""
    return pg.image.frombytes(data, (SIDE, SIDE), "RGB") if len(data) == 3 * SIDE * SIDE else None


def colour(who):
    """For somebody without a picture, always the same one."""
    return COLOURS[int(who[:8] or "0", 16) % len(COLOURS)]


def leaning(picture, size, lean):
    """Cut with the same slant as the panels of the games."""
    w, h = size
    out = pg.transform.smoothscale(picture, (w, h)).convert_alpha()
    mask = pg.Surface((w * 3, h * 3), pg.SRCALPHA)
    mask.fill((255, 255, 255, 0))
    pg.draw.polygon(mask, (255, 255, 255), [(lean * 3, 0), (w * 3, 0), ((w - lean) * 3, h * 3), (0, h * 3)])
    out.blit(pg.transform.smoothscale(mask, (w, h)), (0, 0), special_flags=pg.BLEND_RGBA_MULT)
    return out


def cover(picture, size):
    """As much of a square picture as fits into another shape, without stretching it."""
    w, h = size
    k = max(w / picture.get_width(), h / picture.get_height())
    big = pg.transform.smoothscale(picture, (max(w, round(picture.get_width() * k)), max(h, round(picture.get_height() * k))))
    return big.subsurface(((big.get_width() - w) // 2, (big.get_height() - h) // 2, w, h))
