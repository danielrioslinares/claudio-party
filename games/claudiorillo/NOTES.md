# Claudiorillo: notes

Read `NOTES.md` two folders up first. Written on 29 December 2026 from reading the code, not from the chat where the game was made. Correct it where it is wrong.

- Drawing game in Spanish and English, with the modes "Draw and guess" and "Broken sentence", and a paint studio. Proposal: https://claude.ai/artifact/FS41XdZa4ESqDuNK5oWQyw
- Version 0.3 (1 January 2027): Daniel's 0.2 (the text appears with the voice, votes from 1 to 5, stamps, mouse buttons for selections, protocol 2), with the search in the network, the router and saving from `common/`.
- Version 0.4 (1 January 2027, protocol 3): the common port and addresses, profiles with picture and ELO next to the names, matches are kept in the profile (`room.py`, `_match`).
- The launcher starts it with the shared Python. `Jugar.bat` starts it alone. The first start makes an environment in `%USERPROFILE%\.claudiorillo\venv`. Settings and statistics are in `%LOCALAPPDATA%\Claudiorillo`.
- `app.py` is the window, `ui.py` the widgets, `studio.py` and `engine.py` the painting, `room.py` the rules on the host, `net.py` the network, `store.py` what is saved, `words.py` the word list, `i18n.py` the texts.
- Network: the host runs the server. One JSON message per line over TCP, rooms on the LAN are found by UDP, the router is asked by UPnP (`common/net.py`, miniupnpc is gone). Not encrypted.
- `python -m claudiorillo.net` is a server without a window.
- `python test_claudiorillo.py` plays whole games: the rules, two computers, and every page of the window. With `CLAUDIORILLO_PICTURES=folder` it saves pictures.
- Version 0.5 (1 January 2027, protocol 4): talking while playing, see `NOTES.md` two folders up. Message `voice` in `net.py`, which passes it on without asking the room. In `app.py`: `company` opens and closes the microphone, `switches` are the two buttons in the bar, and who talks has a green ring (`portrait`). The artist can talk too: whether they give the word away is up to them.
- Version 0.6 (1 January 2027, protocol 5), all three at Daniel's request:
  - Text fields can be edited like in any other program (`field` and `_type` in `ui.py`): cursor with arrows, Home, End and mouse, selection, Ctrl with arrows, Backspace and Delete for whole words, Ctrl+A, C, X, V. The text tool of the studio is something else and has not changed.
  - In "Broken sentence" one has to say who wrote the sentence before drawing (`who_first` in `app.py`; the room refuses strokes and "Done" without it). It can be changed in the panel on the right. The clock runs meanwhile.
  - The drawing comes as soon as the voice has finished: every computer sends `heard`, and the room goes on when all have (`_on_heard` in `room.py`). `speech` is only the longest wait. The silence at the end of a recording is not waited for. Without a voice: time to read.
  - 15 seconds to vote, and the host cannot skip it. It ends before if everybody has voted, 4 s after the last vote (from before, not confirmed by him).
