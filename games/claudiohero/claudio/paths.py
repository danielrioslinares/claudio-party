"""Where songs live: outside OneDrive, because every song is about 60 MB. Only the standard library here."""
import os
import pathlib

from common.files import read_json as read, user_folder, write_json as write          # the other modules take them from here

BASE = pathlib.Path(os.environ.get("CLAUDIO_HERO_HOME") or user_folder("ClaudioHero"))
SONGS = BASE / "songs"
SONGS.mkdir(parents=True, exist_ok=True)
