"""Every game that was played to its end, one line each in history.jsonl. A name is a profile: what somebody has played
is found under the name. The file is also what the game is balanced with (see balance.py).

When the game runs from its own folder, history\\COMPUTER.jsonl there is a copy, because the real one is in a folder that
is hard to find. It holds names, so it never goes to GitHub.
"""
import collections
import hashlib
import json
import re
import shutil
import time

from common import profile

NOBODY = re.compile(r"P\d+$")                     # P1, P2 and so on: somebody who gave no name


class History:
    def __init__(self, path, copy=None):
        self.path, self.copy, self.waiting, self.games = path, copy, [], []
        try:
            lines = path.read_text("utf-8").splitlines()
        except (OSError, ValueError):
            lines = []
        for line in lines:
            try:
                game = json.loads(line)
                if isinstance(game["players"], list) and game["when"]:
                    self.games.append(game)
            except (ValueError, KeyError, TypeError):            # a line that was cut off
                continue

    def add(self, game):
        self.games.append(game)
        self.waiting.append(game)

    def save(self):
        """Adds what is new to the end of the file. What was there is never written again."""
        if not self.waiting:
            return
        with open(self.path, "ab+") as out:
            if out.tell():                                       # a line that was cut off must not spoil this one
                out.seek(-1, 2)
                if out.read(1) != b"\n":
                    out.write(b"\n")
            for game in self.waiting:
                out.write((json.dumps(game, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
        self.waiting = []
        if self.copy:
            try:
                self.copy.parent.mkdir(exist_ok=True)
                shutil.copyfile(self.path, self.copy)
            except OSError:                                      # OneDrive may hold it: next time
                pass

    # ------------------------------------------------------------------ profiles
    def runs(self, name=None):
        """(game, player) for everything that somebody has played, the last first. Without a name: everybody."""
        same = name.casefold() if name else None
        return [(g, p) for g in reversed(self.games) for p in g["players"] if not name or p["named"] and p["name"].casefold() == same]

    def names(self, more=()):
        """All profiles, who played last comes first. more: names that are known but have no game here."""
        found = {}
        for name in [*(p["name"] for _, p in self.runs() if p["named"]), *more]:
            if name and not NOBODY.match(name):
                found.setdefault(name.casefold(), name)
        return list(found.values())


def won(game, player):
    """In versus: whether this player had the most points, alone. None in co-op or without another player."""
    if not game["versus"] or len(game["players"]) < 2:
        return None
    best = max(p["score"] for p in game["players"])
    return player["score"] == best and sum(p["score"] == best for p in game["players"]) == 1


def summary(runs):
    """The numbers for a profile."""
    passed = sum(p["passed"] for _, p in runs)
    versus = [w for w in (won(g, p) for g, p in runs) if w is not None]
    colours = collections.Counter()
    for g, p in runs:
        for name, points in p["gained"].items():
            if name in g["hues"]:                                # white is no colour of its own
                colours[g["hues"][name]] += points
    characters = {}
    for g, p in runs:
        characters.setdefault(p["character"], []).append(p)
    return {"games": len(runs), "seconds": sum(g["seconds"] for g, _ in runs), "caught": sum(p["caught"] for _, p in runs) / passed if passed else None,
            "versus": len(versus), "won": sum(versus), "colours": colours, "badges": collections.Counter(b for _, p in runs for b in p["badges"]),
            "characters": sorted(({"name": name, "games": len(ps), "caught": sum(p["caught"] for p in ps) / max(1, sum(p["passed"] for p in ps)),
                                   "average": sum(p["score"] for p in ps) / len(ps), "best": max(p["score"] for p in ps)} for name, ps in characters.items()),
                                 key=lambda c: -c["games"])}


def match(game):
    """A game as Claudio Party keeps it for the profiles. In versus the points decide the places, in co-op there are none."""
    players = []
    for p in game["players"]:
        place = 1 + sum(q["score"] > p["score"] for q in game["players"]) if game["versus"] else None
        stats = {"Points": p["score"], "Caught (%)": round(100 * p["caught"] / max(1, p["passed"]), 1), "Largest group": p["largest"], "Longest chain": p["chain"],
                 "Lanes lost": p["lost"], "Ability used": p["uses"], "Flags": p["flags"], "Badges": len(p["badges"]), "Level": p["level"], "Character": p["character"]}
        players.append(profile.player({"id": p.get("id", ""), "name": p["name"], "elo": p.get("elo")}, place, p["score"], **stats))
    found = profile.match("claudiosurf", game["version"], game["mode"] + (" iron" if game["iron"] else ""), time.time() - game["seconds"], players, game["versus"],
                          song=game["title"], artist=game["artist"], lanes=game["lanes"])
    if "id" in game:                                             # on several PCs: everybody keeps the same match
        found.update(id=hashlib.sha256(str(game["id"]).encode()).hexdigest()[:16], online=True)
    return found


def record(play, version):
    """What is kept of a game that has just ended. Of a game on several PCs: the players at this one."""
    from .characters import CHARACTERS
    from .rarity import CALLED, SCALE
    song = play.entry
    return {"v": 1, "when": time.strftime("%Y-%m-%d %H:%M:%S"), "version": version, "song": song.folder.name, "title": song.title, "artist": song.artist,
            "seconds": round(song.seconds, 1), "mode": "Hot potato" if play.potato else "Versus" if play.versus else play.style, "versus": bool(play.versus),
            "iron": bool(play.iron), "lanes": play.parts[0].columns, "hues": {name: CALLED[SCALE.index(song.palette.colours[name])] for name in song.palette.order}, "changed": sorted({"slow" if b.speed < 1 else "fast" if b.speed > 1 else "echo" for b in play.slow.bends}),
            "players": [{"name": seat.called(k), "named": bool(seat.name), "character": CHARACTERS[seat.character].name, "level": seat.level,
                         "id": seat.card["id"], "elo": seat.card["elo"],
                         "input": "gamepad" if seat.pad else "keyboard" if seat.keyboard else "mouse", "colours": list(t.bundle),
                         "score": int(t.score), "raw": int(t.parts.sum()), "caught": t.caught, "passed": t.passed, "cleared": t.cleared, "largest": t.largest,
                         "joined": t.joined, "lost": t.lost, "empty": t.empty, "chain": t.chain, "uses": t.uses, "doubled": int(t.doubled),
                         "from": {name: int(v) for name, v in t.sources.items()}, "took": dict(t.took), "gained": {name: int(v) for name, v in t.gained.items() if v},
                         "flags": t.flags, "left": sum(b.units for pile in play.wall.piles(k) for b in pile), "tones": {name: [t.got[name], n] for name, n in t.seen.items()},
                         "stats": t.numbers.kept(play.parts[k].columns),
                         "badges": [b.name for b in t.badges], "parts": [int(v) for v in t.parts]}
                        for k, (seat, t) in enumerate(zip(play.seats[:play.own], play.tallies))]}
