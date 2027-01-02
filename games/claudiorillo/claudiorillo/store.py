"""What is remembered on this computer: settings, statistics and the host's leaderboard."""
import json, os, sqlite3, time, uuid
from common.files import read_json, user_folder, write_json


def folder():
    d = os.environ.get("CLAUDIORILLO_DATA") or str(user_folder("Claudiorillo"))
    os.makedirs(d, exist_ok=True)
    return d


def load(name, default):
    return read_json(os.path.join(folder(), name), default)


def save(name, v):
    write_json(os.path.join(folder(), name), v, indent=1)


def settings():
    s = dict(token=uuid.uuid4().hex, nick="", color=0, lang="es", ip="", room="", voice=True, sound=True)
    s.update(load("settings.json", {}))
    save("settings.json", s)
    return s


def pictures():
    for base in (os.path.expanduser("~/Pictures"), os.path.expanduser("~")):
        if os.path.isdir(base):
            d = os.path.join(base, "Claudiorillo")
            os.makedirs(d, exist_ok=True)
            return d


class Stats:
    def __init__(self):
        self.path = os.path.join(folder(), "stats.db")
        d = self._db()
        with d:
            d.execute("create table if not exists games(at real, mode text, won integer, score integer, players integer, stat text)")
        d.close()

    def _db(self):
        return sqlite3.connect(self.path)

    def add(self, m):
        won = None if m["won"] is None else int(m["won"])
        d = self._db()
        with d:
            d.execute("insert into games values(?,?,?,?,?,?)", (time.time(), m["mode"], won, m["score"], m["players"], json.dumps(m["stat"])))
        d.close()

    def summary(self):
        d = self._db()
        rows = d.execute("select mode, won, score, stat from games order by at").fetchall()
        d.close()
        s = dict(games=len(rows), wins=0, contests=0, streak=0, best_streak=0, duo=0, guess_best=0)
        for mode, won, score, st in rows:
            if won is None:
                if mode == "guess":
                    s["duo"] = max(s["duo"], score)
            else:
                s["contests"] += 1
                s["wins"] += won
                s["streak"] = s["streak"] + 1 if won else 0
                s["best_streak"] = max(s["best_streak"], s["streak"])
            for k, v in json.loads(st).items():
                if k == "guess_best":
                    if v:
                        s[k] = min(s[k] or 1e9, v)
                else:
                    s[k] = s.get(k, 0) + v
        return s
