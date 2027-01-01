"""Starts the game from a .pyw file, with whatever Python 3 opened it. common/start.py brings the Python that plays it.

Songs, models and settings live in %LOCALAPPDATA%\\ClaudioSurf, because the game's folder may be synchronised (OneDrive) and
they are large. Only the standard library here.
"""
import os
import pathlib

from common import start as common

from .home import own_folder

ROOT = pathlib.Path(__file__).resolve().parents[1]


def start(module, arguments=()):
    home = pathlib.Path(os.environ.get("BEATIT_HOME") or own_folder())
    common.start("ClaudioSurf", ROOT, ["-m", module] + list(arguments), home / "start.log", {"BEATIT_HOME": str(home)}, home / "last error.txt")
