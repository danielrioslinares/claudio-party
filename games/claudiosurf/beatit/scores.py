"""The best runs on every song: for the list of high scores, and for the phantoms, earlier runs to play against.

A run is what one player did: name, character, difficulty, lanes, points, and the points of each of SLOTS equal parts of
the song. A phantom only plays against somebody with the same difficulty and the same number of lanes.
"""
from common.files import read_json, write_json

SLOTS = 32
KEPT = 8                                         # runs per song, difficulty and number of lanes


class Scores:
    def __init__(self, path):
        self.path, self.changed = path, False
        self.runs = read_json(path, {})

    def top(self, song, count=5):
        """The best runs on this song, whatever the difficulty."""
        return sorted(self.runs.get(song, ()), key=lambda r: -r["score"])[:count]

    def phantom(self, song, level, lanes):
        """The run to play against, or None."""
        return next((r for r in self.top(song, 9999) if (r["level"], r["lanes"]) == (level, lanes) and len(r["parts"]) == SLOTS), None)

    def add(self, song, name, character, level, lanes, score, parts, mode):
        """Keeps this run if it is one of the best, and the best of this name. Returns it, or None."""
        run = {"name": name, "character": character, "level": level, "lanes": lanes, "score": int(score), "mode": mode, "parts": [int(p) for p in parts]}
        if run["score"] <= 0:
            return None
        same = lambda r: (r["level"], r["lanes"]) == (level, lanes)
        runs = self.runs.get(song, [])
        before = next((r for r in runs if same(r) and r["name"] == name), None)
        if before and before["score"] >= run["score"]:
            return None
        group = sorted([r for r in runs if same(r) and r is not before] + [run], key=lambda r: -r["score"])[:KEPT]
        if run not in group:
            return None
        self.runs[song] = [r for r in runs if not same(r)] + group
        self.changed = True
        return run

    def save(self):
        if self.changed:
            write_json(self.path, self.runs)
            self.changed = False
