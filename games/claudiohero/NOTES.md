# Claudio Hero: notes

Read `NOTES.md` two folders up first. Written on 29 December 2026 from reading the code, not from the chat where the game was made. Correct it where it is wrong.

- Guitar practice in the spirit of Guitar Hero: a tab scrolls past, and the game listens to the guitar.
- `Claudio Hero.pyw` starts it. The first start installs its own environment into `%LOCALAPPDATA%\ClaudioHero`. Songs are there too. Python 3.10 to 3.14, otherwise it fetches 3.12.
- Version 0.2 (1 January 2027): the note detection, SDL3 and saving come from `common/`. It no longer downloads SDL3.
- Version 0.3 (2 January 2027), at Daniel's request: a note outside the strings that stands for the chord. My choices: it is violet, in the strip above the top string, and as long as the same chord is played again (gaps under 2 s). It comes from the notes of the tab that start together (`chords` and `chord_name` in `tab.py`, drawn by `Stage._chords`), so it follows every edit. Two notes that are no fifth get their name from what else was heard there; if that gives none, the notes are shown (`C+E`). Names are as it sounds, with sharps only, like the names of the strings. Chords that are picked one note after another get no chord note.
- `python test_claudiohero.py` prepares a made-up song and plays it. The separation of the guitar (torch) is not part of it.
- `Claudio Hero.html` is the earlier version, for the browser.
- `claudio/app.py` is the window with the song list and the stage, `sdl.py` the link to SDL3, `sound.py` the sound, `listen.py` note detection (on `common/listen.py`), `tab.py` the tab, `prepare.py` the preparation of a song.
- It installs PyTorch and `demucs-infer` to remove the guitar. That is about 250 MB to download and 800 MB on the disk, so it is not in the .exe of Claudio Party: the game still installs it itself. There the Python has no pip, so it gets `uv` first (`UV` in `Claudio Hero.pyw`). ClaudioSurf avoided Demucs because the licence of its trained models is unclear, which matters if the games are sold.
