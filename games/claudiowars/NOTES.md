# ClaudioWars: notes

Read `NOTES.md` two folders up first. The first part was written on 29 December 2026 from the proposal and `LEEME.txt`, not from the chat where the game was made. Correct it where it is wrong.

- Tense shooter seen from above, played by ear. Prototype 0.3. Proposal: https://claude.ai/artifact/64ATzdpyBGFQnk19Zv5aVE
- The engine (`godot`, 160 MB) is copied here by the launcher the first time ClaudioWars is played. `Jugar.cmd` and `Crear exe.bat` look for it in this folder.
- `Crear exe.bat` (Daniel's, 31 December 2026) makes one `ClaudioWars.exe`. The first time it downloads the official template for Windows, 36 MB, and checks it.
- `juego/src`: `main.gd` start and menu, `client.gd` and `server.gd` the two sides, `net.gd` the network, `profile.gd` the profile of Claudio Party, `level.gd` the map, `actor.gd` and `figure.gd` the people, `audio.gd` the sound.
- A server without graphics: see `LEEME.txt`. Options `--server`, `--duelo`, `--sin-campanero`, `--port=47800`.
- `juego-0.1-copia`, the older version, was not copied. `juego/.godot` was not either. Without it the game does not start, so the launcher and `Jugar.cmd` run `--import` once.
- It is GDScript, so it can't use the Python code in `common/`. Two things are written a second time here and must change together with it: `net.gd` (port, question and answer of `common/net.py`) and `profile.gd` (files of `common/profile.py`).
- 0.3, 1 January 2027: same port and same way to connect as the other games (47800, UDP to play and TCP to say which game it is), the router is asked with Godot's `UPNP`, profiles. 0.2 can't play with 0.3.
- A match goes from when somebody comes in until somebody leaves, because the game has no end. `server.gd` counts (`count`, `tally`) and sends the match to both sides after each kill and every 5 seconds, so it is not lost if the host disappears. Under 20 seconds it does not count.
- 0.4, 1 January 2027: talking while playing. `voice.gd` has the microphone, the noise gate, ADPCM (no Opus: GDScript can't reach it) and the playing. The server decides who hears whom: `recv_voice` in `server.gd` uses `level.propagate`, like every other sound, so a voice comes weaker with distance, through the open door, and dulled by walls. It starts at 62 dB (`SOURCE`), is heard whole above 52 (3 m) and not at all below 34 (about 25 m outside). Direction: louder and up to 0.6 ms earlier in the nearer ear. The dead don't talk.
- The Campanero does not hear voices. He easily could: a call of `_ai_heard` in `recv_voice`. Not asked for yet.
- `-- --test=talk` checks it, `netbot` counts the voices between two real clients.
