"""Players with the same instruments don't get the same picture, and a song can be heard before it is chosen."""
import pathlib
import sys
import time

import numpy as np

sys.path.insert(0, str(next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())))
from beatit import chart, game, preview, sdl, vector
from beatit.crew import Seat
from beatit.sdl import Event, Key
from beatit.sound import RATE

sdl.start("ClaudioSurf check")
app = game.App(canvas=vector.Canvas("ClaudioSurf check", 1280, 720, driver=b"software"))
app.save, app.settings["delay"] = lambda: None, 0


def seats(count, bundle, level=2):
    found = [Seat(False, k) for k in range(count)]
    for seat in found:
        seat.bundle, seat.level = bundle, level
    return found


# The boxes
alike = []
for entry in app.shelf.entries.values():
    bundle = tuple(entry.playable[:3])
    for count in (2, 3, 4):
        for level in (1, 2, 4):
            one = chart.build(entry.song, seats(1, bundle, level), False, 3)[0]
            parts = chart.build(entry.song, seats(count, bundle, level), False, 3)
            own = [{(b.track, b.note, b.pitch) for b in p.boxes if b.track != chart.WHITE} for p in parts]
            shared = max(len(a & b) / max(1, min(len(a), len(b))) for i, a in enumerate(own) for b in own[i + 1:])
            fewest = min(len(p.boxes) for p in parts)
            assert fewest > 0.7 * len(one.boxes), (entry.title, count, level, fewest, len(one.boxes))
            if count == 2 and level == 2:
                print(f"  {entry.title[:30]:30}  notes both have: {100 * shared:3.0f}%   boxes {[len(p.boxes) for p in parts]}, alone {len(one.boxes)}")
            versus = chart.build(entry.song, seats(count, bundle, level), True, 3)
            look = lambda p: sorted((b.time, b.track, b.hold) for b in p.boxes)
            assert all(look(p) == look(versus[0]) for p in versus), "versus: the same boxes"
            lanes = [{(b.time, b.track): b.column for b in p.boxes} for p in versus]
            for i, a in enumerate(lanes):                              # and nobody's picture is another one's, nor its mirror image
                for b in lanes[i + 1:]:
                    same, mirror = sum(a[key] == b[key] for key in a) / len(a), sum(a[key] == 2 - b[key] for key in a) / len(a)
                    assert max(same, mirror) < 0.65, (entry.title, count, level, same, mirror)
                    alike.append(same)
    print(end="", flush=True)
assert 0.25 < np.mean(alike) < 0.42, np.mean(alike)                         # of three lanes, chance gives a third

# The preview: the busiest part, in the list after a moment, on while getting ready, gone in the song
entry = max(app.shelf.entries.values(), key=lambda e: e.seconds)
start, sound = preview.busiest(entry.song), preview.cut(entry.folder, entry.song)
assert 0 <= start <= entry.seconds - 1 and len(sound) == int(min(preview.LENGTH, entry.seconds) * RATE) and sound.dtype == np.int16
assert np.abs(sound[:100]).max() < 200 and np.abs(sound[-100:]).max() < 200 and np.abs(sound).max() > 1000


def wait(seconds, *events):
    app.frame(events, 1 / 60)
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        app.frame((), 1 / 60)
        app.c.show()
        time.sleep(0.01)


wait(0.6)
assert app.player.entry is None, "nothing is pointed at yet"
wait(1.5, Event("key", 1, key=Key.DOWN))
first = app.player.entry
assert first and app.player.playing and app.list.picked == first.folder.name
wait(1.5, Event("key", 1, key=Key.DOWN))
assert app.player.entry is not first and app.player.playing
app.go(game.Join(app, app.player.entry))
chosen = app.player.entry
wait(0.3)
assert app.player.entry is chosen and app.player.playing, "it goes on while getting ready"
app.go(game.Songs(app))
app.go(game.Join(app, chosen))
wait(0.3, Event("button", 10, button=1))
wait(1.0, Event("blur", 0))
assert not app.player.playing, "silent while another window is in front"
wait(1.0, Event("focus", 0))
assert app.player.playing and app.player.entry is chosen
app.go(game.Play(app, chosen))
wait(0.4)
assert app.player.entry is None and not app.player.playing, "silent in the song"
wait(2.0)
assert not app.player.device, "and the sound device is free again"
app.screen.leave()
app.player.close()
print("shared instruments give different boxes, and the preview plays where it should")
