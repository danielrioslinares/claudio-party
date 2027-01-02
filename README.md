# Claudio Party

Five games in one window. Sign in with a name and a picture, choose a game, play alone or with friends.

| Game | What it is | Players |
| --- | --- | --- |
| ClaudioSurf | Your own songs become the track, and every block is a note | alone, together on one PC, online |
| Claudio Hero | Turns any song into a guitar tab and helps you learn it | you and your guitar |
| ClaudioWars | A shooter seen from above, in the dark, played by ear | 1 or 2, online |
| Claudiorillo | Draw and guess, or pass a sentence around | 2 to 10, online |
| Cluno | A card game where cheating is allowed, as long as nobody sees it | 2 to 8, online |

## Play

Download the newest `ClaudioParty-….exe` under **Releases** and double-click it, on any Windows PC. Nothing is installed. Windows may warn that it does not know the program, because it is not signed. The .zip files next to it are not needed: the launcher downloads each game by itself the first time you play it. New versions of the games arrive by themselves. When there is a newer launcher, it says so and opens this page for you.

| Game | Downloads the first time |
| --- | --- |
| ClaudioSurf, Claudiorillo, Cluno | less than 1 MB each. ClaudioSurf gets another 180 MB with the first song |
| ClaudioWars | 80 MB, most of it is the Godot engine |
| Claudio Hero | about 250 MB, most of it is PyTorch. It takes 800 MB on the disk |

For a PC without internet, put everything from the folder `dist` next to the .exe. That works for all games but Claudio Hero, and ClaudioWars also needs [this file](https://github.com/godotengine/godot/releases/download/4.8-stable/Godot_v4.8-stable_win64.exe.zip).

## Play online

One of you chooses a game and clicks **Host**. The game shows an address, for example `83.45.1.2`. The others click **Join a friend** and type it. It finds out by itself which game is open there. In the same network the game is in the list already.

The host's router has to let the others in. The games ask it to (UPnP). If it can't do that, open port 47800 in the router by hand, for TCP and UDP, once for all games. If your provider shares your address with other homes, use a virtual network like Tailscale.

You can talk while you play, in all games with others. Your microphone is open as soon as somebody else is in the game. **F4** turns it off and on, **F5** the voices of the others, and the games remember it. In ClaudioWars you only hear who is near. Use headphones: otherwise the others hear themselves, and your music, through your microphone.

What goes over the network, the voices too, is not encrypted, and whoever has the address can join.

## Profiles

Your profile stays on your PC, in `%LOCALAPPDATA%\ClaudioParty\profiles`. In a match, the others get to see your name, picture, and ELO. The ELO starts at 1000 and moves when you play against others who have a profile too. Matches alone, with computers only, or together against the game don't count.

## Run it from the source

Double-click `Claudio Party.pyw`. Any Python from 3.8 will do: the first start unpacks an own Python with all libraries from `common/runtime` into `%LOCALAPPDATA%\ClaudioParty`.

The launcher downloads the engine of ClaudioWars, which is too large for this repository, the first time you play it.

| Folder | What is in it |
| --- | --- |
| `launcher` | the window where you choose a game, profiles and statistics |
| `common` | what the games share: network, profiles, sound analysis, Python for Windows |
| `games` | one folder for each game |
| `dist` | made by **Build all .exe** in `Release tool.pyw`: the launcher, and in `dist/games` each game as one .exe of its own. Only what does not match the code is built again. Not on GitHub |
| `tests`, `tools` | checks, and the scripts that build the .exe and the packs of the games, and publish them |
| `package` | what goes into the .exe, with the licences |

`NOTES.md` has the details for whoever works on it.

## Licences

The licences of everything the games use are in `package/licences` and `games/claudiosurf/package/licences`. The games themselves have no open licence: all rights reserved.
