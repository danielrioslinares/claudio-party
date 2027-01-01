"""The screen with the players: a profile for every name, and one for everybody together, which shows how strong the
characters turn out to be."""
import threading

import numpy as np

from . import badges, balance, figures, history
from .characters import CHARACTERS
from .rarity import CALLED, SCALE
from .sdl import Key
from .songlist import PANEL, PICKED
from .vector import BLACK, FAINT, QUIET, RULE, TEXT

GOLD, GOOD, BAD = (248, 212, 78), (120, 230, 150), (255, 130, 120)
RECENT = 1000                                    # the last games that count for the strength of the characters
TABS = ("Overview", "Numbers", "Charts", "Rivals and songs")
number = lambda n: f"{int(n):,}".replace(",", " ")
SHAPES = {c.name: c for c in CHARACTERS}


def day(when):
    """2026-12-28 22:28:00 as 28 Dec 2026."""
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    try:
        return f"{int(when[8:10])} {months[int(when[5:7]) - 1]} {when[:4]}"
    except (ValueError, IndexError):
        return ""


def lasting(seconds):
    return f"{int(seconds // 3600)} h {int(seconds % 3600 // 60)} min" if seconds >= 3600 else f"{int(seconds // 60)} min"


class Profiles:
    """What the screen shows and does. game.Players makes a screen of it."""

    def start(self, app, back):
        """back: goes to the screen before."""
        self.app, self.back = app, back
        self.names = [None, *app.history.names([*app.settings.get("names", []), *(r["name"] for rs in app.scores.runs.values() for r in rs)])]
        self.at, self.scroll, self.down, self.mouse = 0, 0.0, 0.0, (-1, -1)
        self.places, self.button = [], None
        self.tab, self.tabs = 0, []
        self.strength, games = None, app.history.games[-RECENT:]
        threading.Thread(target=lambda: setattr(self, "strength", balance.strength(games)), daemon=False).start()       # takes a moment with many games
        self.pick(0)

    def pick(self, at):
        self.at, self.down = min(max(at, 0), len(self.names) - 1), 0.0
        self.runs = self.app.history.runs(self.names[self.at])
        self.sum = history.summary(self.runs)

    def input(self, e, density):
        if e.kind in ("move", "button", "wheel"):
            self.mouse = (e.x * density, e.y * density)
        if e.kind == "wheel":
            if self.mouse[0] < self.split:
                self.scroll -= e.dy * 60 * self.app.c.u
            else:
                self.down -= e.dy * 2
        elif e.kind == "button" and e.button == 1:
            if self.button.over(self.mouse):
                self.back()
                return
            for at, (x, y, w, h) in self.tabs:
                if x <= self.mouse[0] < x + w and y <= self.mouse[1] < y + h:
                    self.tab = at
                    return
            for at, (x, y, w, h) in self.places:
                if x <= self.mouse[0] < x + w and y <= self.mouse[1] < y + h:
                    self.pick(at)
                    return
        elif e.kind == "key":
            if e.key == Key.ESCAPE and not e.repeat:
                self.back()
            elif e.key in (Key.DOWN, Key.UP):
                self.pick(self.at + (1 if e.key == Key.DOWN else -1))
                self.show = True
            elif e.key in (Key.LEFT, Key.RIGHT):
                self.tab = (self.tab + (1 if e.key == Key.RIGHT else -1)) % len(TABS)
            elif e.key in (Key.PAGE_DOWN, Key.PAGE_UP):
                self.down += 5 if e.key == Key.PAGE_DOWN else -5

    show, split = False, 0

    def paint(self, c, button):
        u, left, right = c.u, 60 * c.u, c.w - 60 * c.u
        self.button, top, foot = button, 158 * u, c.h - 84 * u
        self.split = x = left + min(330 * u, 0.24 * c.w)
        row = 50 * u
        limit = max(0.0, len(self.names) * row - (foot - top))
        if self.show:
            self.scroll, self.show = min(max(self.scroll, (self.at + 1) * row - (foot - top)), self.at * row), False
        self.scroll = min(max(self.scroll, 0.0), limit)
        self.places = []
        for at, name in enumerate(self.names):
            y = top + at * row - self.scroll
            if y + row < top or y > foot:
                continue
            box = (left, y + 2 * u, x - left - 26 * u, row - 4 * u)
            over = box[0] <= self.mouse[0] < box[0] + box[2] and box[1] <= self.mouse[1] < box[1] + box[3] and top <= self.mouse[1] < foot
            if at == self.at or over:
                c.boxes(*box, PICKED if at == self.at else PANEL)
            count = len(self.app.history.runs(name)) if name else len(self.app.history.games)
            c.text(name or "Everybody", left + 14 * u, y + 17 * u, 17 * u, TEXT if at == self.at else QUIET, width=box[2] - 80 * u, squeeze=0.7)
            c.text(count, left + box[2] - 12 * u, y + 19 * u, 13 * u, FAINT, "right")
            if box[1] >= top and box[1] + box[3] <= foot:
                self.places.append((at, box))
        c.boxes(0, 0, x, top, BLACK)                                             # covers rows that slide past both ends
        c.boxes(0, foot, x, c.h - foot, BLACK)
        c.text("Players", left, 40 * u, 44 * u, TEXT, glow=0.8, weight=0.8)
        button.draw(c, right - button.box[2] if button.box[2] else right - 120 * u, 58 * u, self.mouse)
        c.boxes(x - 12 * u, top, 1.5 * u, foot - top, RULE)
        c.text("Up, down: choose    Left, right: other pages    Page up, page down: earlier games    Esc: songs", left, c.h - 46 * u, 14 * u, FAINT)
        px, self.tabs = x + 20 * u, []
        for at, name in enumerate(TABS):
            wide = c.text(name, px, 116 * u, 17 * u, TEXT if at == self.tab else QUIET, glow=0.4 if at == self.tab else 0.0)
            if at == self.tab:
                c.boxes(px, 142 * u, wide, 3 * u, TEXT)
            self.tabs.append((at, (px - 10 * u, 104 * u, wide + 20 * u, 42 * u)))
            px += wide + 44 * u
        x, w = x + 20 * u, right - x - 20 * u
        name = self.names[self.at]
        if self.tab == 0 or not self.runs:
            self.profile(c, x, top + 8 * u, w, foot)
        elif self.tab == 1:
            everybody = self.app.history.runs() if name else None
            heads = [(name, TEXT), ("Everybody", FAINT)] if name else [("Everybody", TEXT)]
            pages, across = figures.pages(1, foot - top - 20 * u, u)
            figures.table(c, pages[0], across, heads, [self.runs, everybody] if name else [self.runs], x, top + 12 * u, w)
        elif self.tab == 2:
            figures.charts(c, self.runs, x, top + 16 * u, w, foot)
        else:
            figures.meetings(c, self.app.history.games, name, self.runs, x, top + 16 * u, w, foot)

    def profile(self, c, x, y, w, foot):
        u, s, everybody = c.u, self.sum, self.names[self.at] is None
        if not s["games"]:
            c.text("No games yet. Every game that is played to its end is kept here", x, y + 20 * u, 18 * u, QUIET, width=w, squeeze=0.6)
            return
        love = s["colours"].most_common(1)
        tiles = [("Games", number(len(self.app.history.games) if everybody else s["games"]), TEXT), ("Time played", lasting(sum(g["seconds"] for g in self.app.history.games) if everybody else s["seconds"]), TEXT),
                 ("Caught", f"{100 * s['caught']:.0f}%" if s["caught"] is not None else "-", TEXT)]
        if not everybody:
            tiles.append(("Versus won", f"{s['won']} of {s['versus']}" if s["versus"] else "-", TEXT))
        tiles.append(("Favourite colour", love[0][0] if love else "-", SCALE[CALLED.index(love[0][0])] if love else TEXT))
        for n, (what, value, colour) in enumerate(tiles):
            at = x + n * w / len(tiles)
            c.text(what, at, y + 4 * u, 11.5 * u, QUIET)
            c.text(value, at, y + 28 * u, 27 * u, colour, width=w / len(tiles) - 14 * u, squeeze=0.5)
        y += 84 * u
        # What they have played, and how it went
        row = 37 * u
        places = (0.05, 0.27, 0.37, 0.52, 0.55)
        c.text("Character", x + places[0] * w, y, 11.5 * u, QUIET)
        for what, at in zip(("Games", "Caught", "Average"), places[1:]):
            c.text(what, x + at * w, y, 11.5 * u, QUIET, "right")
        c.text("Strength, for the same player on the same song" if everybody else "Best", x + (places[4] if everybody else 0.65) * w, y, 11.5 * u, QUIET,
               "left" if everybody else "right", width=0.45 * w if everybody else None)
        c.boxes(x, y + 21 * u, w, 1, RULE)
        y += 26 * u
        for one in s["characters"]:
            middle = y + row / 2
            if one["name"] in SHAPES:
                SHAPES[one["name"]].draw(c, x + 0.02 * w, middle, 12 * u, GOLD, 1.0, 0.3)
            c.text(one["name"], x + places[0] * w, middle - 8 * u, 16 * u, TEXT)
            for value, at in zip((one["games"], f"{100 * one['caught']:.0f}%", number(one["average"])), places[1:]):
                c.text(value, x + at * w, middle - 7.5 * u, 15 * u, QUIET, "right")
            if everybody:
                self.bar(c, one["name"], x + places[4] * w, middle, 0.45 * w)
            else:
                c.text(number(one["best"]), x + 0.65 * w, middle - 7.5 * u, 15 * u, QUIET, "right")
            y += row
        if not everybody:                                                        # the badges, beside the characters
            left, high, top = x + 0.70 * w, 37 * u, y - row * len(s["characters"]) - 26 * u
            c.text("Badges", left, top, 11.5 * u, QUIET)
            for n, badge in enumerate(badges.BADGES):
                bx, by, count = left + (n % 4) * 0.075 * w, top + 26 * u + (n // 4 + 0.5) * high, s["badges"][badge.name]
                badge.draw(c, bx + 13 * u, by, 12 * u, GOLD if count else FAINT, 1.0 if count else 0.6, 0.3 if count else 0.0)
                c.text(count, bx + 31 * u, by - 6.5 * u, 13 * u, TEXT if count else FAINT)
            y = max(y, top + 26 * u + 3 * high)
        self.games(c, x, y + 22 * u, w, foot, everybody)

    def bar(self, c, name, x, middle, w):
        """How strong a character is: a mark, the range in which it lies, and what that allows to say."""
        u, found = c.u, (self.strength or {}).get(name)
        if not found:
            c.text("..." if self.strength is None else "-", x, middle - 7 * u, 14 * u, FAINT)
            return
        share, low, high, _ = found
        wide, zero = 0.42 * w, x + 0.21 * w
        place = lambda v: zero + min(max(v, -0.6), 0.6) / 0.6 * wide / 2
        said = balance.verdict(low, high)
        colour = {"stronger": BAD, "weaker": BAD, "balanced": GOOD}.get(said, QUIET)
        c.boxes(x, middle - 0.5 * u, wide, u, RULE)
        c.boxes(zero - 0.5 * u, middle - 10 * u, u, 20 * u, FAINT)
        c.boxes(place(low), middle - 3 * u, max(2 * u, place(high) - place(low)), 6 * u, colour, 0.45)
        c.boxes(place(share) - 2 * u, middle - 8 * u, 4 * u, 16 * u, colour)
        c.text(f"{100 * share:+.0f}%", x + 0.56 * w, middle - 7.5 * u, 15 * u, colour, "right")
        c.text(said, x + 0.60 * w, middle - 6.5 * u, 13 * u, colour, width=0.40 * w, squeeze=0.6)

    def games(self, c, x, y, w, foot, everybody):
        u, row = c.u, 34 * c.u
        room = int((foot - y - 28 * u) // row)
        if room < 1:
            return
        self.down = min(max(int(self.down), 0), max(0, len(self.runs) - room))
        columns = (("Played", 0.0, "left"), ("Player", 0.13, "left"), ("Song", 0.27 if everybody else 0.13, "left"), ("Character", 0.56, "left"), ("Mode", 0.69, "left"), ("Caught", 0.89, "right"), ("Score", 1.0, "right"))
        for what, at, side in columns:
            if everybody or what != "Player":
                c.text(what, x + at * w, y, 11.5 * u, QUIET, side)
        c.boxes(x, y + 21 * u, w, 1, RULE)
        y += 26 * u
        for g, p in self.runs[self.down:self.down + room]:
            line, won = y + row / 2 - 6.5 * u, history.won(g, p)
            c.text(day(g["when"]), x, line, 13 * u, QUIET)
            if everybody:
                c.text(p["name"], x + 0.13 * w, line, 13 * u, TEXT, width=0.13 * w, squeeze=0.6)
            begin = 0.27 if everybody else 0.13
            c.text(f"{g['title']}  {g['artist']}", x + begin * w, line, 13 * u, TEXT, width=(0.55 - begin) * w)
            c.text(p["character"], x + 0.56 * w, line, 13 * u, QUIET)
            c.text(f"{g['mode']}{', iron' * g['iron']}, {badges.LEVELS[p['level'] - 1].name}", x + 0.69 * w, line, 13 * u, QUIET, width=0.14 * w, squeeze=0.6)
            c.text(f"{100 * p['caught'] / max(1, p['passed']):.0f}%", x + 0.89 * w, line, 13 * u, QUIET, "right")
            c.text(number(p["score"]), x + w, line, 13 * u, GOLD if won else TEXT, "right")
            y += row
