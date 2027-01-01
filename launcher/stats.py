"""What somebody has played: an overview, a page for each game, and the people they played with."""
import time

import pygame as pg

from common import profile
from .page import BAND, INK, LIFT, LINE, PAPER, SOFT, Page, font, mix

DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
MONTHS = "January February March April May June July August September October November December".split()
UP, DOWN = (120, 214, 150), (255, 138, 128)


def span(seconds):
    minutes = round(seconds / 60)
    if seconds < 60:
        return "{:.0f} s".format(seconds)
    return "{} h {} min".format(*divmod(minutes, 60)) if minutes >= 60 else "{} min".format(minutes)


def day(when, year=False):
    t = time.localtime(when)
    return "{} {}{}".format(t.tm_mday, MONTHS[t.tm_mon - 1], " {}".format(t.tm_year) if year or time.time() - when > 300 * 86400 else "")


def count(n, one, many=None):
    return "{} {}".format(n, one if n == 1 else many or one + "s")


def short(v):
    return "–" if v is None else "{:.0f}".format(v) if abs(v) >= 100 or v == int(v) else "{:.1f}".format(v)


def place(n):
    return "{}{}".format(n, "th" if n % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


class Stats(Page):
    def __init__(self, window, tab="Overview"):
        super().__init__(window)
        self.who, self.tab, self.roll = self.w.profile, tab, 0
        self.tabs = ["Overview"] + [g.name for g in self.w.games] + ["People"]
        p = self.who
        self.of = {g.id: {"hours": profile.hours(p, g.id), "steps": p.steps(g.id), "numbers": profile.numbers(p, g.id), "sessions": p.sessions(g.id)} for g in self.w.games}
        for f in self.of.values():
            results = [profile.won(m) for m, _, _ in f["steps"]]
            f["could"], f["won"] = sum(r is not None for r in results), sum(r is True for r in results)
            f["line"] = [float(profile.START)] + [rating for _, step, rating in f["steps"] if step is not None]
        self.week, self.streak, self.people = profile.clockwork(p), profile.streak(p), profile.company(p)

    # ------------------------------------------------------------ the frame around it
    def draw(self, s):
        px = self.px
        s.fill(INK)
        x, y = (self.w.w - px(1220)) // 2, self.w.top + px(28)
        s.blit(self.w.portrait(self.who, (px(250), px(320)), px(42)), (x, y))
        self.say(s, self.who.name, 40, PAPER, x, y + px(332), wide=px(250))
        self.say(s, "Here since " + day(self.who.made, True), 16, SOFT, x, y + px(384))
        for n, (text, action) in enumerate((("Change name or picture", self.edit), ("Another player", self.other), ("Back to the games", self.back))):
            self.button(s, (x, y + px(430 + 56 * n), px(232), px(46)), text, action, size=17)
        x, wide = x + px(290), px(930)
        at = x
        for t in self.tabs:
            g, size = next((g for g in self.w.games if g.name == t), None), font(px(19)).size(t)
            where = pg.Rect(at, y - px(6), size[0], px(40))
            on = t == self.tab
            self.say(s, t, 19, PAPER if on or where.collidepoint(self.w.mouse) else SOFT, at, y)
            if on:
                pg.draw.rect(s, g.colour if g else BAND, (at, y + px(32), size[0], px(5)), border_radius=px(2))
            self.spot(s, where, lambda t=t: self.turn(t), t)
            at += size[0] + px(30)
        y += px(66)
        room = pg.Rect(x, y, wide, self.w.h - y - px(20))
        game = next((g for g in self.w.games if g.name == self.tab), None)
        self.game(s, room, game) if game else self.company(s, room) if self.tab == "People" else self.overview(s, room)

    def turn(self, tab):
        self.tab, self.roll = tab, 0

    def edit(self):
        from .door import Edit
        self.w.open(Edit(self.w, self.who))

    def other(self):
        from .door import Who
        self.w.open(Who(self.w))

    def handle(self, e):
        if e.type == pg.KEYDOWN and e.key in (pg.K_LEFT, pg.K_RIGHT):
            self.turn(self.tabs[(self.tabs.index(self.tab) + (1 if e.key == pg.K_RIGHT else -1)) % len(self.tabs)])
        elif e.type == pg.MOUSEWHEEL:
            self.roll = max(0, self.roll - e.y)
        else:
            return super().handle(e)
        return True

    # ------------------------------------------------------------ overview
    def overview(self, s, r):
        px = self.px
        hours, could, won = (sum(f[k] for f in self.of.values()) for k in ("hours", "could", "won"))
        matches = sum(len(f["steps"]) for f in self.of.values())
        figures = ((span(hours), "played"), (str(matches), "match" if matches == 1 else "matches"), ("{:.0f} %".format(100 * won / could) if could else "–", "won"),
                   (count(self.streak[0], "day"), "in a row, {} at most".format(self.streak[1])), (str(len(self.people)), "friends met"))
        x = r.x
        for value, what in figures:
            a, b = self.say(s, value, 34, PAPER, x, r.y), self.say(s, what, 16, SOFT, x, r.y + px(42))
            x += max(a.w, b.w) + px(44)
        y = r.y + px(92)
        right = [r.x + px(v) for v in (560, 660, 760, 930)]
        for text, at in zip(("Matches", "Won", "ELO", "Last change"), right):
            self.say(s, text, 15, SOFT, at, y, "right")
        self.say(s, "Time", 15, SOFT, r.x + px(150), y)
        most = max([f["hours"] for f in self.of.values()] + [3600])
        y += px(24)
        for g in self.w.games:
            f, row = self.of[g.id], pg.Rect(r.x, y, r.w, px(40))
            pg.draw.line(s, LINE, row.topleft, row.topright)
            self.say(s, g.name, 19, PAPER, r.x, y + px(9))
            bar = px(190) * f["hours"] / most
            if f["hours"]:
                pg.draw.rect(s, g.colour, (r.x + px(150), y + px(13), max(px(3), bar), px(15)), border_top_right_radius=px(4), border_bottom_right_radius=px(4))
            self.say(s, span(f["hours"]) if f["hours"] else "not yet", 17, PAPER if f["hours"] else SOFT, r.x + px(150) + (max(px(3), bar) + px(10) if f["hours"] else 0), y + px(10))
            if g.online:
                rated = len(f["line"]) > 1
                change = f["line"][-1] - f["line"][-2] if rated else 0
                cells = (str(len(f["steps"])), "{:.0f} %".format(100 * f["won"] / f["could"]) if f["could"] else "–", "{:.0f}".format(f["line"][-1]) if rated else "–",
                         "{:+.0f}".format(change).replace("-", "−") if rated else "–")
                for n, (text, at) in enumerate(zip(cells, right)):
                    self.say(s, text, 19, (UP if change > 0 else DOWN) if n == 3 and round(change) else PAPER if text != "–" else SOFT, at, y + px(9), "right")
            self.spots.append((row, lambda g=g: self.turn(g.name), "row " + g.name))
            y += px(40)
        y += px(26)
        self.say(s, "When you play", 21, PAPER, r.x, y)
        y += px(36)
        peak = max(max(map(max, self.week)), 1)
        wide, high, left = px(34), min(px(24), max(px(12), (r.bottom - y - px(24)) // 7)), r.x + px(50)
        for d, hours in enumerate(self.week):
            self.say(s, DAYS[d][:3], 15, SOFT, r.x, y + d * high + (high - px(20)) // 2)
            for h, v in enumerate(hours):
                cell = pg.Rect(left + h * wide, y + d * high, wide - px(2), high - px(2))
                pg.draw.rect(s, mix(LIFT, BAND, (v / peak) ** 0.6) if v else LIFT, cell, border_radius=px(3))
                self.notes.append((cell, "{}, {} to {}\n{}".format(DAYS[d], h, h + 1, span(v) if v else "never")))
        for h in range(0, 25, 6):
            self.say(s, str(h), 15, SOFT, left + h * wide - px(1), y + 7 * high + px(2), "middle" if h else "left")

    # ------------------------------------------------------------ one game
    def game(self, s, r, g):
        px, f = self.px, self.of[g.id]
        steps, line = f["steps"], f["line"]
        if not steps and not f["sessions"]:
            self.say(s, "You haven't played {} yet.".format(g.name), 26, PAPER, r.x, r.y)
            self.button(s, (r.x, r.y + px(56), px(190), px(58)), "Play", lambda: self.start(g), g.colour, 28)
            return
        tell = span(f["hours"]) + " in all"
        if f["sessions"]:
            tell += ", at most {} at once".format(span(max(e["seconds"] for e in f["sessions"])))
        if steps:
            tell += ". {}, {} each".format(count(len(steps), "match", "matches"), span(sum(m["seconds"] for m, _, _ in steps) / len(steps)))
        if f["could"]:
            tell += ". Won {} of {}".format(f["won"], f["could"])
        self.say(s, tell + ".", 19, PAPER, r.x, r.y, wide=r.w)
        y = r.y + px(44)
        box = pg.Rect(r.x, y + px(34), r.w, px(150))
        if len(line) > 1:
            self.say(s, "ELO {:.0f}".format(line[-1]), 24, PAPER, r.x, y)
            self.say(s, "Best {:.0f}. {}.".format(max(line), count(len(line) - 1, "match counts", "matches count")), 17, SOFT, r.right, y + px(6), "right")
            self.curve(s, box, g, [(m, step, rating) for m, step, rating in steps if step is not None])
        else:
            self.say(s, "Minutes each day", 24, PAPER, r.x, y)
            self.say(s, "ELO begins with the first match against somebody who has a profile too." if g.online else "", 17, SOFT, r.right, y + px(6), "right")
            self.bars(s, box, g, f)
        y = box.bottom + px(40)
        if not steps:
            return
        half, high = r.x + px(490), px(25)
        room = max(0, (r.bottom - y - px(30)) // high)
        self.say(s, "On average in a match", 21, PAPER, r.x, y)
        for text, at in (("You", 300), ("Most", 375), ("Others", 450)):
            self.say(s, text, 15, SOFT, r.x + px(at), y + px(6), "right")
        for n, (name, mine, best, others) in enumerate(f["numbers"][:room]):
            at = y + px(34) + n * high
            pg.draw.line(s, LINE, (r.x, at - px(2)), (r.x + px(450), at - px(2)))
            self.say(s, name, 16, PAPER, r.x, at, wide=px(238))
            for value, right, colour in ((mine, 300, PAPER), (best, 375, SOFT), (others, 450, SOFT)):
                self.say(s, short(value), 16, colour, r.x + px(right), at, "right")
        self.say(s, "Last matches", 21, PAPER, half, y)
        self.roll = min(self.roll, max(0, len(steps) - room))
        for n, (m, step, _) in enumerate(list(reversed(steps))[self.roll:self.roll + room]):
            at, mine = y + px(34) + n * high, m["players"][m["me"]]
            pg.draw.line(s, LINE, (half, at - px(2)), (r.right, at - px(2)))
            others = [p["name"] + (" (computer)" if p.get("bot") else "") for k, p in enumerate(m["players"]) if k != m["me"]]
            self.say(s, "{} {}".format(time.localtime(m["when"]).tm_mday, MONTHS[time.localtime(m["when"]).tm_mon - 1][:3]), 16, SOFT, half, at)
            self.say(s, "with " + ", ".join(others) if others else "alone", 16, PAPER, half + px(66), at, wide=px(206))
            if mine.get("place") and others:
                self.say(s, "{} of {}".format(place(mine["place"]), len(m["players"])), 16, PAPER, r.right - px(56), at, "right")
            if step is not None:
                self.say(s, "{:+.0f}".format(step).replace("-", "−"), 16, UP if step > 0 else DOWN if step < 0 else SOFT, r.right, at, "right")
            score = [(p["name"], p.get("score")) for p in m["players"]]
            self.notes.append((pg.Rect(half, at, r.right - half, high), "{}, {}, version {}\n{}".format(m.get("mode", ""), span(m["seconds"]), m.get("version", "?"), ", ".join(
                "{} {}".format(a, short(b)) for a, b in score[:8]))))

    def start(self, g):
        self.w.open(None)
        self.w.choose(self.w.games.index(g))

    def curve(self, s, r, g, steps):
        px = self.px
        line = [float(profile.START)] + [rating for _, _, rating in steps]
        low, high = min(line) - 15, max(line) + 15
        step = next(v for v in (20, 50, 100, 200, 500, 1000) if (high - low) / v < 4.5)
        plot = pg.Rect(r.x + px(46), r.y, r.w - px(60), r.h)
        to = lambda n, v: (plot.x + plot.w * n / (len(line) - 1), plot.bottom - plot.h * (v - low) / (high - low))
        for v in range(int(-(-low // step) * step), int(high) + 1, step):
            pg.draw.line(s, LINE, (plot.x, to(0, v)[1]), (plot.right, to(0, v)[1]))
            self.say(s, str(v), 15, SOFT, plot.x - px(10), to(0, v)[1] - px(10), "right")
        points = [to(n, v) for n, v in enumerate(line)]
        self.smooth(s, points, g.colour)
        pg.draw.circle(s, g.colour, points[-1], px(5))
        if plot.inflate(px(20), px(20)).collidepoint(self.w.mouse):
            n = min(range(len(line)), key=lambda n: abs(points[n][0] - self.w.mouse[0]))
            pg.draw.line(s, SOFT, (points[n][0], plot.y), (points[n][0], plot.bottom))
            pg.draw.circle(s, INK, points[n], px(8))
            pg.draw.circle(s, g.colour, points[n], px(6))
            if n:
                m, move, rating = steps[n - 1]
                others = ", ".join(p["name"] for k, p in enumerate(m["players"]) if k != m["me"])
                text = "{:.0f} ({:+.0f})\n{}, with {}".format(rating, move, day(m["when"]), others)
            else:
                text = "Everybody begins with {}".format(profile.START)
            self.notes.append((plot.inflate(px(20), px(20)), text))

    def smooth(self, s, points, colour):
        """A line of two and a bit pixels without steps."""
        x0, y0 = min(p[0] for p in points) - 8, min(p[1] for p in points) - 8
        w, h = max(p[0] for p in points) - x0 + 8, max(p[1] for p in points) - y0 + 8
        big = pg.Surface((int(w * 2), int(h * 2)), pg.SRCALPHA)
        big.fill((*colour, 0))
        at, thick = [((x - x0) * 2, (y - y0) * 2) for x, y in points], max(3, self.px(5))
        for a, b in zip(at, at[1:]):
            pg.draw.line(big, colour, a, b, thick)
        for p in at:
            pg.draw.circle(big, colour, p, thick / 2)
        s.blit(pg.transform.smoothscale(big, (int(w), int(h))), (x0, y0))

    def bars(self, s, r, g, f):
        """The last 60 days."""
        px, n = self.px, 60
        noon = time.mktime(time.localtime()[:3] + (12, 0, 0, 0, 0, -1))
        days = [time.localtime(noon - 86400 * (n - 1 - k))[:3] for k in range(n)]
        sums = dict.fromkeys(days, 0)
        for e in f["sessions"] or [{"when": m["when"], "seconds": m["seconds"]} for m, _, _ in f["steps"]]:
            d = time.localtime(e["when"])[:3]
            if d in sums:
                sums[d] += e["seconds"] / 60
        most = max(max(sums.values()), 10)
        step = next((v for v in (5, 15, 30, 60, 120, 240) if most / v < 4.5), 480)
        plot = pg.Rect(r.x + px(46), r.y, r.w - px(46), r.h)
        for v in range(0, int(most) + 1, step):
            y = plot.bottom - plot.h * v / most
            pg.draw.line(s, LINE, (plot.x, y), (plot.right, y))
            self.say(s, str(v), 15, SOFT, plot.x - px(10), y - px(10), "right")
        for k, d in enumerate(days):
            x, wide, v = plot.x + plot.w * k / n, plot.w / n, sums[d]
            if v:
                pg.draw.rect(s, g.colour, (x + 1, plot.bottom - plot.h * v / most, min(wide - 2, px(24)), plot.h * v / most), border_top_left_radius=px(4), border_top_right_radius=px(4))
            when = time.mktime(d + (12, 0, 0, 0, 0, -1))
            self.notes.append((pg.Rect(x, plot.y, wide + 1, plot.h), "{}\n{}".format(day(when), span(v * 60) if v else "not played")))
            if k % 14 == 3:
                self.say(s, day(when), 15, SOFT, x + wide if k == n - 1 else x + wide / 2, plot.bottom + px(4), "right" if k == n - 1 else "middle")

    # ------------------------------------------------------------ people
    def company(self, s, r):
        px = self.px
        if not self.people:
            self.say(s, "Nobody yet.", 26, PAPER, r.x, r.y)
            self.say(s, "Everybody with a profile of their own appears here after the first match together.", 18, SOFT, r.x, r.y + px(44))
            return
        high = px(92)
        room = max(1, r.h // high)
        self.roll = min(self.roll, max(0, len(self.people) - room))
        for n, who in enumerate(self.people[self.roll:self.roll + room]):
            y = r.y + n * high
            pg.draw.line(s, LINE, (r.x, y - px(8)), (r.right, y - px(8)))
            s.blit(self.w.portrait(who, (px(70), px(74)), px(10)), (r.x, y))
            self.say(s, who["name"], 24, PAPER, r.x + px(92), y + px(6))
            self.say(s, "{} in {}, last on {}".format(count(who["matches"], "match", "matches"), span(who["seconds"]), day(who["last"])), 16, SOFT, r.x + px(92), y + px(40), wide=px(376))
            x = r.x + px(480)
            for game, times in who["games"].most_common(5):
                g = self.w.game(game)
                if g:
                    pg.draw.rect(s, g.colour, (x, y + px(28), px(12), px(20)), border_radius=px(3))
                    self.notes.append((pg.Rect(x, y + px(20), px(44), px(36)), "{}: {}".format(g.name, count(times, "match", "matches"))))
                    x = self.say(s, str(times), 18, PAPER, x + px(18), y + px(27)).right + px(14)
            total = who["won"] + who["lost"]
            if total:
                bar = pg.Rect(r.right - px(230), y + px(44), px(230), px(12))
                share = round((bar.w - px(2)) * who["won"] / total)
                for where, colour in ((pg.Rect(bar.x, bar.y, share, bar.h), BAND), (pg.Rect(bar.x + share + px(2), bar.y, bar.w - share - px(2), bar.h), (118, 106, 150))):
                    if where.w > 0:
                        pg.draw.rect(s, colour, where, border_radius=px(4))
                self.say(s, "You {}".format(who["won"]), 18, PAPER, bar.x, y + px(14))
                self.say(s, "{} {}".format(who["lost"], who["name"]), 18, PAPER, bar.right, y + px(14), "right")
        if len(self.people) > room:
            self.say(s, "{} of {}. Turn the wheel for more.".format(self.roll + room, len(self.people)), 15, SOFT, r.right, r.bottom - px(10), "right")
