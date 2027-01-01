"""Draws the statistics of stats.py: tables, small charts and the race of a game."""
import collections

import numpy as np

from . import stats
from .history import won
from .rarity import CALLED, SCALE
from .scores import SLOTS
from .vector import FAINT, QUIET, RULE, TEXT

GOLD, GOOD, BAD, PLAIN = (248, 212, 78), (120, 230, 150), (255, 130, 120), (120, 176, 255)
LINES = ((120, 176, 255), (255, 170, 80), (120, 230, 150), (240, 128, 196), (248, 212, 78), (184, 130, 255), (255, 110, 100), (90, 220, 230), (200, 210, 225), (170, 200, 90))
number = lambda n: f"{int(n):,}".replace(",", " ")
ROW, HEAD = 25, 46                               # heights of a figure and of the name of a group


def pages(count, room, u):
    """How the figures are laid out for that many players: a list of pages, each a list of columns, each a list of groups."""
    across = 3 if count <= 3 else 2 if count <= 6 else 1
    columns, used = [[]], 0.0
    for title, figures in stats.FIGURES:
        tall = (HEAD + ROW * len(figures)) * u
        if columns[-1] and used + tall > room:
            columns.append([])
            used = 0.0
        columns[-1].append((title, figures))
        used += tall
    across = min(across, len(columns))
    return [columns[n:n + across] for n in range(0, len(columns), across)], across


def table(c, page, across, heads, runs, x, y, w, single=False):
    """single: only one game, so nothing is an average. heads: [(name, colour)] of the columns of numbers. runs: the runs that belong to each."""
    u, gap = c.u, 44 * c.u
    wide = (w - gap * (across - 1)) / across
    each = min(118 * u, 0.62 * wide / len(heads))
    for n, column in enumerate(page):
        left, top = x + n * (wide + gap), y
        for title, figures in column:
            c.text(title, left, top + 6 * u, 15 * u, TEXT, glow=0.3)
            for k, (name, colour) in enumerate(heads):
                c.text(name, left + wide - (len(heads) - 1 - k) * each, top + 8 * u, 12 * u, colour, "right", width=each - 10 * u, squeeze=0.7)
            c.boxes(left, top + 30 * u, wide, 1, RULE)
            top += 36 * u
            for figure in figures:
                if single and figure.name in ("Average score", "Won"):
                    continue
                name = figure.name.replace(", per game", "").replace(" per game", "").replace("Best score", "Score") if single else figure.name
                c.text(name, left, top + 5 * u, 12.5 * u, QUIET, width=wide - each * len(heads) - 6 * u, squeeze=0.75)
                for k, own in enumerate(runs):
                    c.text(figure.text(own), left + wide - (len(heads) - 1 - k) * each, top + 5 * u, 13 * u, TEXT, "right", width=each - 8 * u, squeeze=0.6)
                top += ROW * u
            top += (HEAD - 36) * u


def race(c, players, x, y, w, h):
    """The points of all players while the song went on. players: [(name, colour, points of each part)]."""
    u = c.u
    totals = [np.concatenate([[0.0], np.cumsum(parts)]) for _, _, parts in players]
    most, right = max(1.0, *(t[-1] for t in totals)), w - 190 * u
    c.text("Points during the song, before the badges", x, y - 24 * u, 12.5 * u, QUIET)
    c.boxes(x, y + h * np.array([0.0, 0.5, 1.0]), right, 1, RULE)
    c.text(number(most), x + right, y - 20 * u, 11 * u, FAINT, "right")
    taken = []
    for (name, colour, _), total in sorted(zip(players, totals), key=lambda p: -p[1][-1]):
        px, py = x + np.linspace(0, right, SLOTS + 1), y + h - total / most * h
        c.lines(np.stack([px[:-1], py[:-1], px[1:], py[1:]], 1), 2.6 * u, colour, glow=0.35)
        at = max([py[-1] - 7 * u, *(t + 18 * u for t in taken[-1:])])                # names do not cover each other
        taken.append(at)
        c.text(name, x + right + 14 * u, at, 13 * u, colour, width=170 * u, squeeze=0.7)


def _panel(c, title, note, x, y, w, h):
    u = c.u
    c.text(title, x, y, 14 * u, TEXT)
    c.text(note, x, y + 22 * u, 11 * u, FAINT, width=w, squeeze=0.7)
    c.boxes(x, y + h, w, 1.5 * u, RULE)
    return x, y + 58 * u, w, h - 58 * u


def _bars(c, box, shares, colours, labels=(), foot=()):
    """Upright bars. shares: 0 to 1. labels go over them, foot under them."""
    u, (x, y, w, h), n = c.u, box, len(shares)
    if not n:
        return
    step = min(w / n, 90 * u)
    left, tall = x + (np.arange(n) + 0.1) * step, np.maximum(np.asarray(shares, float) * (h - 4 * u), 1.0)
    c.boxes(left, y + h - tall, 0.8 * step, tall, np.asarray(colours, np.float32), 0.9)
    for k, text in enumerate(labels):
        c.text(text, left[k] + 0.4 * step, y + h - tall[k] - 17 * u, 11 * u, TEXT, "centre", width=step, squeeze=0.6)
    for k, text in enumerate(foot):
        c.text(text, left[k] + 0.4 * step, y + h + 7 * u, 11 * u, QUIET, "centre", width=step, squeeze=0.6)


def charts(c, runs, x, y, w, foot):
    """Six small charts for these runs, which come with the newest first."""
    u, gap = c.u, 46 * c.u
    wide, high = (w - 2 * gap) / 3, (foot - y - 78 * u) / 2
    place = lambda n: (x + n % 3 * (wide + gap), y + n // 3 * (high + 48 * u), wide, high)
    last = runs[:40][::-1]
    most = max(p["score"] for _, p in last)
    _bars(c, _panel(c, "Score of each game", f"The last {len(last)}, the newest at the right. Best: {number(most)}. Gold: won", *place(0)),
          [p["score"] / max(1, most) for _, p in last], [GOLD if won(g, p) else PLAIN for g, p in last])
    _bars(c, _panel(c, "Caught in each game", "The same games. Full height is 100%", *place(1)),
          [p["caught"] / max(1, p["passed"]) for _, p in last], [PLAIN] * len(last))
    lanes = collections.Counter(g["lanes"] for g, p in runs if p.get("stats"))
    box = _panel(c, "Caught in each lane", f"In games with {lanes.most_common(1)[0][0]} lanes, from left to right" if lanes else "From the next game on", *place(2))
    if lanes:
        rows = np.sum([p["stats"]["lane"] for g, p in runs if p.get("stats") and g["lanes"] == lanes.most_common(1)[0][0]], 0)
        shares = rows[:, 0] / np.maximum(rows[:, 1], 1)
        _bars(c, box, shares * 0.86, [PLAIN] * len(shares), [f"{100 * s:.0f}%" for s in shares], [n + 1 for n in range(len(shares))])
    got = {name: np.zeros(2) for name in CALLED}
    for g, p in runs:
        for track, pair in p.get("tones", {}).items():
            if track in g["hues"]:
                got[g["hues"][track]] += pair
    seen = [name for name in CALLED if got[name][1]]
    box = _panel(c, "Caught of each colour", "From common to rare" if seen else "From the next game on", *place(3))
    shares = [got[name][0] / got[name][1] for name in seen]
    _bars(c, box, np.array(shares) * 0.86, [SCALE[CALLED.index(name)] for name in seen], [f"{100 * s:.0f}%" for s in shares], seen)
    parts = np.sum([np.array(p["parts"], float) / max(1, sum(p["parts"])) for _, p in runs if p.get("parts")] or [np.zeros(SLOTS)], 0)
    _bars(c, _panel(c, "When the points come", "From the start of a song to its end, all games together", *place(4)), parts / max(parts.max(), 1e-9), [PLAIN] * len(parts))
    sources = collections.Counter()
    for _, p in runs:
        for name, points in p.get("from", {}).items():
            sources[name] += points
    left, top, wide, high = _panel(c, "Where the points come from", "Before the badges", *place(5))
    total, row = max(1, sum(sources.values())), min(30 * u, high / max(1, len(sources)))
    for n, (name, points) in enumerate(sources.most_common()):
        middle = top + (n + 0.5) * row
        c.text({"stone": "stones"}.get(name, name).capitalize(), left, middle - 6 * u, 12 * u, QUIET)
        c.boxes(left + 0.32 * wide, middle - 0.3 * row, max(1.0, 0.5 * wide * points / total), 0.6 * row, PLAIN, 0.9)
        c.text(f"{100 * points / total:.1f}%", left + wide, middle - 6 * u, 12 * u, TEXT, "right")


def lists(c, columns, rows, x, y, w, foot):
    """A plain table. columns: [(title, share of the width where it stands, side)]. Cells may be (text, colour)."""
    u = c.u
    for title, at, side in columns:
        c.text(title, x + at * w, y, 11.5 * u, QUIET, side)
    c.boxes(x, y + 21 * u, w, 1, RULE)
    y += 28 * u
    ends = [n for n, (_, _, side) in enumerate(columns) if side == "left"]
    for row in rows[:max(0, int((foot - y) // (32 * u)))]:
        for n, ((_, at, side), cell) in enumerate(zip(columns, row)):
            text, colour = cell if isinstance(cell, tuple) else (cell, TEXT if n == 0 else QUIET)
            room = (columns[n + 1][1] - at) * w - 70 * u if n in ends and n + 1 < len(columns) else None
            c.text(text, x + at * w, y + 9 * u, 14 * u, colour, side, width=room, squeeze=0.8)
        y += 32 * u


def meetings(c, games, name, runs, x, y, w, foot):
    """Who beats whom, and how it goes on each song."""
    u, half = c.u, (w - 50 * c.u) / 2
    if name:
        c.text("Against others, in versus", x, y, 15 * u, TEXT, glow=0.3)
        rows = [(r["name"], r["games"], (f"{r['won']} : {r['lost']}", GOOD if r["won"] > r["lost"] else BAD if r["won"] < r["lost"] else TEXT), f"{100 * r['mine'] / max(1, r['theirs']):.0f}%", " ".join(r["last"][:6]))
                for r in stats.rivals(games, name)]
        lists(c, (("Player", 0, "left"), ("Games", 0.45, "right"), ("Won : lost", 0.63, "right"), ("Points", 0.77, "right"), ("Newest first", 1.0, "right")), rows, x, y + 36 * u, half, foot)
        if not rows:
            c.text("No versus game yet against somebody with a name", x, y + 74 * u, 14 * u, QUIET, width=half, squeeze=0.6)
    else:
        c.text("Who wins, in versus", x, y, 15 * u, TEXT, glow=0.3)
        found = {}
        for g, p in runs:
            result = won(g, p)
            if result is not None and p["named"]:
                one = found.setdefault(p["name"].casefold(), [p["name"], 0, 0, 0])
                one[1], one[2], one[3] = one[1] + 1, one[2] + result, one[3] + p["score"]
        rows = [(n, count, f"{100 * wins / count:.0f}%", number(points / count)) for n, count, wins, points in sorted(found.values(), key=lambda f: -f[2] / f[1])]
        lists(c, (("Player", 0, "left"), ("Games", 0.5, "right"), ("Won", 0.7, "right"), ("Average score", 1.0, "right")), rows, x, y + 36 * u, half, foot)
    x += half + 50 * u
    c.text("Songs", x, y, 15 * u, TEXT, glow=0.3)
    rows = [(s["title"], s["games"], f"{100 * s['got'] / max(1, s['all']):.0f}%", number(s["sum"] / s["games"]), (number(s["best"]), GOLD)) for s in stats.songs(runs)]
    lists(c, (("Song", 0, "left"), ("Games", 0.55, "right"), ("Caught", 0.68, "right"), ("Average", 0.84, "right"), ("Best", 1.0, "right")), rows, x, y + 36 * u, half, foot)
