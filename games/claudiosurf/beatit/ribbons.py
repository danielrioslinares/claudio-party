"""Ribbons: long notes that move, and that a ship has to follow. And half blocks, which are narrow.

A slide goes from lane to lane, a wave swings to and fro inside one lane. Each takes the place of a run of ordinary
boxes, so it moves with the notes of the song. What counts is how much of it the ship was on: that share of its 3 units
goes to the stack at the end, and every second on it brings points. A player who loses it can come back to it.

A half block lies at the left or the right of its lane, so the middle of the lane is not enough. A keyboard or a gamepad
hops from lane to lane and cannot aim inside one, so its player gets slides, but no waves and no half blocks. In versus
nobody gets those when one of the players has a keyboard or a gamepad, because the boxes are the same for all.
"""
import numpy as np

from .chart import SPECIAL
from .stack import STONE, WHITE
from .vector import WHITE as BRIGHT

EVERY = 11.0                              # seconds of the song for one ribbon: slides and waves take turns
SLIDE, WAVE = (1.8, 5.0), (1.2, 2.6)      # how long they are, in seconds
STEP = (1.1, 0.95, 0.8, 0.7)              # the least time that a slide takes for every lane it crosses, per difficulty
SWING = (1.1, 0.95, 0.8, 0.7)             # how long a wave takes to go to and fro
WIDE, NARROW, AWAY = 0.46, 0.30, 0.31     # of a lane: how wide a slide and a wave are, and how far a wave swings
HALVES = (0.0, 0.06, 0.10, 0.14)          # the share of the short boxes that are half blocks, per difficulty
FOLLOW = 200                              # points for a second on a ribbon, times the worth of its colour and the multiplier
SHARP = 100                               # points for a half block, times the same
FINE = 1 / 50                             # seconds from one point of the drawn curve to the next


class Path:
    """Where a ribbon is: `t` in seconds of the song, `x` as shares of the region's width."""

    def __init__(self, kind, t, x, tune, swing=0.0):
        self.kind, self.t, self.x = kind, t, x
        self.tune = tune                         # ((seconds from its start, pitch), ...)
        self.swing = swing                       # a wave: seconds to go to and fro, negative if it starts to the left

    def at(self, now):
        return float(np.interp(now, self.t, self.x))


def _slide(places, columns, tune):
    """places: [(time, lane)]. One soft curve through all of them: it takes the whole time from one to the next, turns
    around gently, and goes on without a stop where the next lane lies further in the same direction."""
    when, lane = np.array(places, float).T
    t = np.append(np.arange(when[0], when[-1], FINE), when[-1])
    long, far = np.diff(when), np.diff(lane)
    pace = far / long                                        # lanes per second, from one place to the next
    slope = np.zeros(len(when))                              # and right at each place: zero where it turns, so it never swings too far
    onward = pace[:-1] * pace[1:] > 0
    slope[1:-1][onward] = 2 / (1 / pace[:-1][onward] + 1 / pace[1:][onward])
    i = np.clip(np.searchsorted(when, t, "right") - 1, 0, len(long) - 1)
    s = (t - when[i]) / long[i]
    x = lane[i] + far[i] * s * s * (3 - 2 * s) + long[i] * s * (1 - s) * (slope[i] * (1 - s) - slope[i + 1] * s)
    return Path("slide", t, (x + 0.5) / columns, tune)


def _wave(start, end, lane, columns, tune, swing):
    t = np.append(np.arange(start, end, FINE), end)
    soft = np.clip((t - start) / 0.15, 0, 1)
    return Path("wave", t, (lane + 0.5 + AWAY * soft * np.sin(2 * np.pi * (t - start) / swing)) / columns, tune, swing)


def _plain(box):
    return box.track not in (WHITE, STONE, *SPECIAL) and not box.partner and box.path is None


def _runs(boxes, a, b, length, colour=None):
    """Runs of ordinary boxes that begin between a and b: [(first, last, colour)], as places in the list."""
    found = []
    for i, first in enumerate(boxes):
        if not a <= first.time < b or not _plain(first) or i and boxes[i - 1].time > first.time - 0.05:
            continue                                         # not from the second one of a pair
        count = {}
        for j in range(i, len(boxes)):
            last, long = boxes[j], boxes[j].time - first.time
            if not _plain(last) or long > length[1]:
                break
            if last.track != "drums":                        # a drum does not sing
                count[last.track] = count.get(last.track, 0) + 1
            if long < length[0] or not count or j + 1 < len(boxes) and boxes[j + 1].time < last.time + 0.05:
                continue
            track = max(count, key=count.get)
            if count[track] >= 2 and count[track] >= 0.4 * (j - i + 1):
                found.append((i, j, track))
    return found


def _places(boxes, step):
    """Where a slide goes: to the lanes of the boxes it replaces, but only as far as it can get at a gentle pace."""
    def towards(place, box):
        far = int((box.time - place[0]) / step + 1e-6)
        return box.time, place[1] + min(max(box.column - place[1], -far), far)

    end, kept = boxes[-1], [(boxes[0].time, boxes[0].column)]
    for box in boxes[1:-1]:
        if box.time - kept[-1][0] >= step and end.time - box.time >= step and box.column != kept[-1][1]:
            kept.append(towards(kept[-1], box))
    if len(kept) > 1 and kept[-1][1] == end.column:
        kept.pop()
    return [*kept, towards(kept[-1], end)]


def add(song, parts, seats, versus, luck, avoid=()):
    """Puts slides, waves and half blocks in the place of ordinary boxes. avoid: [(from, to)] in seconds."""
    keys = [versus and any(s.keyboard for s in seats) or s.keyboard for s in seats]
    for n in range(int(song["seconds"] // EVERY)):
        for group in [range(len(parts))] if versus else [[k] for k in range(len(parts))]:          # in versus: the same for all
            k = group[0]
            wave = (n + (0 if versus else k)) % 2 == 1 and not keys[k]
            boxes, level = parts[k].boxes, seats[k].level
            found = [run for run in _runs(boxes, max(6.0, n * EVERY), (n + 0.8) * EVERY, WAVE if wave else SLIDE)
                     if not any(boxes[run[0]].time < b and boxes[run[1]].time > a for a, b in avoid)]
            if not wave:                                     # it has to go somewhere, and for everybody
                moves = lambda run: min(len({lane for _, lane in _places(parts[m].boxes[run[0]:run[1] + 1], STEP[level - 1])}) for m in group)
                found = [run for run in found if moves(run) > 1]
            if not found:
                continue
            i, j, track = luck.choice(found)
            swing = SWING[level - 1] * luck.choice((-1, 1))
            for m in group:
                part = parts[m]
                old = part.boxes[i:j + 1]
                part.boxes[i:j + 1] = [_ribbon(old, track, part.columns, level, swing if wave else None)]
    for group in [range(len(parts))] if versus else [[k] for k in range(len(parts))]:
        k = group[0]
        if keys[k] or not HALVES[seats[k].level - 1]:
            continue
        for i, box in enumerate(parts[k].boxes):
            if _plain(box) and not box.hold and not box.mate and luck.random() < HALVES[seats[k].level - 1]:
                side = luck.choice((-1, 1))
                for m in group:
                    _halve(parts[m].boxes[i], side, parts[m].columns)


def _ribbon(old, track, columns, level, swing):
    """One box that takes the place of all these."""
    box, last = next(b for b in old if b.track == track), old[-1]
    start = old[0].time
    tune = []
    for b in old:
        if b.track == track and (not tune or b.time - start - tune[-1][0] > 0.12):
            tune.append((round(b.time - start, 2) if tune else 0.0, b.pitch))
    if swing is None:
        box.path = _slide(_places(old, STEP[level - 1]), columns, tuple(tune))
    else:
        box.path = _wave(start, last.time, last.column, columns, tuple(tune), swing)
    box.time, box.hold, box.mate = start, last.time - start, None
    box.column = int(box.path.x[-1] * columns)               # where its block falls
    box.x, box.w = float(box.path.x[0]), (WIDE if swing is None else NARROW) / columns
    box.strength = max(b.strength for b in old)
    return box


def _halve(box, side, columns):
    box.half = side
    box.w /= 2
    box.x = (box.column + 0.5 + side * (0.47 - box.w * columns / 2)) / columns


def draw(c, game, box, alpha, x, width, line, field, gone, now, colour):
    """The part that is still to come, as a band with bright edges. It shines while the ship is on it."""
    path, u = box.path, c.u
    t = path.t[path.t > now]
    if now >= path.t[0]:
        t = np.append(now, t)
    y = line - (game.fall(t) - gone) * field
    seen = y > line - 1.08 * field
    if box.state in ("missed", "caught", "gone") or seen.sum() < 2:
        return
    y, t = y[seen], t[seen]
    at = np.interp(t, path.t, path.x) * width            # points on a straight piece are left out
    bent = np.abs(np.diff(at, 2)) > 0.02 * u
    keep = np.ones(len(t), bool)
    keep[1:-1] = bent
    y, t = y[keep], t[keep]
    middle, half = x + np.interp(t, path.t, path.x) * width, box.w * width / 2
    on = box.state == "holding" and box.on
    lost = box.state == "holding" and not box.on or box.state == "coming" and now > box.time + 0.075
    colour = np.asarray(colour, np.float32)
    left, right = middle - half, middle + half
    corners = np.stack([np.stack([left[:-1], y[:-1]], 1), np.stack([left[1:], y[1:]], 1),
                        np.stack([right[:-1], y[:-1]], 1), np.stack([right[1:], y[1:]], 1)], 1).astype(np.float32)
    beat = 0.5 + 0.5 * np.sin(now * 14)
    c.quads(corners, colour, alpha * (0.5 + 0.2 * beat if on else 0.16 if lost else 0.34))
    edge = lambda at: np.stack([at[:-1], y[:-1], at[1:], y[1:]], 1)
    strength = alpha * (0.4 if lost else 1.0)
    for at in (left, right):
        c.lines(edge(at), 3 * u, colour, strength, glow=0.9 if on else 0.35)
    c.lines(edge(middle), 1.6 * u, BRIGHT, strength * (0.9 if on else 0.35))
    caps = [(left[-1], y[-1], right[-1], y[-1])] if t[-1] == path.t[-1] else []
    if now < path.t[0]:
        c.boxes(left[0], y[0] - 9 * u, 2 * half, 18 * u, colour, alpha)          # its head, like a box
    c.lines(caps, 3 * u, colour, strength, glow=0.35)
