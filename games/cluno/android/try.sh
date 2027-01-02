#!/bin/bash
# Starts Cluno on the emulator, plays a little, and keeps pictures and the log in the folder "seen". Fails if the game stopped.
# The places to touch are those of app.py (1440 x 900), on the screen of a Nexus 6 (2560 x 1440).
set -u
app=com.claudioparty.cluno
mkdir -p seen
touch_at() { adb shell input tap $((128 + $1 * 16 / 10)) $(($2 * 16 / 10)); sleep "$3"; }
picture() { adb exec-out screencap -p > "seen/$1.png"; }

adb install "$(ls "$1"/*.apk | head -1)" || exit 1
adb logcat -c
adb shell monkey -p $app -c android.intent.category.LAUNCHER 1 > /dev/null
sleep 60                                  # the first start unpacks Python
picture 1-start
touch_at 626 716 6                        # Host
picture 2-table
for i in 1 2 3; do touch_at 628 313 2; done     # add computer, three times
touch_at 720 408 6                        # Deal!
picture 3-game
sleep 20
picture 4-later
adb logcat -d > seen/log.txt
grep -E "python|SDL|AndroidRuntime|DEBUG" seen/log.txt | tail -60
adb shell pidof $app > /dev/null || { echo "Cluno is not running any more"; exit 1; }
if grep -q "Traceback" seen/log.txt; then echo "There was a mistake, see the log"; exit 1; fi
