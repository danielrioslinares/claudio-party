"""Decides which boxes fall in which player's region."""
import bisect
import itertools
import random

import numpy as np

from .analyse import ORDER
from .stack import STONE, WHITE

THUNDER, DOUBLE, SLOW, FAST, GOLDEN, ECHO = "thunder", "double", "slow", "fast", "golden", "echo"     # special blocks: they do something, and never go to the stack
SPECIAL = (THUNDER, DOUBLE, SLOW, FAST, GOLDEN, ECHO)
GOLDS, NARROW = 45.0, 0.25                # seconds of the song for one golden block, and how wide it is next to the others
STONES = 40.0                             # seconds of the song for one stone per player
CHANCE = 0.5                              # that a chorus brings a thunder block

LEVELS = ("Easy", "Normal", "Hard", "Expert")
GAPS = (0.72, 0.46, 0.30, 0.19)          # the least time between two boxes of one player
LANES = (2, 3, 4, 5, 6, 7)               # how many pitches the notes are merged into
REST = 4.0                               # when a bundle is quiet for longer than this, other instruments fill in
THIN = (1.0, 0.92, 0.83, 0.75)           # how wide the boxes are per difficulty: narrow ones are harder to hit
LONG, LONGER = 0.26, 0.55                # notes this long are blocks of 2 and of 3 units


class Box:
    """One box. x and w are shares of the region's width; `time` is when its lower edge meets the ship."""
    __slots__ = ("time", "hold", "x", "w", "track", "column", "strength", "pitch", "partner", "mate", "state", "held", "away", "voice", "push", "gift", "team", "note", "path", "half", "on", "gain")

    def __init__(self, time, hold, track, column, strength, pitch=0, x=0.0, w=0.0):
        self.time, self.hold, self.track, self.column, self.strength, self.pitch = time, hold, track, column, strength, pitch
        self.x, self.w = x, w
        self.note = time                         # where its note is in the song. `time` may move a little for a choice
        self.partner = None                      # the other half of a white box, in the next region
        self.mate = None                         # falls at the same moment in the same region: only one can be caught
        self.state, self.held, self.away, self.voice = "coming", 0.0, 0.0, None
        self.gift = self.team = None             # the colour of a thunder block, and the same block of all players
        self.path = None                         # a ribbon: where it goes (ribbons.Path)
        self.half = 0                            # a half block: -1 at the left of its lane, 1 at the right
        self.on, self.gain = False, 0.0          # a ribbon: whether the ship is on it, and the points it has brought
        self.push = 0                            # -1 or 1 if Danielote pushed it to the next lane

    @property
    def units(self):
        return 3 if self.hold >= LONGER else 2 if self.hold else 1


class Part:
    """Everything that falls in one region."""

    def __init__(self, boxes, columns):
        self.boxes, self.columns = boxes, columns


def playable(song):
    """The instruments that have something to play, busiest first."""
    found = {name: sum(1 for n in song["tracks"][name]["notes"] if n[4] <= 2) for name in ORDER if name in song["tracks"]}
    return sorted((n for n, count in found.items() if count >= 8), key=lambda n: -found[n])


def column_map(name, notes, count):
    """Which lane each pitch falls in: low notes left, high notes right, and every lane about equally busy."""
    if name == "drums":
        return {0: 0, 1: count // 2, 2: count - 1}
    used = {}
    for note in notes:
        used[note[2]] = used.get(note[2], 0) + 1
    pitches = sorted(used)
    if not pitches:
        return {}
    if len(pitches) <= count:
        start = (count - len(pitches)) / 2
        return {p: int(start + k) for k, p in enumerate(pitches)}
    total, before, result = sum(used.values()), 0.0, {}
    for p in pitches:
        share = used[p]
        result[p] = min(count - 1, int((before + share / 2) / total * count))
        before += share
    return result


def bundles(tracks, colours):
    """Every way to pick that many instruments, those with the busiest ones first."""
    return list(itertools.combinations(tracks, min(colours, len(tracks))))


def fresh_bundle(tracks, colours, others):
    """A bundle that overlaps as little as possible with what the other players have, the left neighbour last. With two
    colours or more it shares at least one with that neighbour, so that blocks can match across the border."""
    taken = [t for bundle in others for t in bundle]
    near = set(others[-1]) if others and colours > 1 else None
    return min(bundles(tracks, colours), key=lambda b: (near is not None and not near & set(b), sum(taken.count(t) for t in b), list(others).count(b)), default=())


def _pool(song, tracks, level, columns, taken=frozenset(), spare=0):
    """All notes that may become boxes, the most important first. Lanes take turns, so that the most common pitch does
    not fill the stack, and colours come as often as their instrument plays: a rare one stays rare.

    taken: notes that other players have already, which come last. spare: how many difficulties further to look for notes,
    so that there is something else to give to players with the same instruments."""
    found = []
    for track in tracks:
        amount = max(1, sum(1 for n in song["tracks"][track]["notes"] if n[4] <= 2))
        chosen = [n for n in song["tracks"][track]["notes"] if n[4] <= level + spare]
        lanes, turns = column_map(track, chosen, columns), {}
        for t, length, pitch, strength, needs in sorted(chosen, key=lambda n: n[4] - 1.5 * n[3] - (1.5 if n[1] >= LONG and track != "drums" else 0)):
            hold = min(length, 1.7) if length >= LONG and track != "drums" else 0.0
            box = Box(t, hold, track, lanes.get(pitch, columns // 2), strength, pitch)
            turns[box.column] = turns.get(box.column, 0) + 1
            found.append(((track, t, pitch) in taken, needs > level, turns[box.column] / amount, len(found), box))
    found.sort(key=lambda item: item[:4])
    return [item[4] for item in found]


def _pick(pool, gap, kept, allowed=None):
    """Adds boxes from the pool wherever there is room. Two at one moment, in different colours and lanes, are a choice."""
    times = [b.time for b in kept]
    for box in pool:
        if allowed and not any(a <= box.time and box.time + box.hold <= b for a, b in allowed):
            continue
        i = bisect.bisect(times, box.time)
        near = [k for k in (i - 2, i - 1, i, i + 1) if 0 <= k < len(times) and abs(times[k] - box.time) < 0.05]
        if near:
            other = kept[near[0]]
            pairs = sum(1 for b in kept[max(0, i - 7):i + 7] if b.mate)
            if len(near) > 1 or other.mate or other.hold or pairs or other.track == box.track or other.column == box.column:
                continue
            box.time, box.hold = other.time, 0.0
            box.mate, other.mate = other, box
        else:
            before, after = kept[i - 1] if i else None, kept[i] if i < len(kept) else None
            if before and box.time < before.time + max(gap, before.hold + 0.16) or after and after.time < box.time + gap:
                continue
            if box.hold and any(b.hold for b in kept[max(0, i - 1):i + 1]):
                box.hold = 0.0
            if box.hold and after:
                box.hold = min(box.hold, after.time - box.time - 0.16)
            if box.hold < LONG:
                box.hold = 0.0
        times.insert(i, box.time)
        kept.insert(i, box)
    return kept


def mixture(song):
    """The boxes that fall for someone who plays every instrument on Normal: it tells how common each colour is."""
    return _pick(_pool(song, playable(song), 2, 3), GAPS[1], [])


def _mix(song, tracks, level, columns, taken=frozenset(), spare=0):
    """One player's boxes: a bundle of instruments, and others where the whole bundle rests."""
    kept = _pick(_pool(song, tracks, level, columns, taken, spare), GAPS[level - 1], [])
    others = [t for t in playable(song) if t not in tracks]
    if others:
        edges = zip([0.0, *(b.time + b.hold for b in kept)], [*(b.time for b in kept), song["seconds"]])
        rests = [(a + 0.8, b - 0.8) for a, b in edges if b - a >= REST]
        if rests:
            _pick(_pool(song, others, level, columns, taken, spare), GAPS[level - 1], kept, rests)
    return kept


def _seconds_for(hops):
    """What someone on a keyboard needs to move that many lanes."""
    return 0.05 + 0.095 * (hops - 1) if hops > 0 else 0.0


def _tidy(boxes, columns, keyboard, level):
    """Keeps jumps possible for someone who hops lane by lane, and gives every box its place."""
    if keyboard:
        kept, last = [], []                                 # last: the box or the two boxes before this one
        for box in boxes:
            if kept and box.mate is kept[-1]:
                lo, hi = span
            else:
                lo, hi = 0, columns - 1
                if last:
                    reach = 1 + int(max(0.0, box.time - last[0].time - last[0].hold - 0.05) / 0.095)
                    if len(last) == 2 and abs(last[0].column - last[1].column) > 2 * reach:
                        kept.remove(last.pop())             # too far apart to go on from both: no choice there
                        last[0].mate = None
                    places = [b.column for b in last]
                    lo, hi = max(lo, max(places) - reach), min(hi, min(places) + reach)
                span, last = (lo, hi), []
            box.column = min(max(box.column, lo), hi)
            if last and last[0].column == box.column:       # a choice between two boxes in one lane is none
                last[0].mate = None
                continue
            kept.append(box)
            last.append(box)
        boxes = kept
    for box in boxes:
        box.x, box.w = (box.column + 0.5) / columns, 0.86 * THIN[level - 1] / columns
    return boxes


def _shuffle(song, boxes, columns, keyboard, luck):
    """Puts the boxes in other lanes, by chance: the lanes change places, and they do so again after a bar or two. Times,
    colours and lengths stay. For someone on a keyboard every box stays within reach of the one before."""
    edges, orders, t = [], [], 0
    while t < len(song["bars"]):
        edges.append(song["bars"][t] - 0.05)
        t += luck.choice((1, 2, 2))
    for _ in range(len(edges) + 1):
        order = luck.sample(range(columns), columns)
        while orders and order == orders[-1]:
            order = luck.sample(range(columns), columns)
        orders.append(order)
    groups = []                                             # one box, or the two of a choice
    for box in boxes:
        groups[-1].append(box) if groups and box.mate is groups[-1][0] else groups.append([box])
    reach = lambda a, b: 1 + int(max(0.0, b.time - a.time - a.hold - 0.05) / 0.095)
    last = []
    for n, group in enumerate(groups):
        order = orders[bisect.bisect(edges, group[0].time)]
        lanes = list(range(columns))
        if keyboard and last:
            far = reach(last[0], group[0])
            lanes = [lane for lane in lanes if all(abs(lane - b.column) <= far for b in last)]
        for box in group:
            box.column = order[box.column] if order[box.column] in lanes else luck.choice(lanes)
        if len(group) == 2:
            near = columns if not keyboard or n + 1 == len(groups) else 2 * reach(group[0], groups[n + 1][0]) - 1      # both have to leave a way on
            a, b = group
            if a.column == b.column or abs(a.column - b.column) > near:
                b.column = luck.choice([lane for lane in lanes if 0 < abs(lane - a.column) <= near])
        for box in group:
            box.x = (box.column + 0.5) / columns
        last = group


def _big_moments(song):
    """Bar starts at which at least three instruments strike together."""
    moments, last = [], -99.0
    tracks = [[n for n in song["tracks"][t]["notes"] if n[3] > 0.35] for t in playable(song)]
    need = min(3, len(tracks))
    if need < 2 or len(song["bars"]) < 8:
        return []
    bar = song["bars"][1] - song["bars"][0]
    starts = [[n[0] for n in notes] for notes in tracks]
    for t in song["bars"]:
        together = 0
        for times in starts:
            i = bisect.bisect(times, t - 0.06)
            together += i < len(times) and times[i] < t + 0.06
        if together >= need and t - last >= 3.5 * bar and t > 4:
            moments.append(t)
            last = t
    return moments


def _room(boxes, t, lane, keyboard, columns=0):
    """The boxes that can stay when a special one falls at this time in this lane. With the number of columns, as much
    room as the longest way needs: in versus everybody has to lose the same boxes, whatever lanes they are in."""
    kept = []
    for box in boxes:
        away = max(0.36, _seconds_for(columns - 1 if columns else abs(box.column - lane)) + 0.02 if keyboard else 0)
        if t - away < box.time < t + away:
            continue
        if box.time < t < box.time + box.hold + away:
            box.hold = t - away - box.time
            box.hold = box.hold if box.hold >= LONG else 0.0
        kept.append(box)
    for box in kept:
        if box.mate and box.mate not in kept:
            box.mate = None
    return kept


def choruses(song):
    """Where the choruses probably are: (start, end) of the sections that are loud, busy and come back later."""
    bars = song["bars"][::4] if len(song["bars"]) >= 16 else list(np.arange(0, song["seconds"], 8.0))
    edges = [t for t in bars if t < song["seconds"] - 4] + [song["seconds"]]
    if len(edges) < 5:
        return []
    loud, notes = np.array(song["loudness"]), [n for t in playable(song) for n in song["tracks"][t]["notes"] if n[4] <= 3]
    pitched = [n for t in playable(song) if t != "drums" for n in song["tracks"][t]["notes"] if n[4] <= 4]
    energy, tones = [], []
    for a, b in zip(edges, edges[1:]):
        level = loud[int(a * 2):max(int(a * 2) + 1, int(b * 2))]
        energy.append((level.mean() if len(level) else 0, sum(a <= n[0] < b for n in notes) / (b - a)))
        tone = np.zeros(12)
        for n in pitched:
            if a <= n[0] < b:
                tone[int(n[2]) % 12] += min(n[1], 1.0)
        tones.append(tone / max(np.linalg.norm(tone), 1e-9))
    scale = lambda v: (np.array(v) - np.min(v)) / max(np.ptp(v), 1e-9)
    alike = np.array(tones) @ np.array(tones).T
    back = [max((alike[i, j] for j in range(len(tones)) if abs(i - j) > 1), default=0) for i in range(len(tones))]
    score = scale([e[0] for e in energy]) + 0.6 * scale([e[1] for e in energy]) + 0.5 * scale(back)
    chosen, found = score >= max(np.quantile(score, 0.62), score.mean()), []
    for i, yes in enumerate(chosen):
        if yes and i and found and found[-1][1] == edges[i]:
            found[-1][1] = edges[i + 1]
        elif yes:
            found.append([edges[i], edges[i + 1]])
    return [(a, b) for a, b in found if b - a >= 5]


def put_special(song, parts, seats, versus, times, track, gift=None):
    """Lets a special block fall for everybody, at the first of these times where it fits. Returns that time, or None."""
    boxes = [b for p in parts for b in p.boxes]
    borders, others = [b.time for b in boxes if b.partner], {b.time for b in boxes if b.track in SPECIAL}      # never on top of a white block on a border
    t = next((t for t in times if 4 < t < song["seconds"] - 3 and all(abs(t - x) > 0.9 for x in borders) and all(abs(t - x) > 1.5 for x in others)), None)
    if t is None:
        return None
    keyboard, team = any(s.keyboard for s in seats), []
    for part, seat in zip(parts, seats):
        keys = keyboard if versus else seat.keyboard
        lane = min(part.boxes, key=lambda b: abs(b.time - t)).column if part.boxes else part.columns // 2
        box = Box(t, 0.0, track, lane, 1.0, 0, (lane + 0.5) / part.columns, (NARROW if track == GOLDEN else 1) * 0.86 / part.columns)
        box.gift, box.team = gift, team
        team.append(box)
        part.boxes = sorted([*_room(part.boxes, t, lane, keys, part.columns if versus else 0), box], key=lambda b: b.time)
    return t


def add_specials(song, parts, seats, versus, luck):
    """Thunder and double blocks, one after the other. `luck` is a random.Random. Returns the choruses.

    Double: every player gets one about a bar before each chorus. Thunder: may come in a chorus, for all at once."""
    found = choruses(song)
    bar = song["bars"][1] - song["bars"][0] if len(song["bars"]) > 1 else 2.0
    put = lambda times, track, gift=None: put_special(song, parts, seats, versus, times, track, gift)
    for a, b in found:
        put([a - bar * n / 2 for n in (2, 1, 3, 4)], DOUBLE)
        if luck.random() < CHANCE:
            put([t for t in (a + bar * n / 2 for n in range(2, 16)) if t < b], THUNDER, luck.choice(playable(song)))
    return found


def add_golden(song, parts, seats, versus, luck):
    """A golden block now and then, for everybody at the same moment, at other places every time."""
    for n in range(max(1, round(song["seconds"] / GOLDS))):
        times = [(n + luck.random()) * GOLDS for _ in range(12)]
        put_special(song, parts, seats, versus, [t for t in times if t > 8], GOLDEN)


def add_stones(song, parts, versus, luck):
    """Turns a few ordinary boxes into stones, about one in STONES seconds, at other places every time. In versus they are
    the same for everybody."""
    for part in parts[:1] if versus else parts:
        for n in range(max(1, round(song["seconds"] / STONES))):
            choice = [b for b in part.boxes if n * STONES <= b.time < (n + 1) * STONES and 8 < b.time < song["seconds"] - 8
                      and b.track not in (WHITE, STONE, *SPECIAL) and not (b.hold or b.mate or b.partner)]
            if not choice:
                continue
            box = luck.choice(choice)
            same = [b for p in parts for b in p.boxes if (b.time, b.track, b.pitch) == (box.time, box.track, box.pitch)] if versus else [box]
            for b in same:
                b.track, b.pitch, b.strength = STONE, 0, 1.0


def _add_white(song, parts, seats, shared=True):
    """White boxes fit every colour. They fall on the border between two neighbours, who both have to reach it.
    Someone who plays alone, or against the others, gets them inside the region."""
    for turn, t in enumerate(_big_moments(song)):
        if shared and len(parts) > 1:
            left = turn % (len(parts) - 1)
            halves = [(parts[left], seats[left].keyboard, parts[left].columns - 1), (parts[left + 1], seats[left + 1].keyboard, 0)]
        else:
            keys = any(s.keyboard for s in seats)
            halves = [(part, keys, None) for part in parts]
        made = []
        for part, keyboard, lane in halves:
            if lane is None:
                lane = min(part.boxes, key=lambda b: abs(b.time - t)).column if part.boxes else part.columns // 2
            kept = _room(part.boxes, t, lane, keyboard, 0 if shared else part.columns)
            border = shared and len(parts) > 1
            width = 1.0 / part.columns if border else 0.86 * THIN[seats[0].level - 1] / part.columns      # one on a border stays whole
            white = Box(t, 0.0, WHITE, lane, 1.0, 0, (lane + 0.5) / part.columns, width)
            kept.append(white)
            kept.sort(key=lambda b: b.time)
            part.boxes = kept
            made.append(white)
        if shared and len(made) == 2:
            made[0].partner, made[1].partner = made[1], made[0]


def build(song, seats, versus, lanes=3, widths=None, luck=None, apart=False):
    """seats: objects with bundle (instruments), level (1 to 4) and keyboard. Returns one Part per seat.

    Players who have an instrument in common don't get the same picture. In co-op each gets notes that the others don't
    have, as far as the song has enough. In versus the boxes must be the same for all. In both their lanes are shuffled by
    chance, `luck`, a random.Random, for every player in another way. apart: they sit at several PCs, so no white box falls
    on a border."""
    luck = luck or random.Random(0)
    widest = [max(2, min(lanes, int((widths or [9999] * len(seats))[k] / 18))) for k in range(len(seats))]
    parts, taken = [], set()
    for k, (seat, columns) in enumerate(zip(seats, widest)):
        source = seats[0] if versus else seat
        columns = min(widest) if versus else columns
        keyboard = any(s.keyboard for s in seats) if versus else seat.keyboard
        shares = any(set(seat.bundle) & set(other.bundle) for other in seats[:k])
        if versus:
            boxes = _mix(song, source.bundle, source.level, columns)
        else:
            boxes = _mix(song, source.bundle, source.level, columns, taken, int(shares))
            taken |= {(b.track, b.note, b.pitch) for b in boxes}
        boxes = _tidy(boxes, columns, keyboard, source.level)
        if shares or versus and len(seats) > 1:             # in versus also the first one, so that nobody has the easier lanes
            _shuffle(song, boxes, columns, keyboard, luck)
        parts.append(Part(boxes, columns))
    _add_white(song, parts, seats, not versus and not apart)
    return parts


def climb(song, boxes, columns):
    """The map of a song for one player: (seconds, heights from 0 to 1). It climbs faster in harder sections, that is with
    more boxes, boxes further from the one before, and a faster fall. The easiest sections are drawn nearly flat and the hardest ones steep, whatever the song."""
    bars = [t for t in song["bars"][::4] if 3 < t < song["seconds"] - 3]
    edges = np.array([0.0, *bars, song["seconds"]] if len(bars) >= 8 else np.linspace(0, song["seconds"], 17))
    work, last = np.zeros(len(edges) - 1), None
    for box in boxes:
        far = abs(box.column - last.column) / max(1, columns - 1) if last else 0.0
        work[min(len(work) - 1, max(0, bisect.bisect(edges, box.time) - 1))] += 1 + far
        last = box
    fall, lengths = Fall(song), np.maximum(np.diff(edges), 0.01)
    hard = work / lengths * (fall(edges[1:]) - fall(edges[:-1])) / lengths
    low, high = np.quantile(hard, (0.25, 0.9))
    hard = 0.06 + np.clip((hard - low) / max(high - low, 0.05 * high, 1e-9), 0, 1.3) ** 1.6
    total = np.concatenate([[0.0], np.cumsum(hard * lengths)])
    return edges, total / max(total[-1], 1e-9)


class Fall:
    """How far boxes have fallen: slower in quiet passages, faster in loud ones, always on time."""

    def __init__(self, song, speed=1.0):
        fps = 50
        t = np.arange(-12 * fps, int((song["seconds"] + 12) * fps)) / fps
        loud = np.interp(t, (np.arange(len(song["loudness"])) + 0.5) / 2, song["loudness"])
        self.t = t
        self.s = np.cumsum(speed * (0.40 + 0.26 * loud)) / fps              # in heights of the field

    def __call__(self, t):
        return np.interp(t, self.t, self.s)
