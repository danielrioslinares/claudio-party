# Cluno for Android

**Phase 1: does it run?** The same game as on the PC, not made for a small screen yet. It has sounds, but no voice chat.

## Get it

1. Publish the project as always. GitHub then builds the app by itself: page of the project, **Actions**, **Cluno for Android**.
   To build it again without publishing: **Run workflow**, there.
2. When it is done, open the run and download **Cluno for Android** at the bottom. It is a .zip with the .apk.
   Only people with a GitHub account can download it there.
3. Send the .apk to the phone, open it, and allow the app you open it with to install others. Android 7 or newer, 64 bits.

**Pictures and log** shows how it looked on GitHub's emulator.

If Cluno stops, it shows why: take a picture of that.

## How it is made

- `build.py` puts the game, the few files it needs of `common/` and PySDL2 together. python-for-android makes the app, with SDL2 and Python 3.14.
- `main.py` starts the game on the phone. `try.sh` plays a little on the emulator.
- The app is signed with a test key that GitHub keeps for a while. If Android refuses an update, remove the old app first.
- `CLAUDIO_TOUCH=1` makes the game on a PC behave as on a phone.
