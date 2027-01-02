# Claudio Party

Daniel's games in one place: a launcher to pick a game, and shared code. Started on 29 December 2026. **Read this first, then the `NOTES.md` of the game you work on.**

## State, 1 January 2027

- `Claudio Party.pyw` opens the launcher. It starts all five games.
- `common/` holds the code that several games had in common. The games import it, there are no copies.
- **Since 1 January 2027 Daniel works only in this folder.** His last changes in the old folders beside this one (`2026-12-27 Beat-It`, `2026-12-28 Claudio Hero`, `2026-12-29 Claudio Wars`, `2026-12-29 Claudiorillo`, `2026-12-29 Cluno`) were brought over that day. Don't change those folders and don't delete them: that is for Daniel to do.
- `Remove leftovers.bat` deletes files that moved to `common/`, `tools/` or the main folder, and then itself. If it is gone, he has used it.
- **The number of the next release is the top heading of `CHANGELOG.md`** (since 0.4, before it was in `launcher/__init__.py`). Something new after a release needs a new heading with the next number. The launcher has no number of its own to raise: it gets that of the release in which it changed the last time.

| Folder | Game | Version | Built with | Start alone | Online |
|---|---|---|---|---|---|
| `games/claudiosurf` | Music game from .mp3 files | 0.29 | Python, SDL3 | `ClaudioSurf.pyw` | 12 PCs with 8 players each |
| `games/claudiohero` | Guitar practice | 0.3 | Python, SDL3 | `Claudio Hero.pyw` | no |
| `games/claudiorillo` | Draw and guess, and ten more modes | 0.7, protocol 6 | Python, pygame-ce (SDL2) | `Jugar.bat` | 10 |
| `games/cluno` | Card game with cheating | 0.14, protocol 11 | Python, PySDL2 (SDL2) | `Start Cluno.bat` | 8 |
| `games/claudiowars` | Top-down stealth shooter | 0.4 | Godot 4.8 | `Jugar.cmd` | 2 |

## Playing online: the same in every game

- One port for all: **47800** TCP (and UDP for ClaudioWars). The search in the network is UDP 47801. Never add another port.
- Friends type only the address of the host (`83.45.1.2`, or `83.45.1.2:47803` if the port is another one). No codes, no port fields. The router is asked as soon as somebody hosts.
- Every host answers `ClaudioParty?` on TCP 47800 with one line of JSON that says which game it is (`net.about`, `net.ask`). That is how the launcher starts the right game for "Join a friend". Keep that line stable, also when a game changes its own messages.
- The launcher tells a game what to do through `CLAUDIO_GO` (`host` or `join ADDRESS`, read it with `net.wish()`) and who plays through `CLAUDIO_PROFILE`.
- A game raises its version or protocol number when its messages change. Different versions refuse each other with a sentence that says so.

## Talking while playing

- Decided by Daniel (1 January 2027): voice in all games, always on, and by distance in ClaudioWars. Claudio Hero is not played online, so it has none.
- `common/voice.py` does it for the Python games: microphone and loudspeakers through SDL3 (beside SDL2 in Claudiorillo and Cluno), Opus through `common/opus.dll`, 40 ms in a packet, 3 KB a second for each person who talks. A noise gate learns how loud the room is, so silence is not sent. Quiet voices are raised.
- It travels through the connection of the game, as one more message, and the host passes it on. So there is no other port. The host checks it (`voice.fits`, and a `voice.Limit` for each person) and leaves it out for who is behind. TCP means that a bad connection makes gaps: then it drops what comes more than 0.4 s late.
- The microphone is opened when somebody else is in the game and closed when nobody is. F4: own microphone, F5: voices of the others, in all games, kept in `%LOCALAPPDATA%\ClaudioParty\voice.json` (ClaudioWars: in its own settings).
- There is no echo cancelling: without headphones the others hear themselves, and in ClaudioSurf the song too. While somebody else is heard, the gate only asks for 6 dB more.
- `voice.Clicks` takes the clicks of the mouse out of the own voice, for games that ask for it (`Voice(send, mouse=True)` and `talk.clicked()`, so far only Cluno). Only what swings like a voice opens the gate, and for 0.35 s after a button moved, short knocks are made as quiet as what is around them. It costs 40 ms of delay and no library. Tried with 40 recordings of mice (ESC-50, not in this folder: its licence forbids selling) and with spoken words: in 32 of them nothing was sent any more. The setting is `clicks` in `voice.json`.
- `opus.dll` is libopus 1.3.1 for 64 bits, from the package discord.py 2.7.1 (BSD licence, `package/licences/Opus.txt`).
- Tests: `python tests/check_voice.py`, with sound files as microphone and loudspeakers. **Never tried with a real microphone or on Windows yet.**

## Profiles, statistics, ELO

- `common/profile.py` explains the files. They are in `%LOCALAPPDATA%\ClaudioParty\profiles` and never leave the PC. ClaudioWars has its own small version in `juego/src/profile.gd`.
- In a game every PC sends its `card` (id, name, ELO, picture of 48 x 48). At the end the host sends the same match to all, and each PC keeps it for its own profiles (`profile.keep`). The names in `stats` are shown as they are, so write them for people.
- ELO: starts at 1000, moves by at most 40 in the first ten matches and 24 after that, with several players the average of a duel against each one. Only against people with a profile, only if the match is `ranked`. It is counted from the matches, never stored as the truth.
- Ranked: Cluno, all modes of Claudiorillo with points (not Cartoon, Tale and Many hands), versus and hot potato in ClaudioSurf, duels in ClaudioWars (with its whole weight once the two shot each other down 5 times).
- Hours come from the launcher, which notes how long each game is open (`games.Hours`).
- **Balancing:** matches played from this folder are also copied to `history/COMPUTER.jsonl`, without pictures. `python tools/balance.py` shows for each game what goes together with winning. Games add what helps to `about` and `stats`.

## The launcher

- `launcher/games.py` reads every `games/*/game.json`. A new game needs that file and a picture of 1600 x 900, nothing else. The fields are explained at the top of `games.py`.
- `launcher/door.py` has the pages for signing in and joining, `stats.py` the statistics, `photo.py` the pictures, `page.py` what the pages share.
- `launcher/window.py` is the window (pygame-ce). It minimises while somebody plays and comes back when the game ends. If a game fails, it shows the last lines of its log.
- Every game stays a program of its own, because SDL2, SDL3 and Godot do not mix in one program.
- Claudio Hero made its own environment with the Python that opened it, and would install everything again with another one. So the launcher passes on that Python (`CLAUDIO_PYTHON`).
- Godot is too large for Claude to copy to the PC (160 MB). The first time, the launcher copies it from the old folder of ClaudioWars into `games/claudiowars/godot`. It also lets Godot read the project once (`--import`), without which the game does not start.
- Logs and the packed Python are in `%LOCALAPPDATA%\ClaudioParty`.

## common/

| File | What it does | Used by |
|---|---|---|
| `files.py` | saving without losing anything, folders of the user | all Python games, launcher |
| `fetch.py` | downloads that go on where they broke off and check what arrives | launcher, Surf, Hero |
| `net.py` | the port, addresses, which game is open where, the router (UPnP), one JSON message per line | Surf, Rillo, Cluno, launcher |
| `profile.py` | profiles, cards, matches, ELO, statistics | all but Hero, launcher |
| `listen.py`, `data/` | drum hits, notes (Basic Pitch) and the beat | Surf, Hero |
| `sdl3.py`, `SDL3.dll` | finds SDL3 and links it, file dialog, messages | Surf, Hero, Cluno, `voice.py` |
| `voice.py`, `opus.dll` | talking while playing | Surf, Rillo, Cluno |
| `start.py`, `runtime/` | the packed Python 3.12 with its libraries, and starting a program with it | launcher, Surf; Rillo and Cluno through the launcher |

- A game finds `common/` through three lines in its own `__init__.py`.
- Adding is fine. Changing something that exists means running the tests of every game that uses it:
  - `python tests/check_common.py` and `python tests/check_launcher.py`, `python tests/check_voice.py` for the voices, and `python tests/check_downloads.py` if it has to do with downloads or the .exe
  - Surf: `python tests/check_*.py` in its folder, at least listen, online, scores, songs_and_stones
  - Hero: `python test_claudiohero.py`. Rillo: `python test_claudiorillo.py`. Cluno: `python -m unittest`
- Raise `VERSION` in `start.py` when a file in `runtime/` changes. No file above 25 MB, or Claude can't copy it.
- Left apart on purpose: the windows and drawing (each game has its own style, and SDL2 and SDL3 differ), ClaudioSurf's connection (binary, with a common clock and song files), the servers and rules, the two sound players, ClaudioWars (GDScript).

## Decided by Daniel

- The name is Claudio Party, and inside it one picks the game.
- All games live in this folder, one folder each under `games/`, and are managed only from here.
- **One GitHub repository for everything** (1 January 2027). He creates and publishes it with `Release tool.pyw`. Songs, `history/`, the Godot engine and `dist/` stay out (`.gitignore`).
- Players sign in with a profile that is saved on the computer, with picture, hours, people, ELO for each game. All games except Claudio Hero are played online through the IP of the host, with one port and the same steps.
- Shared code is used by all games instead of copied, and one launcher starts them.

## One .exe for friends, and GitHub

- `Release tool.pyw` builds, commits, pushes and publishes, one button per step. `tools/release.py` does the work, `tools/portable.py` builds.
- **Only what has changed is built and uploaded** (at Daniel's request, 2 January 2027). `dist/` gets `ClaudioParty-VERSION.exe` (39 MB: launcher, the parts of `common/` that it needs, Python), one `GAME-CONTENT.zip` per game, `common-CONTENT.zip` and `games.json`. The launcher downloads a game when somebody plays it.
- `games.json` is in every release and says in which release each file is, with size and SHA-256. The launcher reads it from the newest release (`launcher/news.py`), so a new game reaches friends without a new launcher. An unchanged game stays in the older release, an unchanged launcher goes into the new one as the same file. `portable.build` asks GitHub what is there already. **So delete old releases only with Delete releases in the release tool** (at his request, 2 January 2027), never on the website: the tool first moves what the newest release still needs into it. The tags stay. GitHub has no limit for all releases together, only 2 GB per file. The start command and the texts of a game come from `games.json` too; its picture and its place are in the launcher.
- Without internet: the last `games.json` that was seen, then the one from the build (`launcher/packs.json`), and an older version of a game that is still on the PC. Next to the .exe it counts too, if it is not older.
- Older versions in `dist` and `dist/games` are deleted when a newer one is built (at his request), and so are those on the PCs of friends.
- After publishing, the tool downloads the list without a sign-in and says whether friends can get everything. Reason: of 0.3 only the tag reached GitHub, and its launcher found no games (error 404).
- So the repository has to be **public** for friends to download anything. The .exe has no key to a private one, and must never get one.
- CONTENT is a hash of the files in the game. The same game keeps its name, and friends don't download it again with a new version.
- On the friend's PC a game is in `%LOCALAPPDATA%\ClaudioParty\games\GAME-CONTENT` and the shared code in `games\common-CONTENT`. That is why the launcher tells the game where `common/` is (`CLAUDIO_COMMON`), and the first lines of each game's `__init__.py` look there. A change in `common/` is one download of 1.6 MB for everybody, and a new launcher only if the launcher uses that file.
- A new packed Python (`common/runtime`) needs a new launcher: an older one keeps its older games and asks for the update.
- Godot comes from its makers on GitHub, with a fixed SHA-512 (`GODOT` in `launcher/games.py`), into `godot-4.8`. Claudio Hero installs its PyTorch itself; from the .exe it uses `uv` for that, because the packed Python has no pip.
- A pack that lies next to the .exe is used instead of the internet (`fetch.near`). So `dist/` can be tried before anything is published, and copied to a USB stick.
- `package/ClaudioParty.exe` is the small program in front, from `tools/launcher/launcher.c`. It unpacks into `%LOCALAPPDATA%\ClaudioParty\app-...`.
- A new game has to be added to `GAMES` in `tools/portable.py` and in `common/profile.py`. `tests/check_downloads.py` notices if it is forgotten.
- **Newer versions** (at his request, 2 January 2027): if `games.json` names a newer launcher, the launcher asks whether to open the download page. 0.3 compares the tag of the release instead, and 0.1 and 0.2 don't ask at all. The .exe files of the single games don't ask either.
- **Build all .exe** in the release tool (`portable.build_all`, or `python tools/portable.py`; at his request, 1 January 2027) also makes `dist/games/GAME-VERSION.exe`, each game alone without the launcher. It compares content, not only the version: the last 48 bytes of every .exe hold an ID made from the game, the files of `common/` that it imports (`portable.parts_of_common`), the packed Python and the program in front (`portable.mark`, `portable.alone`). What matches is left alone. A change in `launcher/games.py`, `single.py` or `__main__.py` makes all five old. They are not uploaded by Publish release.
- The version in the name comes from the game: `VERSION` or `__version__` in its `__init__.py`, or `config/version` in `project.godot`. Raise it there when a game changes.
- Such an .exe has `launcher/single.txt` inside, so `launcher/__main__.py` runs `launcher/single.py` instead of the window. Profile and hours are the same. ClaudioWars carries the engine from `games/claudiowars/godot`; without that file it is reported and the others are still built.
- Programs in front: `package/games/GAME.exe`, with the icon and the name of the game, made by `tools/make_icon.py`. The ID begins with the program (`party-`, `cluno-`...), so each one only tidies up its own old `app-...` folders.
- A new game needs a line in `GAMES` of `tools/portable.py`, then run `tools/make_icon.py`.
- The older builders of the single games still work (`Build portable.bat`, `Build Cluno exe.bat`, `Crear_exe.bat`, `Crear exe.bat`).

## Open

- Whether friends stay in one room between games: connect once in the launcher, and the host picks one game after the other. The port, the profiles and the cards are ready for it.
- A server for finding each other without addresses. Not wanted so far.

## Rules for the chats

- One chat works in one game's folder. Don't edit another game's folder.
- Several chats may work at the same time, and OneDrive syncs this folder between two PCs. Read a file again before you change it.
- Write decisions into the game's `NOTES.md`, because other chats cannot see yours.
- Daniel might sell the games. Check the licence before adding a library, model, font or sound. pygame-ce is LGPL 2.1, so keep it as a separate library.
