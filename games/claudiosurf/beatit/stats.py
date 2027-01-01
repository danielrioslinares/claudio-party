"""Statistics: what is counted during a game, and the figures that the results and the profiles show.

A figure is worked out from the games that were kept (see history.record), so a new one also covers older games, as far
as they have what it needs. FIGURES is the list. To add one, write a line there.
"""
import collections

SIZES = (4, 6, 8, 12, 16)                        # units of a group, for the list of how large they were


class Numbers:
    """Counts for one player in one game."""

    def __init__(self):
        self.lane_got, self.lane_all = collections.Counter(), collections.Counter()
        self.streak = self.longest = 0
        self.off, self.aimed, self.side = 0.0, 0, 0.0            # how far from the middle of the boxes, in lanes, and to which side
        self.halves, self.half_all = 0, 0
        self.kinds, self.kind_all = collections.Counter(), collections.Counter()              # seconds on slides and waves, and how long they were
        self.travel, self.place = 0.0, None                      # lanes that the ship has crossed
        self.seconds, self.times, self.full, self.leading = 0.0, 0.0, 0.0, 0.0
        self.top, self.peak = 1, 0.0
        self.groups, self.group_units, self.cascades, self.best = 0, 0, 0, 0
        self.words, self.overtook, self.before = collections.Counter(), 0, 0

    def catch(self, box, seat, columns):
        self.streak += 1
        self.longest = max(self.longest, self.streak)
        self.lane_got[box.column] += 1
        self.lane_all[box.column] += 1
        self.halves += bool(box.half)
        self.half_all += bool(box.half)
        if not seat.keyboard and not box.path:
            off = (seat.x - box.x) * columns
            self.off, self.side, self.aimed = self.off + abs(off), self.side + off, self.aimed + 1

    def miss(self, box):
        self.streak = 0
        self.lane_all[box.column] += 1
        self.half_all += bool(box.half)
        if box.path:
            self.kind_all[box.path.kind] += box.hold

    def follow(self, box, seconds):
        if not box.held and box.path.kind and not box.away:      # the first moment: its whole length counts, also what was missed before
            self.kind_all[box.path.kind] += box.hold
            box.away = 1e-9
        self.kinds[box.path.kind] += seconds * box.on

    def clear(self, units, points, cascade):
        self.groups += 1
        self.group_units += units
        self.cascades += cascade > 0
        self.best = max(self.best, points)

    def moment(self, seconds, place, times, full, leads):
        self.travel += abs(place - self.place) if self.place is not None else 0.0
        self.place = place
        self.seconds += seconds
        self.times += times * seconds
        self.full += full * seconds
        self.leading += seconds * leads
        self.top, self.peak = max(self.top, times), max(self.peak, full)

    def kept(self, columns):
        """What goes into the history."""
        r = lambda v: round(float(v), 3)
        return {"lane": [[self.lane_got[n], self.lane_all[n]] for n in range(columns)], "streak": self.longest, "off": r(self.off), "side": r(self.side), "aimed": self.aimed,
                "half": [self.halves, self.half_all], "slide": [r(self.kinds["slide"]), r(self.kind_all["slide"])], "wave": [r(self.kinds["wave"]), r(self.kind_all["wave"])],
                "travel": r(self.travel), "seconds": r(self.seconds), "times": r(self.times), "full": r(self.full), "lead": r(self.leading), "top": self.top, "peak": r(self.peak),
                "groups": self.groups, "units": self.group_units, "cascades": self.cascades, "best": int(self.best), "words": dict(self.words), "overtook": self.overtook, "before": int(self.before)}


class Figure:
    """how: "share" and "mean" add up the first and the second number of all games and divide them, "most" takes the
    highest one, "sum" adds them. `of` gives (first, second), or None if the game does not have it."""

    def __init__(self, name, how, form, of):
        self.name, self.how, self.form, self.of = name, how, form, of

    def value(self, runs):
        """runs: [(game, player)]. Returns a number, or None."""
        found = []
        for g, p in runs:
            try:
                one = self.of(g, p, p.get("stats") or {})
            except (KeyError, IndexError, TypeError, ZeroDivisionError):         # an older game
                continue
            if one is not None:
                found.append(one if isinstance(one, tuple) else (one, 1))
        if not found:
            return None
        if self.how == "most":
            return max(a for a, _ in found)
        first, second = sum(a for a, _ in found), sum(b for _, b in found)
        return first if self.how == "sum" else first / second if second else None

    def text(self, runs):
        value = self.value(runs)
        if value is None:
            return "-"
        return {"%": lambda: f"{100 * value:.0f}%", "n": lambda: f"{value:,.0f}".replace(",", " "), "1": lambda: f"{value:,.1f}".replace(",", " "),
                "2": lambda: f"{value:.2f}", "x": lambda: f"×{value:.1f}", "s": lambda: f"{value:.0f} s", "±": lambda: f"{abs(100 * value):.0f}% " + ("right" if value > 0 else "left")}[self.form]()


def _won(g, p):
    from .history import won
    w = won(g, p)
    return None if w is None else (int(w), 1)


def _against(g, p):
    """Points next to the best of the others."""
    others = [q["score"] for q in g["players"] if q is not p]
    return (p["score"] / max(others), 1) if g["versus"] and others and max(others) else None


_from = lambda name: lambda g, p, s: (p["from"].get(name, 0), sum(p["from"].values()))
_took = lambda name: lambda g, p, s: p["took"].get(name, 0)

FIGURES = (
    ("Catching", (
        Figure("Caught", "share", "%", lambda g, p, s: (p["caught"], p["passed"])),
        Figure("Blocks per minute", "mean", "1", lambda g, p, s: (60 * p["caught"], g["seconds"])),
        Figure("Longest streak", "most", "n", lambda g, p, s: s["streak"]),
        Figure("Half blocks caught", "share", "%", lambda g, p, s: tuple(s["half"]) if s["half"][1] else None),
        Figure("Time on slides", "share", "%", lambda g, p, s: tuple(s["slide"]) if s["slide"][1] else None),
        Figure("Time on waves", "share", "%", lambda g, p, s: tuple(s["wave"]) if s["wave"][1] else None),
        Figure("Distance from the middle, in lanes", "mean", "2", lambda g, p, s: (s["off"], s["aimed"])),
        Figure("Aims too far to the", "mean", "±", lambda g, p, s: (s["side"], s["aimed"])),
        Figure("Lanes crossed per minute", "mean", "n", lambda g, p, s: (60 * s["travel"], s["seconds"])))),
    ("Building", (
        Figure("Groups per game", "mean", "1", lambda g, p, s: s["groups"]),
        Figure("Units per group", "mean", "1", lambda g, p, s: (s["units"], s["groups"])),
        Figure("Largest group", "most", "n", lambda g, p, s: p["largest"]),
        Figure("Groups from a cascade", "share", "%", lambda g, p, s: (s["cascades"], s["groups"])),
        Figure("Longest cascade", "most", "n", lambda g, p, s: p["chain"]),
        Figure("Caught units that cleared", "share", "%", lambda g, p, s: (s["units"], s["units"] + p.get("left", 0)) if "left" in p else None),
        Figure("Stack filled on average", "mean", "%", lambda g, p, s: (s["full"], s["seconds"])),
        Figure("Lanes lost per game", "mean", "1", lambda g, p, s: p["lost"]),
        Figure("Flags made", "sum", "n", lambda g, p, s: p["flags"]))),
    ("Points", (
        Figure("Best score", "most", "n", lambda g, p, s: p["score"]),
        Figure("Average score", "mean", "n", lambda g, p, s: p["score"]),
        Figure("Per second, before badges", "mean", "n", lambda g, p, s: (p["raw"], g["seconds"])),
        Figure("Per caught block, before badges", "mean", "n", lambda g, p, s: (p["raw"], p["caught"])),
        Figure("Best single group", "most", "n", lambda g, p, s: s["best"]),
        Figure("Average multiplier", "mean", "x", lambda g, p, s: (s["times"], s["seconds"])),
        Figure("Added by badges and difficulty", "mean", "%", lambda g, p, s: (p["score"] - s["before"], s["before"])),
        Figure("Badges per game", "mean", "1", lambda g, p, s: len(p["badges"])),
        Figure("Words of praise per game", "mean", "1", lambda g, p, s: sum(s["words"].values())))),
    ("Extras", (
        Figure("Ability used per minute", "mean", "1", lambda g, p, s: (60 * p["uses"], g["seconds"])),
        Figure("Golden blocks per game", "mean", "1", _took("golden")),
        Figure("Double blocks per game", "mean", "1", _took("double")),
        Figure("Points from doubling", "share", "%", lambda g, p, s: (p["doubled"], p["raw"])),
        Figure("Points from golden blocks", "share", "%", _from("golden")),
        Figure("Points from ribbons", "share", "%", lambda g, p, s: _from("ribbons")(g, p, s) if s else None),
        Figure("Points from half blocks", "share", "%", lambda g, p, s: _from("half blocks")(g, p, s) if s else None))),
    ("Versus", (
        Figure("Won", "share", "%", lambda g, p, s: _won(g, p)),
        Figure("Points next to the best rival", "mean", "%", lambda g, p, s: _against(g, p)),
        Figure("Time in the lead", "share", "%", lambda g, p, s: (s["lead"], s["seconds"]) if g["versus"] and len(g["players"]) > 1 else None),
        Figure("Took the lead, per game", "mean", "1", lambda g, p, s: s["overtook"] if g["versus"] and len(g["players"]) > 1 else None))),
)


def rivals(games, name):
    """Versus games against each other player with a name: [{name, games, won, lost, share, last}], the most games first.
    share: this player's points for every point of the rival, on average. last: "W", "L" or "D", the newest first."""
    found, me = {}, name.casefold()
    for g in reversed(games):
        if not g["versus"]:
            continue
        for p in g["players"]:
            if not p["named"] or p["name"].casefold() != me:
                continue
            for q in g["players"]:
                if q["named"] and q["name"].casefold() != me:
                    one = found.setdefault(q["name"].casefold(), {"name": q["name"], "games": 0, "won": 0, "lost": 0, "mine": 0, "theirs": 0, "last": []})
                    one["games"] += 1
                    one["won"] += p["score"] > q["score"]
                    one["lost"] += p["score"] < q["score"]
                    one["mine"], one["theirs"] = one["mine"] + p["score"], one["theirs"] + q["score"]
                    one["last"].append("W" if p["score"] > q["score"] else "L" if p["score"] < q["score"] else "D")
    return sorted(found.values(), key=lambda r: -r["games"])


def songs(runs):
    """How it went on every song: [{title, games, best, average, caught}], the most played first."""
    found = {}
    for g, p in runs:
        one = found.setdefault(g["song"], {"title": g["title"], "games": 0, "best": 0, "sum": 0, "got": 0, "all": 0})
        one["games"] += 1
        one["best"], one["sum"] = max(one["best"], p["score"]), one["sum"] + p["score"]
        one["got"], one["all"] = one["got"] + p["caught"], one["all"] + p["passed"]
    return sorted(found.values(), key=lambda s: (-s["games"], -s["best"]))
