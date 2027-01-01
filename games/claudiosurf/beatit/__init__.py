"""ClaudioSurf."""
import os
import pathlib
import sys

# common/, the code that all games share: two folders up, inside a finished .exe, or where the launcher says
places = (*pathlib.Path(__file__).resolve().parents[1:4], pathlib.Path(os.environ.get("CLAUDIO_COMMON", "-")))
sys.path += [str(up) for up in places if (up / "common" / "__init__.py").is_file()][:1]
VERSION = "0.29"                                 # the only place to change it: the game and the release tool read it here
