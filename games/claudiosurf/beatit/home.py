"""The folder of this Windows user where songs, models and settings live. Only the standard library here."""
import os

from common.files import user_folder

NAME, BEFORE = "ClaudioSurf", "Beat-It"          # the game's name, and the one it had until version 0.3


def own_folder():
    """The first time, it takes over the folder with the old name, so that no song has to be analysed again."""
    new, old = user_folder(NAME), user_folder(BEFORE)
    if old.is_dir() and not new.exists():
        try:
            os.rename(str(old), str(new))
        except OSError:                          # the old game is still open: use its folder, and move it another time
            return old
    return new
