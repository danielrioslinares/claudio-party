"""What the games that were really played say about the balance of the game, as text.

    python tools/balance_report.py history\\*.jsonl

Needs NumPy: use the game's own Python, %LOCALAPPDATA%\\ClaudioSurf\\python-1\\python.exe
"""
import collections
import glob
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from beatit import balance
from beatit.history import History, summary, won

games, seen = [], {}
for pattern in sys.argv[1:] or [str(pathlib.Path(__file__).resolve().parents[1] / "history" / "*.jsonl")]:
    for file in glob.glob(pattern):
        for g in History(pathlib.Path(file)).games:
            key = g.get("id") or (g["when"], g["song"], str([p["score"] for p in g["players"]]))
            if key not in seen or len(g["players"]) > len(seen[key]["players"]):          # the same file may come twice, and every PC keeps a game that was played together
                seen[key] = g
games = sorted(seen.values(), key=lambda g: g["when"])
if not games:
    sys.exit("No games found")
runs = [(g, p) for g in games for p in g["players"]]
print(f"{len(games)} games, {len(runs)} runs, {len({p['name'].casefold() for _, p in runs if p['named']})} players with a name, {min(g['when'] for g in games)[:10]} to {max(g['when'] for g in games)[:10]}")
print("Versions:", dict(collections.Counter(g["version"] for g in games)), " Modes:", dict(collections.Counter(g["mode"] + ", iron" * g["iron"] for g in games)))

for kind, title in (("character", "Characters"), ("level", "Difficulty (1 easy to 4 expert)"), ("input", "Steering")):
    print(f"\n{title}: points against the average of these, for the same player on the same song")
    for name, (share, low, high, count) in sorted(balance.strength(games, kind).items(), key=lambda i: -i[1][0]):
        print(f"  {str(name):<11}{100 * share:+5.0f}%   between {100 * low:+4.0f}% and {100 * high:+4.0f}%   {count:4} runs   {balance.verdict(low, high)}")

print("\nEach character, plain numbers: caught, lanes lost and uses of the ability per run, badges per run")
for name in sorted({p["character"] for _, p in runs}):
    ps = [p for _, p in runs if p["character"] == name]
    n = len(ps)
    print(f"  {name:<11}{100 * sum(p['caught'] for p in ps) / max(1, sum(p['passed'] for p in ps)):4.0f}%  {sum(p['lost'] for p in ps) / n:5.1f} lost  {sum(p['uses'] for p in ps) / n:6.1f} uses  {sum(len(p['badges']) for p in ps) / n:4.1f} badges")

print("\nWhere the points come from, before the badges")
total = sum(p["raw"] for _, p in runs) or 1
for source, points in sum((collections.Counter(p["from"]) for _, p in runs), collections.Counter()).most_common():
    print(f"  {source:<8}{100 * points / total:5.1f}%")
print(f"  badges and empty lanes add {100 * (sum(p['score'] for _, p in runs) / total - 1):.0f}% on top")

print("\nBadges: in how many runs")
for name, count in summary(runs)["badges"].most_common():
    print(f"  {name:<18}{100 * count / len(runs):4.0f}%")

took = sum((collections.Counter(p["took"]) for _, p in runs), collections.Counter())
print("\nSpecial blocks taken per run:", {k: round(v / len(runs), 2) for k, v in took.items()})
print("Songs that changed: ", dict(collections.Counter(c for g in games for c in g["changed"])), "of", len(games), "games")
close = [sorted((p["score"] for p in g["players"]), reverse=True) for g in games if g["versus"] and len(g["players"]) > 1]
if close:
    print(f"Versus: the second has {100 * sum(s[1] / max(1, s[0]) for s in close) / len(close):.0f}% of the winner's points on average ({len(close)} games)")
