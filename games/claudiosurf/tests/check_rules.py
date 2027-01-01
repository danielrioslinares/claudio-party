"""The rules of the game, checked on every analysed song with many line-ups of players.

Regions: no ship can leave its own and none is wider than half the screen. Boxes: inside the region, in order, never on
top of each other, reachable from a keyboard. Versus: the same boxes for everyone. White boxes: on the border between two
neighbours. The wall: nothing overlaps, floats or disappears, whatever falls on it, and groups cross the borders."""
import json
import pathlib
import random
import sys
from collections import Counter

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())
sys.path.insert(0, str(ROOT))
from beatit import chart, paths
from beatit.crew import SPEEDS, Seat
from beatit.rarity import SCALE, Palette
from beatit.stack import ROWS, Wall

random.seed(3)
for _ in range(300):                                                  # wild hands
    mouse, keys = Seat(False, 1), Seat(True, 2)
    mouse.margin, mouse.speed = random.uniform(0.02, 0.3), random.choice(SPEEDS)
    keys.set_columns(random.choice(chart.LANES))
    for _ in range(200):
        mouse.slide(random.gauss(0, 3))
        keys.hop(random.choice((-1, 1)))
        assert mouse.margin <= mouse.x <= 1 - mouse.margin and 0 <= keys.column < keys.columns and 0 < keys.x < 1
exact = Seat(False, 1)
exact.x = 0.2
exact.slide(0.4)
assert abs(exact.x - 0.6) < 1e-9, "a mouse move must arrive in full, at once"

def recount(wall):
    """The groups that should be waiting, found another way: unit by unit over the whole wall."""
    cells = {(x, b.row + r): b for x, pile in enumerate(wall.lanes) for b in pile for r in range(b.units)}
    found = set()
    for colour in {b.track for b in cells.values()} - {"white"}:
        left = {c for c, b in cells.items() if b.track in (colour, "white")}
        while left:
            group, edge = set(), {left.pop()}
            while edge:
                x, y = edge.pop()
                group.add((x, y))
                edge |= {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} & left
                left -= edge
            blocks = {cells[c] for c in group}
            if len(blocks) > 1 and len(group) >= 4 and any(b.track == colour for b in blocks):
                found.add(frozenset(blocks))
    return found


drops = joint = 0
for turn in range(600):                                               # random stacking, by one to six neighbours
    wall, now, units_in, units_out = Wall([random.choice(chart.LANES) for _ in range(random.choice((1, 1, 2, 3, 6)))]), 0.0, 0, 0
    colours = ["drums", "bass", "vocals", "white"][:random.randint(1, 4)]
    for _ in range(150):
        now += random.expovariate(3 * len(wall.columns))
        player, units = random.randrange(len(wall.columns)), random.choice((1, 1, 1, 2, 3))
        before = {b for pile in wall.lanes for b in pile}
        wall.drop(player, random.randrange(wall.columns[player]), random.choice(colours), units, now)
        landed = any(b not in before for pile in wall.lanes for b in pile)           # not ignored by a full lane
        units_in, drops = units_in + units * landed, drops + 1
        for event in wall.tick(now, 0.02) if random.random() < 0.9 else ():
            cells = event[-1]
            units_out += sum(cell[1] for cell in cells)
            if event[0] == "clear":
                _, _, units, cascade, shares, _ = event
                joint += len(shares) > 1
                assert units >= 4 and units == sum(cell[1] for cell in cells) == sum(own for own, _ in shares.values())
                assert set(shares) == {cell[2] for cell in cells} == set(range(min(shares), max(shares) + 1)), "only neighbours in a row can share"
                assert all(points % (20 * units * own * (cascade + 1)) == 0 for own, points in shares.values())
            else:
                assert {cell[2] for cell in cells} == {event[1]}, "a full lane may cost only its own player"
        for lane, pile in enumerate(wall.lanes):
            assert wall.height(*wall.place[lane]) <= ROWS
            row = 0
            for block in pile:
                assert block.row == row, "a block floats or overlaps"
                row += block.units
        right = recount(wall)
        assert set(wall.groups) == right if "white" not in colours else set(wall.groups) <= right, "a wrong group"
    units_out += sum(cell[1] for event in wall.finish(now) for cell in event[-1])
    assert units_in == units_out + sum(b.units for pile in wall.lanes for b in pile), "units appeared or vanished"
    assert not wall.groups


def across(*drops):
    """Two players with three lanes each: what clears after these drops of (player, lane, colour, units)."""
    wall = Wall([3, 3], {"bass": 10, "drums": 25})
    for drop in drops:
        wall.drop(*drop, 0.0)
    return [(e[2], e[4]) for e in wall.tick(9.0, 0.0) if e[0] == "clear"]


assert across((0, 2, "bass", 2), (1, 0, "bass", 2)) == [(4, {0: [2, 160], 1: [2, 160]})], "2 + 2 across the border"
assert across((0, 2, "bass", 3), (1, 0, "bass", 1)) == [(4, {0: [3, 240], 1: [1, 80]})], "3 + 1: a share each"
assert across((0, 2, "bass", 2), (1, 0, "drums", 2)) == [], "two colours do not match"
assert across((0, 1, "bass", 2), (1, 0, "bass", 2)) == [], "a lane between them"
assert across((0, 0, "bass", 2), (1, 2, "bass", 2)) == [], "the outer walls do not touch"
assert across((0, 2, "drums", 3), (0, 2, "bass", 2), (1, 0, "bass", 2)) == [], "not at the same height"
assert across((0, 2, "bass", 3), (0, 2, "white", 1), (1, 0, "drums", 3), (1, 0, "white", 1)) == [(5, {0: [1, 250], 1: [4, 1000]})], "white blocks connect, and the rarer colour gets them"
for count, colours, tracks in ((c, n, t) for c in range(2, 9) for t in (3, 4, 5) for n in range(2, 5)):
    given, names = [], ["drums", "bass", "piano", "other", "vocals"][:tracks]
    for _ in range(count):
        given.append(chart.fresh_bundle(names, colours, given))
    assert all(set(a) & set(b) for a, b in zip(given, given[1:])), "neighbours without a common colour"

songs, plays, boxes, white, pairs, long = 0, 0, 0, 0, 0, 0
for file in sorted(paths.songs().glob("*/song.json")):
    song = json.loads(file.read_text("utf-8"))
    tracks, palette = chart.playable(song), Palette(song)
    common = Counter(b.track for b in chart.mixture(song))
    assert sorted(palette.order) == sorted(tracks) and len({palette.colours[t] for t in tracks}) == len(tracks), "two colours look the same"
    for a, b in zip(palette.order, palette.order[1:]):
        assert common[a] >= common[b] and palette.tenths[a] < palette.tenths[b] and SCALE.index(palette.colours[a]) < SCALE.index(palette.colours[b]), "rarer must be worth more"
    songs += 1
    for count in (1, 2, 3, 4, 9, 30):
        for lanes in (2, 3, 5, 7):
            for level in (1, 2, 3, 4):
                versus, colours, seats = random.random() < 0.4, random.randint(1, 5), []
                for k in range(count):
                    seat = Seat(k % 2 == 1, k)
                    seat.bundle = seats[0].bundle if versus and k else chart.fresh_bundle(tracks, colours, [s.bundle for s in seats])
                    seat.level = level if versus else random.randint(1, 4)
                    seats.append(seat)
                parts = chart.build(song, seats, versus, lanes, [1920 / max(2, count)] * count)
                plays += 1
                for seat, part in zip(seats, parts):
                    before = None
                    boxes += len(part.boxes)
                    for box in part.boxes:
                        long += box.units > 1
                        assert -1e-9 <= box.x - box.w / 2 and box.x + box.w / 2 <= 1 + 1e-9, "a box outside its region"
                        assert 0 <= box.column < part.columns and abs(box.x - (box.column + 0.5) / part.columns) < 1e-9
                        assert before is None or box.time >= before.time, "boxes out of order"
                        if box.mate:
                            pairs += 1
                            assert box.mate.mate is box and box.mate.time == box.time and box.mate.column != box.column and box.mate in part.boxes
                        if before and box.mate is not before:
                            assert box.time > before.time + before.hold + 0.1, "two boxes at once that are no choice"
                            if seat.keyboard:
                                starts = [b.column for b in (before, before.mate) if b]
                                hops, room = max(abs(box.column - c) for c in starts), box.time - before.time - before.hold
                                assert hops <= 1 + max(0, room - 0.05) / 0.095 + 1e-6, f"{hops} hops in {room:.2f} s"
                        before = box
                for seat, part in zip(seats, parts):                       # half as wide on Expert as on Easy
                    assert all(abs(b.w - 0.86 * chart.THIN[seat.level - 1] / part.columns) < 1e-9 for b in part.boxes if not b.partner)
                look = lambda p: [(b.time, b.column, b.track, b.hold) for b in p.boxes]
                equal = lambda p: sorted((t, track, hold) for t, _, track, hold in look(p))
                assert not versus or all(equal(p) == equal(parts[0]) for p in parts), "versus must be equal, but for the lanes"
                for k, part in enumerate(parts):
                    for box in part.boxes:
                        if box.partner:
                            white += 1
                            assert box.partner.time == box.time and box.partner.partner is box and box.column in (0, part.columns - 1)
print(f"{drops} blocks stacked at random: nothing floats, overlaps or vanishes, and {joint} groups crossed a border")
print(f"{songs} songs, {plays} line-ups, {boxes} boxes: every rule holds ({long} long ones, {pairs // 2} choices, {white} halves of white boxes)")
