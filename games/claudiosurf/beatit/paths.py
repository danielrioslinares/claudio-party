"""Where songs, models and settings live: where BEATIT_HOME says (start.py sets it), else in the game's own folder."""
import os
import pathlib
import platform
import tempfile

from common.files import move, read_json, write_json          # the other modules take them from here

from .home import own_folder

HOME = pathlib.Path(os.environ.get("BEATIT_HOME") or pathlib.Path(__file__).resolve().parents[1])


def _writable(folder):
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def _base():
    if _writable(HOME / "songs"):
        return HOME
    # The game folder is read-only (for example inside Program Files), so use the user's own folder
    return own_folder()


BASE = _base()


def songs():
    return BASE / "songs"


def models():
    return BASE / "models"


def settings():
    return BASE / "settings.json"


def scores():
    return BASE / "scores.json"


def history():
    return BASE / "history.jsonl"


def history_copy():
    """Where a copy of the history goes: next to the game when it runs from its own folder, one file for each computer."""
    root = pathlib.Path(__file__).resolve().parents[1]
    if BASE != own_folder() or not (root / "ClaudioSurf.pyw").exists():
        return None
    return root / "history" / ("".join(c for c in platform.node() if c.isalnum() or c in "-_") + ".jsonl")
