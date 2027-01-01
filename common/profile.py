"""Who plays at this PC, and what they have played. Only the standard library here.

A profile is a folder in %LOCALAPPDATA%\\ClaudioParty\\profiles. It never leaves this PC:

profile.json    id, name, when it was made, the small picture, and the ELO of each game (only a copy: the matches decide)
picture.png     the picture as the launcher shows it
matches.jsonl   one line for each match that was played to its end, see `keep`
sessions.jsonl  one line each time a game was open: {"game", "when", "seconds"}. The launcher writes it
people.json     name and small picture of everybody they played with

In a game with friends each PC sends its `card` (id, name, ELO, small picture). At the end the host tells everybody the
same match, and each PC keeps it for its own players. ELO is counted from the matches, so it cannot get out of step.
A copy of all matches goes into the folder history/ next to the launcher, to balance the games with.
"""
import base64
import binascii
import collections
import json
import math
import os
import pathlib
import platform
import re
import secrets
import sys
import tempfile
import time

from .files import read_json, user_folder, write_json

SIDE = 48                                        # the small picture: SIDE x SIDE dots of red, green and blue. No file format, so nothing to break into
START, FAST, SLOW, SETTLED = 1000, 40, 24, 10    # ELO at the beginning, how far one match moves it in the first SETTLED matches, and later
NAME = 12                                        # letters of a name, as many as every game has room for
WRONG = ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError         # what clean_match may raise
GAMES = ("claudiosurf", "claudiohero", "claudiowars", "claudiorillo", "cluno")


if pathlib.Path(sys.argv[0] or "x").name.startswith(("check_", "test_")) and not os.environ.get("CLAUDIO_PROFILES"):
    _test = tempfile.TemporaryDirectory()        # a test that forgets about profiles must not play matches for the real ones
    os.environ.update(CLAUDIO_PROFILES=_test.name + "/profiles", CLAUDIO_HISTORY=_test.name + "/history")


def home():
    return pathlib.Path(os.environ.get("CLAUDIO_PROFILES") or user_folder("ClaudioParty") / "profiles")


def clean_name(text):
    return "".join(c for c in str(text) if c.isprintable()).strip()[:NAME].strip()


def _lines(path):
    """The dictionaries in a file with one JSON text per line. A line that was cut off is left out."""
    try:
        text = path.read_text("utf-8", "replace")
    except OSError:
        return []
    found = []
    for line in text.splitlines():
        try:
            entry = json.loads(line)
            if isinstance(entry, dict):
                found.append(entry)
        except (ValueError, RecursionError):
            continue
    return found


def _add(path, entry):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "ab+") as out:
        if out.tell():                                       # a line that was cut off must not spoil this one
            out.seek(-1, 2)
            if out.read(1) != b"\n":
                out.write(b"\n")
        out.write((json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))


# ------------------------------------------------------------------------------------ ELO
def expected(mine, other):
    """The share of matches that somebody with the ELO `mine` should win against `other`."""
    return 1 / (1 + 10 ** ((other - mine) / 400))


def change(rating, played, match, me):
    """How much one match moves the ELO of player number `me`, who has `rating` after `played` matches. None if it does
    not count: together against the game, alone, or only against computers and people without a profile.
    With several players it is the average of a duel against each of them."""
    mine, players = match["players"][me], match["players"]
    others = [p for n, p in enumerate(players) if n != me and p.get("id") and p.get("elo") is not None and not p.get("bot")]
    if not match.get("ranked") or not others or mine.get("place") is None:
        return None
    won = sum((1 if mine["place"] < p["place"] else 0.5 if mine["place"] == p["place"] else 0) - expected(rating, p["elo"]) for p in others)
    return (FAST if played < SETTLED else SLOW) * match.get("weight", 1) * won / len(others)


# ------------------------------------------------------------------------------------ cards
def clean(raw):
    """A card that another PC sent: {"id", "name", "elo", "rated", "face"}. What makes no sense is left out."""
    raw = raw if isinstance(raw, dict) else {}
    number = lambda v, low, high, other: v if isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high else other
    who = raw.get("id") if isinstance(raw.get("id"), str) and re.fullmatch(r"[0-9a-f]{16}", raw["id"]) else ""
    face = raw.get("face") if isinstance(raw.get("face"), str) else ""
    try:
        face = face if len(base64.b64decode(face, validate=True)) == 3 * SIDE * SIDE else ""
    except (binascii.Error, ValueError):
        face = ""
    return {"id": who, "name": clean_name(raw.get("name", "")), "elo": number(raw.get("elo"), 0, 5000, START) if who else None,
            "rated": int(number(raw.get("rated"), 0, 1e6, 0)), "face": face}


def admit(raw, others, name=""):
    """The card of somebody who comes in with this name in the game. A second window with the same profile does not count
    as another person."""
    card = clean(raw)
    card["name"] = card["name"] if card["id"] and card["name"] else clean_name(name)
    return dict(card, id="", elo=None) if card["id"] and any(c and c["id"] == card["id"] for c in others) else card


def player(card, place=None, score=None, bot=False, **stats):
    """One player of a match."""
    card = card or clean(None)
    return {"id": "" if bot else card["id"], "name": card["name"], "bot": bot, "place": place, "score": score, "elo": None if bot else card["elo"], "stats": stats}


def match(game, version, mode, began, players, ranked=False, weight=1, **about):
    """A match that has just ended. began: time.time() at the start. players: from player(). ranked: may it move the ELO?
    weight: how much, from 0 to 1. about: whatever helps to balance the game."""
    return {"v": 1, "id": secrets.token_hex(8), "game": game, "version": str(version), "mode": mode, "when": int(began), "seconds": round(time.time() - began, 1),
            "online": False, "ranked": bool(ranked), "weight": weight, "players": players, "about": about}


def _finite(v):
    if not math.isfinite(float(v)):
        raise ValueError("number")
    return v


def _stats(raw):
    """What a game counted: numbers and short words."""
    plain = lambda v: isinstance(v, (bool, int)) and abs(v) < 1e15 or isinstance(v, float) and abs(v) < 1e15 or isinstance(v, str) and len(v) <= 60
    return {k[:40]: v for k, v in list(raw.items())[:60] if plain(v)}


def clean_match(raw):
    """A match that the host sent, or ValueError, KeyError, TypeError, AttributeError or OverflowError. Also what this PC has
    saved goes through here: ClaudioWars writes down what its host said."""
    if not re.fullmatch(r"[0-9a-f]{16}", raw["id"]) or raw["game"] not in GAMES or not 1 <= len(raw["players"]) <= 64 or len(json.dumps(raw)) > 400_000:
        raise ValueError("match")
    players = [{"id": p["id"] if re.fullmatch(r"[0-9a-f]{16}", p["id"]) else "", "name": clean_name(p["name"]), "bot": p["bot"] is True,
                "place": None if p["place"] is None else int(p["place"]), "score": None if p["score"] is None else _finite(p["score"]),
                "elo": None if p["elo"] is None else min(5000.0, max(0.0, float(p["elo"]))), "stats": _stats(p["stats"])} for p in raw["players"]]
    return {"v": 1, "id": raw["id"], "game": raw["game"], "version": str(raw["version"])[:12], "mode": str(raw["mode"])[:30], "when": min(max(0, int(raw["when"])), int(time.time()) + 86400),
            "seconds": min(86400.0, max(0.0, float(raw["seconds"]))), "online": raw["online"] is True, "ranked": raw["ranked"] is True,
            "weight": min(1.0, max(0.0, float(raw["weight"]))), "players": players, "about": dict(raw["about"])}


def keep(match, cards=()):
    """Writes a match into every profile of this PC that took part, and into the copy for balancing. cards: of the players,
    for their pictures. Never stops a game: what cannot be written is lost. Returns the profiles."""
    mine = []
    try:
        own = {p.id: p for p in everybody()}
        for n, who in enumerate(match["players"]):
            if who["id"] in own and not any(m.get("id") == match["id"] for m in own[who["id"]].matches()[-20:]):
                own[who["id"]].add(dict(match, me=n), cards)
                mine.append(own[who["id"]])
        copy = _copy()
        if copy and not any(m.get("id") == match["id"] for m in _lines(copy)[-20:]):
            _add(copy, match)
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return mine


def gather():
    """Brings into the copy for balancing what ClaudioWars wrote, which has no Python and only knows the profiles."""
    copy = _copy()
    try:
        there = {m.get("id") for m in _lines(copy)} if copy else None
        for p in everybody() if copy else ():
            for m in p.matches():
                if m["id"] not in there:
                    there.add(m["id"])
                    _add(copy, {k: v for k, v in m.items() if k != "me"})
    except OSError:
        pass


def _copy():
    """history\\COMPUTER.jsonl in the folder of Claudio Party. None when it runs from a single .exe."""
    root = pathlib.Path(__file__).resolve().parents[1]
    computer = re.sub(r"[^\w-]", "", os.environ.get("COMPUTERNAME") or platform.node() or "PC")
    place = pathlib.Path(os.environ["CLAUDIO_HISTORY"]) if os.environ.get("CLAUDIO_HISTORY") else root / "history" if (root / "Claudio Party.pyw").exists() else None
    return place / (computer + ".jsonl") if place else None


# ------------------------------------------------------------------------------------ profiles
class Profile:
    def __init__(self, folder):
        self.folder, data = folder, read_json(folder / "profile.json", {})
        self.id, self.name, self.made = folder.name, clean_name(data.get("name", "")) or "?", data.get("made", 0)
        self.face = clean({"id": self.id, "face": data.get("face")})["face"]
        self._known, self._clean = {}, (None, [])            # file -> (its size, its lines), and the matches that make sense

    @property
    def picture(self):
        return self.folder / "picture.png"

    def _read(self, name):
        path = self.folder / name
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        if self._known.get(name, (None,))[0] != size:
            self._known[name] = size, _lines(path)
        return self._known[name][1]

    def matches(self, game=None):
        raw = self._read("matches.jsonl")
        if self._clean[0] is not raw:
            good = []
            for m in raw:
                try:
                    m = dict(clean_match(m), me=int(m["me"]))
                    if m["players"][m["me"]]["id"] == self.id and m["me"] >= 0:
                        good.append(m)
                except WRONG:            # nothing to show, and nothing to count
                    continue
            self._clean = raw, good
        return [m for m in self._clean[1] if game in (None, m["game"])]

    def sessions(self, game=None):
        return [s for s in self._read("sessions.jsonl") if game in (None, s.get("game")) and isinstance(s.get("seconds"), (int, float)) and isinstance(s.get("when"), (int, float))]

    def people(self):
        return {who: {"name": c["name"], "face": c["face"]} for who, raw in read_json(self.folder / "people.json", {}).items()
                for c in (clean(dict(raw, id=who) if isinstance(raw, dict) else None),) if c["id"]}

    def save(self):
        ratings = {g: {"elo": round(line[-1]), "rated": len(line) - 1} for g in GAMES for line in (self.ratings(g),) if len(line) > 1}
        write_json(self.folder / "profile.json", {"id": self.id, "name": self.name, "made": self.made, "face": self.face, "elo": ratings})

    def add(self, match, cards=()):
        _add(self.folder / "matches.jsonl", match)
        people, new = self.people(), False
        for card in cards:
            if card and card.get("id") and card["id"] != self.id and people.get(card["id"]) != {"name": card["name"], "face": card["face"]}:
                people[card["id"]], new = {"name": card["name"], "face": card["face"] or people.get(card["id"], {}).get("face", "")}, True
        if new:
            write_json(self.folder / "people.json", people)
        self.save()

    def played(self, game, when, seconds):
        """A game was open from `when` on."""
        if seconds >= 1:
            _add(self.folder / "sessions.jsonl", {"game": game, "when": int(when), "seconds": round(seconds)})

    def steps(self, game):
        """[(match, how much it moved the ELO or None, ELO after it)]"""
        rating, played, out = float(START), 0, []
        for m in self.matches(game):
            step = change(rating, played, m, m["me"])
            if step is not None:
                rating, played = rating + step, played + 1
            out.append((m, step, rating))
        return out

    def ratings(self, game):
        """The ELO in a game at the beginning and after each match that counted."""
        return [float(START)] + [rating for _, step, rating in self.steps(game) if step is not None]

    def card(self, game):
        """What the others get to know in a game."""
        line = self.ratings(game)
        return {"id": self.id, "name": self.name, "elo": round(line[-1], 1), "rated": len(line) - 1, "face": self.face}


def everybody():
    """All profiles on this PC, who played last comes first."""
    try:
        found = [Profile(f) for f in home().iterdir() if re.fullmatch(r"[0-9a-f]{16}", f.name) and (f / "profile.json").exists()]
    except OSError:
        return []
    last = lambda p: max([p.made] + [s.get("when", 0) for s in p.sessions()[-1:]] + [m.get("when", 0) for m in p.matches()[-1:]])
    return sorted(found, key=last, reverse=True)


def find(name):
    """The profile on this PC with this name, or None."""
    return next((p for p in everybody() if name and p.name.casefold() == clean_name(name).casefold()), None)


def make(name, face=""):
    """A new profile. Raises ValueError if there is no name, or somebody on this PC has it."""
    name = clean_name(name)
    if not name or find(name):
        raise ValueError("name")
    folder = home() / secrets.token_hex(8)
    folder.mkdir(parents=True)
    write_json(folder / "profile.json", {"id": folder.name, "name": name, "made": int(time.time()), "face": face})
    return Profile(folder)


def sign_in(profile):
    """From now on this one plays here, also when a game is started without the launcher."""
    write_json(home() / "current.json", {"id": profile.id if profile else ""})


def current():
    """Who is signed in, or None."""
    who = os.environ.get("CLAUDIO_PROFILE") or read_json(home() / "current.json", {}).get("id", "")
    folder = home() / str(who)
    return Profile(folder) if re.fullmatch(r"[0-9a-f]{16}", str(who)) and (folder / "profile.json").exists() else None


def card(game, name=None):
    """The card of who is signed in, or of the profile on this PC with this name. Without a profile: only the name."""
    who = current() if name is None else find(name)
    return who.card(game) if who else clean({"name": name or ""})


# ------------------------------------------------------------------------------------ numbers
def hours(profile, game=None):
    """Seconds: while a game was open, and matches outside of that (a game that was started without the launcher)."""
    sessions = profile.sessions(game)
    inside = lambda m: any(s["game"] == m["game"] and s["when"] - 5 <= m["when"] <= s["when"] + s["seconds"] + 5 for s in sessions)
    return sum(s["seconds"] for s in sessions) + sum(m["seconds"] for m in profile.matches(game) if not inside(m))


def won(match):
    """True, False, or None if nobody could win it: alone, or together against the game."""
    mine = match["players"][match["me"]]
    if mine.get("place") is None or len(match["players"]) < 2:
        return None
    return mine["place"] == 1 and sum(p.get("place") == 1 for p in match["players"]) < len(match["players"])


def company(profile):
    """Everybody they played with: [{"id", "name", "face", "matches", "seconds", "won", "lost", "last", "games"}], most matches first.
    won and lost: who came before whom. Computers are left out, and people without a profile, who could be anybody."""
    found, known = {}, profile.people()
    for m in profile.matches():
        mine = m["players"][m["me"]]
        for n, p in enumerate(m["players"]):
            if n == m["me"] or p.get("bot") or not p.get("id") or p["id"] == profile.id:
                continue
            who = found.setdefault(p["id"], {"id": p["id"], "face": "", "matches": 0, "seconds": 0, "won": 0, "lost": 0, "games": collections.Counter()})
            who["name"], who["last"] = p["name"], m["when"]
            who["matches"] += 1
            who["seconds"] += m["seconds"]
            who["games"][m["game"]] += 1
            if None not in (mine.get("place"), p.get("place")):
                who["won"] += mine["place"] < p["place"]
                who["lost"] += mine["place"] > p["place"]
    for who in found.values():
        who["face"] = known.get(who["id"], {}).get("face", "")
    return sorted(found.values(), key=lambda w: -w["matches"])


def numbers(profile, game):
    """What the game counted: [(name, average of this player, best, average of the others or None)], in the order of the last match."""
    mine, others = collections.OrderedDict(), collections.defaultdict(list)
    for m in reversed(profile.matches(game)):
        for n, p in enumerate(m["players"]):
            for name, value in (p.get("stats") or {}).items():
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    (mine.setdefault(name, []) if n == m["me"] else others[name]).append(value)
    average = lambda v: sum(v) / len(v) if v else None
    return [(name, average(v), max(v), average(others.get(name))) for name, v in mine.items()]


def clockwork(profile):
    """Seconds played in each hour of the week: [Monday..Sunday][0..23]."""
    week = [[0.0] * 24 for _ in range(7)]
    for s in profile.sessions() or [{"when": m["when"], "seconds": m["seconds"]} for m in profile.matches()]:
        at, left = s["when"], min(s["seconds"], 86400)
        while left > 0:
            now = time.localtime(at)
            step = min(left, 3600 - now.tm_min * 60 - now.tm_sec)
            week[now.tm_wday][now.tm_hour] += step
            at, left = at + step, left - step
    return week


def streak(profile):
    """(days in a row until today or yesterday, the longest row)."""
    days = sorted({time.strftime("%Y-%m-%d", time.localtime(e["when"])) for e in profile.sessions() + profile.matches()})
    numbers = [int(time.mktime(time.strptime(d + " 12", "%Y-%m-%d %H")) // 86400) for d in days]
    row = best = 0
    for n, day in enumerate(numbers):
        row = row + 1 if n and day - numbers[n - 1] == 1 else 1
        best = max(best, row)
    return (row if numbers and int(time.time() // 86400) - numbers[-1] <= 1 else 0), best
