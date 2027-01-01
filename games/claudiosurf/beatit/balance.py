"""How strong each character is, from the games that people have really played.

Average points would mislead: a good player who always takes the same character makes it look strong, and an easy song
does the same. So this explains the points of every run by several things at once, the song with its lanes, the difficulty,
the mode, the player, what they steer with, and the character, and gives each its share (a linear model of the logarithm
of the points). Every share starts at zero and only moves as far as the games say, and it comes with a range: with few
games the range is wide, and then nobody should change the game because of it.
"""
import numpy as np

SPREAD = {"song": 0.6, "level": 0.5, "mode": 0.3, "player": 0.4, "input": 0.2, "character": 0.25}      # how much each kind of thing usually matters
ENOUGH = 0.15                                    # a range of 15% to each side is narrow enough to act on
IDLE = 0.3                                       # who caught less than this was not really playing


def runs(games):
    """The runs that count: [(what explains it, points)]."""
    found = []
    for n, g in enumerate(games):
        for k, p in enumerate(g["players"]):
            if p["score"] > 0 and p["passed"] and p["caught"] / p["passed"] >= IDLE:
                who = p["name"].casefold() if p["named"] else f"nobody {n} {k}"             # P1 may be somebody else every time
                found.append(({"song": (g["song"], g["lanes"], len(p["colours"])), "level": p["level"], "mode": (g["mode"], g["iron"], len(g["players"]) > 1),
                               "player": who, "input": p["input"], "character": p["character"]}, p["score"]))
    return found


def strength(games, kind="character"):
    """{name: (share, low, high, runs)}. A share of 0.1 means 10% more points than the average of all that were played.
    low and high: it is between these with a chance of 98%. With 90% one of
    seven equal characters would look unfair in every other look at the list."""
    found = runs(games)
    if not found:
        return {}
    places = {}
    for what, _ in found:
        for item in what.items():
            places.setdefault(item, len(places))
    x = np.zeros((len(found), len(places) + 1))
    x[:, -1] = 1
    for row, (what, _) in enumerate(found):
        x[row, [places[item] for item in what.items()]] = 1
    y = np.log([points for _, points in found])
    hold = np.array([SPREAD[k] ** -2 for k, _ in places] + [1e-4])
    middle, noise = y.mean(), 0.3 ** 2
    for _ in range(20):                                          # how much runs differ for no reason that is known here
        spread = np.linalg.inv(x.T @ x / noise + np.diag(hold))
        share = spread @ x.T @ (y - middle) / noise
        free = len(y) - np.sum(1 - np.diag(spread) * hold)       # runs that are left to tell the noise
        noise = (np.sum((y - middle - x @ share) ** 2) + 4 * 0.3 ** 2) / (max(free, 0.0) + 4)
    wanted = [(name, at) for (k, name), at in places.items() if k == kind]
    if len(wanted) < 2:                                          # nothing to compare with
        return {}
    against = np.zeros((len(wanted), len(share)))                # each against the average of all of them
    for row, (_, at) in enumerate(wanted):
        against[row, [a for _, a in wanted]] = -1 / len(wanted)
        against[row, at] += 1
    value, wide = against @ share, 2.33 * np.sqrt(np.einsum("ij,jk,ik->i", against, spread, against))
    count = lambda name: sum(what[kind] == name for what, _ in found)
    return {name: (float(np.exp(v) - 1), float(np.exp(v - w) - 1), float(np.exp(v + w) - 1), count(name)) for (name, _), v, w in zip(wanted, value, wide)}


def verdict(low, high):
    """What a range allows to say."""
    return "balanced" if max(-low, high) <= ENOUGH else "stronger" if low > 0 else "weaker" if high < 0 else "not enough games"
