"""What the saved matches say about the balance of each game.

    python tools/balance.py [game] [--version 0.28]

Reads history/*.jsonl, where every PC that plays from this folder adds its matches (see common/profile.py). For each game it
shows how long a match takes, how often the better player wins, and for each number that the game counts: its average for the
winners and for the others, and in how many matches the winner had the larger one. Near 50 % it does not matter for winning.
Near 0 or 100 % it decides the game, which may be right (points) or a sign that something is too strong.
"""
import collections
import pathlib
import statistics
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from common import profile


def matches(folder):
    """Every match once: several PCs may have kept the same one."""
    found = {}
    for file in sorted(pathlib.Path(folder).glob("*.jsonl")):
        for m in profile._lines(file):
            try:
                found[m["id"]] = profile.clean_match(m)
            except profile.WRONG:
                continue
    return sorted(found.values(), key=lambda m: m["when"])


def report(found, say=print):
    against = [m for m in found if len(m["players"]) > 1 and len({p["place"] for p in m["players"]} - {None}) > 1]
    minutes = [m["seconds"] / 60 for m in found]
    say("{} matches, {} of them against each other. Half of them last {:.0f} to {:.0f} minutes.".format(
        len(found), len(against), *(statistics.quantiles(minutes, n=4)[::2] if len(minutes) > 1 else minutes * 2)))
    for mode, n in collections.Counter(m["mode"] for m in found).most_common():
        say("  {:<24}{:>5}".format(mode or "-", n))
    fair = [(a, b) for m in against for a in m["players"] for b in m["players"] if a["place"] and b["place"] and a["place"] < b["place"]
            and None not in (a["elo"], b["elo"]) and abs(a["elo"] - b["elo"]) >= 50]
    if fair:
        say("Who has at least 50 ELO more comes in front in {:.0f} % of {} pairs. Near 50 % the game is luck.".format(100 * sum(a["elo"] > b["elo"] for a, b in fair) / len(fair), len(fair)))
    numbers = collections.OrderedDict()
    for m in against:
        best = min(p["place"] for p in m["players"] if p["place"])
        for name in {n: 0 for p in m["players"] for n, v in p["stats"].items() if isinstance(v, (int, float)) and not isinstance(v, bool)}:
            won = [p["stats"][name] for p in m["players"] if p["place"] == best and name in p["stats"]]
            lost = [p["stats"][name] for p in m["players"] if p["place"] != best and name in p["stats"]]
            if won and lost:
                line = numbers.setdefault(name, ([], [], []))
                line[0].extend(won), line[1].extend(lost)
                a, b = statistics.mean(won), statistics.mean(lost)
                line[2].append(1 if a > b else 0.5 if a == b else 0)
    if numbers:
        say("\n{:<34}{:>10}{:>10}{:>18}".format("Average in a match", "winners", "others", "winner had more"))
    for name, (won, lost, more) in numbers.items():
        say("{:<34}{:>10.1f}{:>10.1f}{:>16.0f} %".format(name[:33], statistics.mean(won), statistics.mean(lost), 100 * statistics.mean(more)))


if __name__ == "__main__":
    words = sys.argv[1:]
    only = words[words.index("--version") + 1] if "--version" in words else None
    everything = [m for m in matches(ROOT / "history") if only in (None, m["version"])]
    for game in profile.GAMES:
        found = [m for m in everything if m["game"] == game]
        if found and (not words or words[0] in (game, "--version")):
            print("\n{}\n{}".format(game.upper(), "-" * 72))
            report(found)
    if not everything:
        print("No matches yet in {}".format(ROOT / "history"))
