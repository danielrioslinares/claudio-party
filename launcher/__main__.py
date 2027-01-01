import sys
import traceback

from common import start

if __name__ == "__main__":
    try:
        from .games import find
        games = find()
        if not games:
            raise OSError("No games were found in the folder games")
        if start.single():
            from .single import play
            play(games[0])
        else:
            from .window import Window
            Window(games).run()
    except Exception:                                            # never just disappear
        told = traceback.format_exc()
        try:
            start.HOME.mkdir(parents=True, exist_ok=True)
            (start.HOME / "launcher error.txt").write_text(told, "utf-8")
        except OSError:
            pass
        start.complain("Claudio Party", "Something went wrong, and the launcher had to close. A game that is open goes on.\n\n" + told[-700:])
        sys.exit(1)
