"""Thunder, double points and boss mode in the real game, and where they fall in every analysed song."""
import pathlib
import random
import sys

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())
sys.path.insert(0, str(ROOT))
from beatit import boss, chart, game, sdl, vector
from beatit.crew import Seat
from beatit.sdl import Event, Key
from beatit.stack import GREY, ROWS

sdl.start("ClaudioSurf check")
app = game.App(canvas=vector.Canvas("ClaudioSurf check", 1280, 720, driver=b"software"))
app.save, app.settings["delay"], app.lanes, app.colours = lambda: None, 0, 3, 3
entry = max(app.shelf.entries.values(), key=lambda e: len(e.playable))
colour = entry.palette.order[1]


class Quiet:
    latency = delay = speed = 0

    def __init__(self):
        self.target = {}

    def close(self):
        pass


def table(count, versus=False, style="Band"):
    app.crew.seats.clear()
    app.versus, app.style = versus, style
    app.go(game.Join(app, entry))
    for k in range(count):
        app.frame([Event("button", 10 + k, button=1), Event("button up", 10 + k, button=1)], 1 / 60)
    app.go(game.Play(app, entry))
    p = app.screen
    p.band, p.now, p.choruses = Quiet(), 10.0, []
    for part in p.parts:
        part.boxes.clear()
    return p


def fall(p, track, takers, times=None):
    """Lets one special block fall for everybody. Who takes it stands under it, the others do not."""
    team = []
    for k, part in enumerate(p.parts):
        box = chart.Box(11.0, 0.0, track, 1, 1.0, 0, 0.5, 0.28)
        box.gift, box.team = colour if track == chart.THUNDER else None, team
        team.append(box)
        part.boxes[:] = [box]
        p.first[k] = 0
        p.looks[k].update(rgb=[(1, 1, 1)], alpha=[1.0], holding=[False])
        app.crew.seats[k].x = 0.5 if k in takers else 0.1
    p.now = 10.9
    while p.now < 11.3:
        p.now += 1 / 120
        p.advance(p.now, 1 / 120)
    assert all(b.state == "gone" for b in team)
    return [[[b.track for b in pile] for pile in p.wall.piles(k)] for k in range(len(p.seats))]


rows = [[colour] * 2] * 3
for count in (1, 2, 4):
    p = table(count)
    assert fall(p, chart.THUNDER, range(count)) == [rows] * count, "co-op: two rows for everybody"
    assert len(p.wall.groups) == 1 and sum(b.units for b in next(iter(p.wall.groups))) == 6 * count, "one group over all regions"
    assert all(t.caught == t.passed == 0 for t in p.tallies)
for takers in ((), (0,), (1,)):
    assert fall(table(2), chart.THUNDER, takers) == [[[], [], []]] * 2, "co-op: only if all take it"
    got = fall(table(2, versus=True), chart.THUNDER, takers)
    for k in range(2):
        if k in takers:
            assert got[k] == rows
        else:
            assert [len(pile) for pile in got[k]] == ([1, 1, 1] if takers else [0, 0, 0]), "versus: a random row for whoever did not take it"
assert fall(table(3, versus=True), chart.THUNDER, (0, 1, 2)) == [rows] * 3
p = table(1)                                                          # no room: a present never costs a lane
for n in range(ROWS - 1):
    p.wall.drop(0, 0, ("drums", "bass")[n % 2], 1, 10.0)
fall(p, chart.THUNDER, (0,))
assert p.wall.height(0, 0) <= ROWS and p.tallies[0].lost == 0

p = table(2)
fall(p, chart.DOUBLE, (1,))
assert p.tallies[0].until < 0 and 9 < p.tallies[1].until - p.now < 10
assert p.earn(0, 100, p.now) == 100 and p.earn(1, 100, p.now) == 200 and p.earn(1, 100, p.now + 11) == 100
assert p.tallies[1].score == 300 and p.tallies[1].doubled == 100

p = table(2, style="Boss")
b = p.boss
assert not p.miss.__self__.boss.miss(0) and b.miss(0) and not b.miss(1), "every second miss of the same player"
full = b.health
b.anger = 0.9
assert not b.hit(4, 1.0) and b.health == full - 4 and b.anger == 0.9
assert not b.hit(boss.CALM, 1.0) and b.anger == 0
steps = sum(not b.tick(0.1, False) for _ in range(199))
assert steps == 199 and any(b.tick(0.1, False) for _ in range(3)), "it strikes after 20 seconds"
b.anger = 0.999
app.crew.seats[0].x, app.crew.seats[1].x = 0.9, 0.1
p.now = 20.0
p.advance(20.0, 0.1)
assert [[len(x) for x in p.wall.piles(k)] for k in range(2)] == [[0, 0, 1], [1, 0, 0]] and p.wall.top(0, 2).track == GREY
b.health = 3
for lane in range(2):
    p.wall.drop(0, lane, colour, 2, 20.0)
p.advance(23.0, 0.1)
assert b.beaten and all(t.victory for t in p.tallies) and not any(p.wall.lanes), "beaten, and the grey is gone"
assert not b.miss(0) and not b.miss(0) and not b.tick(99, True)
assert table(2, versus=True, style="Boss").boss is None and table(2).boss is None

app.style, app.versus = "Band", False                                 # Tab goes round
app.go(game.Join(app, entry))
seen = []
for _ in range(5):
    app.frame([Event("key", 1, key=Key.TAB)], 1 / 60)
    seen.append("potato" if app.potato else "versus" if app.versus else app.style)
assert seen == ["Boss", "versus", "potato", "Band", "Boss"]
app.go(game.Songs(app))

thunder = double = games = found = 0
for entry in app.shelf.entries.values():
    parts_of = chart.choruses(entry.song)
    found += len(parts_of)
    assert all(0 <= a < b <= entry.seconds for a, b in parts_of) and sum(b - a for a, b in parts_of) <= 0.6 * entry.seconds
    for seed in range(12):
        for count, versus in ((1, False), (2, False), (3, True), (6, False)):
            seats = [Seat(k % 2 == 1, k) for k in range(count)]
            for k, seat in enumerate(seats):
                seat.level = 1 + (seed if versus else k + seed) % 4
                seat.bundle = seats[0].bundle if versus and k else chart.fresh_bundle(entry.playable, 3, [s.bundle for s in seats[:k]])
            parts, luck = chart.build(entry.song, seats, versus), random.Random(seed)
            chart.add_specials(entry.song, parts, seats, versus, luck)
            games += 1
            special = [[(b.time, b.track, b.gift) for b in part.boxes if b.track in chart.SPECIAL] for part in parts]
            assert all(s == special[0] for s in special), "the same for everybody, at the same moment"
            for seat, part in zip(seats, parts):
                before = None
                for box in part.boxes:
                    assert not box.mate or box.mate in part.boxes
                    assert not box.partner or any(box.partner in other.boxes for other in parts), "half of a white block is missing"
                    if before and box.mate is not before:
                        assert box.time > before.time + before.hold + 0.1, "two at once"
                        if chart.THUNDER in (box.track, before.track) and seat.keyboard:
                            hops = abs(box.column - before.column)
                            assert hops <= 1 + max(0, box.time - before.time - before.hold - 0.05) / 0.095 + 1e-6, "out of reach for a keyboard"
                    before = box
            if versus:
                plain = lambda k: sorted((b.time, b.track, b.hold) for b in parts[k].boxes if b.track not in chart.SPECIAL)
                assert all(plain(k) == plain(0) for k in range(count)), "versus: the same boxes for everybody, in other lanes"
            for time, track, _ in special[0]:
                thunder, double = thunder + (track == chart.THUNDER), double + (track == chart.DOUBLE)
                assert track != chart.THUNDER or any(a <= time < b for a, b in parts_of), "thunder outside a chorus"
assert 0.35 * found * 48 < thunder < 0.65 * found * 48
print(f"thunder, double points and boss mode follow their rules")
print(f"{games} games: {thunder / games:.1f} thunder and {double / games:.1f} double blocks each, {found} choruses in {len(app.shelf.entries)} songs")
