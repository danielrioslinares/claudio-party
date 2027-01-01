# ClaudioSurf

A music game for Windows. Drop an .mp3 on it: it takes the song apart into its instruments, and their notes fall as coloured blocks in time with the music. Catch them, stack them, and clear groups of one colour.

Any number of people play on one PC, each with their own mouse, half a keyboard or a gamepad, together or against each other. Several PCs can play together too, in one network or over the internet.

![Two players follow a slide](docs/play.png)
![Hot potato: catch it to pass it on](docs/potato.png)
![Choosing names, characters and colours](docs/join.png)

## Play

It is one of the games of Claudio Party: download that under **Releases**. Your songs and scores are in `%LOCALAPPDATA%\ClaudioSurf`. Windows may warn that it does not know the program, because it is not signed.

The first song also downloads [Spleeter](https://github.com/deezer/spleeter)'s model (183 MB, once). After that the game needs no internet, and your songs never leave the PC.

[README.txt](README.txt) explains the rules, the characters and all keys.

## Run it from the source

Double-click `ClaudioSurf.pyw`. Any Python from 3.8 will do: the game unpacks its own Python and libraries from `common/runtime/` into `%LOCALAPPDATA%\ClaudioParty`. It is one of the games of Claudio Party and needs the folder `common` two folders up.

| Folder | What is in it |
| --- | --- |
| `beatit` | the game |
| `../../common` | what all games share, and Python for Windows with the libraries, packed |
| `tests` | checks: run any of them with that Python |
| `tools` | the scripts that build the packages |
| `package` | what goes into the .exe, with the licences |

## Build the .exe

Double-click `Build portable.bat`. The result is the whole game in one file, `dist/ClaudioSurf-VERSION.exe`. It only needs Python. The program in front of it is in `tools/launcher`, two folders up.

## Licences

The licences of everything the game uses are in `package/licences`. The game itself has no open licence: all rights reserved.
