# Cluno: notes

Read `NOTES.md` two folders up first. Written on 29 December 2026 from reading the code, not from the chat where the game was made. Correct it where it is wrong.

- Hand-drawn card game for 2 to 32 players, with allowed cheating. Rules and files are in `README.md`. Style proposal: https://claude.ai/artifact/H8pe3gkWZPrjPAguvxGABu
- It moved from pygame-ce to PySDL2 on 29 December 2026. The pygame version was not copied here; it is in `backup pygame version` in the old folder.
- Brought over on 1 January 2027: Daniel's version with protocol 3 (`auto.py` finds tables and opens the router, `looks.py` makes characters of nine parts, stacking, hiding cards by dragging, accusing at any time). It stood on `common/net.py` from then on.
- Protocol 4 (1 January 2027): the common port and addresses, profiles, and matches with numbers for each player (`rules.py`, `count`; `server.py`, `finish`). `auto.py` is gone, `common/net.py` does all of it.
- The launcher starts it with the shared Python. `Start Cluno.bat` starts it alone. Settings are in `.cluno.json` in the user's folder.
- `python play.py --server` hosts without a window. One JSON message per line over TCP. Not encrypted.
- `python -m unittest` runs the tests. All 33 pass on Linux. `Window.test_as_host` plays at random against the clock and failed now and then on a busy PC, also before `common/`.
