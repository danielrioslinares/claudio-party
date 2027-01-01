r"""Builds the game as one file for other people: dist\ClaudioSurf-VERSION.exe

    python tools/portable.py

A double-click on that file plays the game, on any Windows PC, without installing anything. It is package\ClaudioSurf.exe,
the program in tools\launcher, with a zip of the game behind it. It needs nothing but Python to build.
"""
import hashlib
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMMON = ROOT.parents[1] / "common"                            # the code that all games of Claudio Party share
PACKS = ("python-windows-1.zip", "python-windows-2.zip")       # the third one has libraries that this game does not use
DIST = ROOT / "dist"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)            # no black windows


class Problem(Exception):
    """Something that the person in front of the screen has to know."""


def version():
    return re.search(r'VERSION = "([^"]+)"', (ROOT / "beatit" / "__init__.py").read_text("utf-8")).group(1)


def results():
    """The files that a build makes, whether they are there or not."""
    return [DIST / "ClaudioSurf-{}.exe".format(version())]


def current():
    """The files of the last build, if nothing has changed since. Else none."""
    made = [f for f in results() if f.exists()]
    parts = [f for folder in (ROOT / "beatit", ROOT / "package", COMMON) for f in folder.rglob("*") if f.is_file() and "__pycache__" not in f.parts]
    return made if made and min(f.stat().st_mtime for f in made) >= max(f.stat().st_mtime for f in parts) else []


def gather(folder):
    """Puts everything that the game consists of into this folder."""
    packs = [COMMON / "runtime" / name for name in PACKS]
    for file in packs + [COMMON / "SDL3.dll", COMMON / "data" / "basic_pitch.onnx"]:
        if not file.exists():
            raise Problem("This file is missing: {}".format(file))
    for file in packs:
        with zipfile.ZipFile(str(file)) as pack:
            pack.extractall(str(folder / "python"))
    for source, name in ((ROOT / "beatit", "beatit"), (COMMON, "common")):
        shutil.copytree(str(source), str(folder / name), ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "runtime"), copy_function=shutil.copyfile)
    shutil.copyfile(str(ROOT / "package" / "ClaudioSurf.ico"), str(folder / "ClaudioSurf.ico"))
    (folder / "licences").mkdir()
    for file in [ROOT / "package" / "README.txt"] + sorted((ROOT / "package" / "licences").glob("*.txt")):
        text = file.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        (folder / file.relative_to(ROOT / "package")).write_bytes(text)


def build(say=print):
    """Returns the files it made."""
    number, (single,) = version(), results()
    DIST.mkdir(exist_ok=True)
    launcher = (ROOT / "package" / "ClaudioSurf.exe").read_bytes()
    with tempfile.TemporaryDirectory(prefix="ClaudioSurf ") as work:             # not in dist, or OneDrive would upload thousands of files
        folder, archive = pathlib.Path(work) / "ClaudioSurf", pathlib.Path(work) / "game.zip"
        folder.mkdir()
        say("Gathering the files of ClaudioSurf " + number)
        gather(folder)
        say("Packing " + single.name)
        with zipfile.ZipFile(str(archive), "w", zipfile.ZIP_DEFLATED, compresslevel=9) as pack:
            for file in sorted(folder.rglob("*")):
                if file.is_file():
                    pack.write(str(file), file.relative_to(folder).as_posix())
        game, half = archive.read_bytes(), single.with_suffix(".part")
        name = "{}-{}".format(number, hashlib.sha256(game).hexdigest()[:10]).encode("ascii")          # another game gets another folder
        half.write_bytes(launcher + game + struct.pack("<Q8s32s", len(game), b"CLSURF01", name))
        os.replace(str(half), str(single))
    say("{}  {:.0f} MB".format(single, single.stat().st_size / 1e6))
    return [single]


if __name__ == "__main__":
    try:
        build()
    except (Problem, OSError) as problem:
        print("\nThis did not work: {}".format(problem))
        sys.exit(1)
