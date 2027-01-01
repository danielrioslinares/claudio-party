# ClaudioSurf: notes

Read `NOTES.md` two folders up first.

- The detailed notes (decisions, modules, tests, licences) are in the Claude project that was called "Beat-It", in the project file `claude/build-notes.md`. Read them before changing code, and keep them up to date.
- Where they name the folder `2026-12-27 Beat-It`, the game now lives in this folder.
- Version 0.28 (1 January 2027): addresses instead of join codes, profiles of Claudio Party (`App.owner`, `Seat.card`, `history.match`). 0.27 was 0.26 on top of `common/`. The version number is only in `beatit/__init__.py`.
- Version 0.29 (1 January 2027): talking while playing, see `NOTES.md` two folders up. `Session` in `online.py` opens and closes the microphone (`speak`, `quiet`) and passes the words on (`said`, `heard`), `App.voices` in `game.py` shows who talks, in one row at the top edge so that it never hides a block. `Link.send(..., spare=True)` leaves a message out if the other PC is behind.
- `common/` has what used to be here: SDL3.dll, Basic Pitch, the packed Python, drum and note detection, the search in the network, the router, safe saving. `listen.py`, `wire.py`, `sdl.py`, `start.py` and `paths.py` are thin layers on it.
- `ClaudioSurf.pyw` starts it. Songs, settings and scores are in `%LOCALAPPDATA%\ClaudioSurf`, so they are the same as before.
- Not copied: `.git`, the .mp3 files in `songs`, and the old .exe in `dist`. The repository is the one of Claudio Party, in the main folder, and so is the release tool. Don't create one here.
- Daniel writes wishes into `TODO.txt`. Read it when he mentions it.
