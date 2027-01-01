"""Draws the icons: package/ClaudioParty.ico, and package/games/GAME.ico with the picture and the colour of each game. Then it
builds the small programs in front of the .exe of each game, package/games/GAME.exe, from tools/launcher/launcher.c.

    python tools/make_icon.py            (needs pygame-ce and ziglang)

Only needed for a new game, or after a change in launcher.c. A game without one gets the program of Claudio Party.
"""
import io
import pathlib
import struct
import subprocess
import sys

import pygame as pg

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from launcher import games
from launcher.window import Window

SIZES = (16, 24, 32, 48, 64, 128, 256)


def write(big, file):
    at, head, body = 6 + 16 * len(SIZES), struct.pack("<HHH", 0, 1, len(SIZES)), b""
    for side in SIZES:
        out = io.BytesIO()
        pg.image.save(pg.transform.smoothscale(big, (side, side)), out, "x.png")
        data = out.getvalue()
        head += struct.pack("<BBBBHHII", side % 256, side % 256, 0, 0, 1, 32, len(data), at + len(body))
        body += data
    file.write_bytes(head + body)


def tile(g):
    """A square of the game's picture in a frame of its colour."""
    s, picture = pg.Surface((1024, 1024), pg.SRCALPHA), pg.image.load(str(g.picture))
    side = int(picture.get_height() * 0.8)
    x = min(max(0, int(picture.get_width() * g.focus - side / 2)), picture.get_width() - side)
    inner = pg.Surface((864, 864), pg.SRCALPHA)
    inner.blit(pg.transform.smoothscale(picture.subsurface((x, (picture.get_height() - side) // 2, side, side)), (864, 864)), (0, 0))
    mask = pg.Surface((864, 864), pg.SRCALPHA)
    pg.draw.rect(mask, (255, 255, 255), mask.get_rect(), border_radius=120)
    inner.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MULT)
    pg.draw.rect(s, g.colour, s.get_rect(), border_radius=190)
    s.blit(inner, (80, 80))
    return s


if __name__ == "__main__":
    source, out = ROOT / "tools" / "launcher", ROOT / "package" / "games"
    out.mkdir(exist_ok=True)
    found = games.find()
    write(Window.icon(found, 1024), ROOT / "package" / "ClaudioParty.ico")
    for g in [None] + found:
        name, icon = (str(out / g.id), out / (g.id + ".ico")) if g else (str(ROOT / "package" / "ClaudioParty"), None)
        if g:
            write(tile(g), icon)
        rc = source / "made.rc"
        rc.write_text('1 ICON "{}"\n'.format((name + ".ico").replace("\\", "/")))
        try:
            subprocess.run([sys.executable, "-m", "ziglang", "cc", "-target", "x86_64-windows-gnu", "-Os", "-s", "-municode", "-Wl,--subsystem,windows"] + (['-DGAME=L"{}"'.format(g.name)] if g else [])
                           + ["launcher.c", "miniz.c", "made.rc", "-lcomctl32", "-lgdi32", "-o", name + ".exe"], cwd=str(source), check=True)
        finally:
            rc.unlink()
        print(name + ".exe")
