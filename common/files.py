"""Saving without losing anything, and where a game keeps its things. Only the standard library here."""
import json
import os
import pathlib
import sys
import time


def user_folder(name):
    """The folder of this user for the things of a game: outside OneDrive, where songs would be copied around."""
    home = pathlib.Path.home()
    if os.environ.get("LOCALAPPDATA"):
        return pathlib.Path(os.environ["LOCALAPPDATA"]) / name
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / name
    return home / ".local" / "share" / name.lower()


def move(source, target):
    """Renames a file or folder. On Windows a virus scanner may hold new files for a moment, so it tries for a while."""
    for attempt in range(40):
        try:
            return os.replace(str(source), str(target))
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.25 if attempt > 3 else 0.05)


def read_json(path, default):
    """What is in the file. If it is missing, broken or something else than expected: default."""
    try:
        found = json.loads(pathlib.Path(path).read_text("utf-8"))
    except (OSError, ValueError, RecursionError):
        return default
    return found if default is None or isinstance(found, type(default)) else default


def write_json(path, data, indent=None):
    """Never leaves half a file behind: either the new one is there, or still the old one."""
    path = pathlib.Path(path)
    if path.exists() and not path.is_file():
        raise OSError("{} is not a file".format(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name("{}.{}.part".format(path.name, os.getpid()))
    part.write_text(json.dumps(data, ensure_ascii=False, indent=indent, separators=None if indent else (",", ":")), "utf-8")
    try:
        move(part, path)
    except OSError:
        part.unlink()
        raise
