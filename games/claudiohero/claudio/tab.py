"""From the notes that were heard to a tab that a hand can play.

A heard note is [start, length, pitch, strength, sure]. A tab note is [start, length, string, fret], string 0 is the thinnest.
"""
import bisect
import functools

TUNINGS = {"Standard": [64, 59, 55, 50, 45, 40], "Drop D": [64, 59, 55, 50, 45, 38], "Half step down": [63, 58, 54, 49, 44, 39],
           "Whole step down": [62, 57, 53, 48, 43, 38]}
PARTS = ("Melody", "Up to 2 notes", "Up to 3 notes", "Everything")
DETAIL = {"Few notes": 0.62, "Normal": 0.5, "Many notes": 0.36}
SNAPS = {"As played": 0, "1/2 beat": 2, "1/3 beat": 3, "1/4 beat": 4}
FRETS = (4, 5, 7, 9, 12, 15, 19)
START = {"source": "Guitar", "part": "Up to 3 notes", "detail": "Normal", "fret": 12, "tuning": "Standard", "snap": "As played"}
NAMES = "C C# D D# E F F# G G# A A# B".split()


# ------------------------------------------------------------------------------------ time and beats
def beat_of(beats, t):
    """The time as a number of beats, also before the first and after the last one."""
    if len(beats) < 2:
        return t * 2
    i = min(max(bisect.bisect_right(beats, t) - 1, 0), len(beats) - 2)
    return i + (t - beats[i]) / (beats[i + 1] - beats[i])


def time_of(beats, b):
    if len(beats) < 2:
        return b / 2
    i = min(max(int(b // 1), 0), len(beats) - 2)
    return beats[i] + (b - i) * (beats[i + 1] - beats[i])


def snap(beats, t, parts):
    return max(0.0, time_of(beats, round(beat_of(beats, t) * parts) / parts)) if parts else t


# ------------------------------------------------------------------------------------ names of chords
CHORDS = [(name, frozenset(steps)) for name, steps in (                       # semitones above the root, the likelier name first
    ("", (0, 4, 7)), ("m", (0, 3, 7)), ("5", (0, 7)), ("7", (0, 4, 7, 10)), ("m7", (0, 3, 7, 10)), ("maj7", (0, 4, 7, 11)),
    ("7", (0, 4, 10)), ("m7", (0, 3, 10)), ("maj7", (0, 4, 11)), ("sus4", (0, 5, 7)), ("sus2", (0, 2, 7)), ("dim", (0, 3, 6)), ("aug", (0, 4, 8)),
    ("m7b5", (0, 3, 6, 10)), ("dim7", (0, 3, 6, 9)), ("6", (0, 4, 7, 9)), ("m6", (0, 3, 7, 9)), ("add9", (0, 2, 4, 7)), ("madd9", (0, 2, 3, 7)),
    ("7sus4", (0, 5, 7, 10)), ("mmaj7", (0, 3, 7, 11)), ("9", (0, 2, 4, 7, 10)), ("9", (0, 2, 4, 10)), ("m9", (0, 2, 3, 7, 10)), ("maj9", (0, 2, 4, 7, 11)))]


@functools.lru_cache(4096)
def chord_name(pitches):
    """The name of these pitches (a tuple) together, or "" if they have none. C/E: the lowest note is not the root."""
    if not pitches:
        return ""
    bass = min(pitches) % 12
    found = {p % 12 for p in pitches}
    for root in sorted(found, key=lambda p: (p - bass) % 12):                  # the lowest note is the likeliest root
        steps = frozenset((p - root) % 12 for p in found)
        for name, chord in CHORDS:
            if steps == chord:
                return NAMES[root] + name + (f"/{NAMES[bass]}" if root != bass and name != "5" else "")
    return ""


def chords(song):
    """The chords of the tab: [start, end, name]. The same chord played again makes the one before longer."""
    o = {**START, **song.get("options", {})}
    tuning = TUNINGS[o["tuning"]]
    heard = sorted(song["heard"].get(o["source"]) or song["heard"].get("Guitar") or [])
    out = []
    for g in groups(song["notes"]):
        pitches = sorted({tuning[n[2]] + n[3] for n in g})
        if len({p % 12 for p in pitches}) < 2:
            continue
        name = chord_name(tuple(pitches))
        if not name:                                                           # the tab leaves notes out: what else was heard there?
            t = g[0][0]
            near = heard[bisect.bisect_left(heard, [t - 0.06]):bisect.bisect_right(heard, [t + 0.06])]
            loud = max((n[3] for n in near), default=0)
            more = {n[2] for n in near if n[4] >= 0.36 and n[3] >= 0.45 * loud}
            name = chord_name(tuple(sorted(more | set(pitches)))) or "+".join(dict.fromkeys(NAMES[p % 12] for p in pitches))
        start, end = g[0][0], max(n[0] + n[1] for n in g)
        if out:
            last = out[-1]
            if last[2] == name and start - last[1] < 2:
                last[1] = max(last[1], end)
                continue
            last[1] = min(last[1], start)
        out.append([start, end, name])
    return out


# ------------------------------------------------------------------------------------ choosing notes
def groups(notes, reach=0.045):
    """Notes that start together."""
    out = []
    for n in sorted(notes):
        if out and n[0] - out[-1][0][0] <= reach:
            out[-1].append(n)
        else:
            out.append([n])
    return out


def choose(heard, part, sure):
    """Leaves out what is doubtful and what is too much."""
    found = groups([n for n in heard if n[4] >= sure])
    many, kept, last = PARTS.index(part) + 1 if part != "Everything" else 6, [], None
    for g in found:
        best = {}
        for n in g:                                                            # one note for each pitch
            if n[2] not in best or best[n[2]][3] < n[3]:
                best[n[2]] = n
        g = sorted(best.values(), key=lambda n: -n[2])
        loud = max(n[3] for n in g)
        g = [n for n in g if n[3] >= 0.45 * loud]
        if many == 1:
            top = next(n for n in g if n[3] >= 0.6 * loud)
            if last and last[0] + last[1] > top[0] + 0.05 and top[2] < last[2] - 7 and top[3] < 1.3 * last[3]:
                continue                                                       # an accompanying note under the melody
            last, g = top, [top]
        elif len(g) > many:                                                    # the highest, the lowest and the loudest between
            g = [g[0], *sorted(g[1:-1], key=lambda n: -n[3])[:many - 2], g[-1]]
        kept.append(g)
    return kept


# ------------------------------------------------------------------------------------ fingers
def shapes(pitches, tuning, top):
    """All ways to hold these pitches (from high to low): [(cost, lowest fret, highest fret, [(string, fret)])]."""
    out = []

    def go(k, first, held):
        if k == len(pitches):
            down = [f for _, f in held if f]
            low, high = (min(down), max(down)) if down else (0, 0)
            if high - low <= (4 if low > 7 else 3) + (len(down) < 4):
                spread = held[-1][0] - held[0][0] + 1 - len(held)
                out.append(((high - low) * 0.35 + high * 0.1 + (0.6 if low > 4 else 0) + 0.25 * spread + (2 if len(down) > 4 and down.count(low) < 2 else 0), low, high, held))
            return
        for s in range(first, 6):
            fret = pitches[k] - tuning[s]
            if 0 <= fret <= top:
                go(k + 1, s + 1, [*held, (s, fret)])

    go(0, 0, [])
    return sorted(out)[:14]


def finger(chosen, tuning, top):
    """The way through all shapes with the least movement of the hand."""
    before, steps = None, []
    for g in chosen:
        g = sorted(g, key=lambda n: -n[2])
        found = shapes([n[2] for n in g], tuning, top)
        while not found and len(g) > 1:                                        # nobody can hold that: leave one out
            g.pop(len(g) - 2 if len(g) > 2 else 1)
            found = shapes([n[2] for n in g], tuning, top)
        found = found or shapes([n[2] for n in g], tuning, top + 3)
        if not found:
            continue
        ways = []
        for cost, low, high, held in found:
            if before is None:
                ways.append((cost, low or 1, None, held))
                continue
            gap, best = max(0.12, g[0][0] - before[0][0][0]), None
            for k, (past, place, _, old) in enumerate(before[1]):
                move = 0 if not low else low - place if low < place else max(0, high - place - 3)
                total = past + cost + abs(move) * (0.35 + 0.2 / gap)
                if len(held) == len(old) == 1:
                    total += 0.18 * abs(held[0][0] - old[0][0])
                if best is None or total < best[0]:
                    best = total, place + move, k, held
            ways.append(best)
        before = g, ways
        steps.append(before)
    notes = []
    at = min(range(len(steps[-1][1])), key=lambda k: steps[-1][1][k][0]) if steps else 0
    for g, ways in reversed(steps):
        _, _, back, held = ways[at]
        notes += [[n[0], n[1], s, f] for n, (s, f) in zip(g, held)]
        at = back
    return sorted(notes)


def write(song):
    """Writes the tab of a song again from what was heard, with its options."""
    o = {**START, **song.get("options", {})}
    tuning, top, beats = TUNINGS[o["tuning"]], o["fret"], song["beats"]
    heard = song["heard"].get(o["source"]) or song["heard"].get("Guitar") or []
    chosen = choose(heard, o["part"], DETAIL[o["detail"]])
    low, high = tuning[5], tuning[0] + top
    fitted, parts = [], SNAPS[o["snap"]]
    for g in chosen:
        used, start = set(), snap(beats, min(n[0] for n in g), parts)          # a chord starts together
        row = []
        for n in g:
            p = n[2]
            while p < low:
                p += 12
            while p > high:
                p -= 12
            if p not in used:
                used.add(p)
                row.append([start, n[1], p, n[3]])
        if fitted and start - fitted[-1][0][0] < 0.02:                         # two that snapped to one place
            continue
        fitted.append(row)
    notes = finger(fitted, tuning, top)
    ends = {}
    for n in reversed(notes):                                                  # a string can only sound one note at a time
        if n[2] in ends:
            n[1] = min(n[1], ends[n[2]] - n[0])
        n[0], n[1] = round(n[0], 4), round(max(0.05, n[1]), 4)
        ends[n[2]] = n[0]
    song["notes"] = notes
    return notes
