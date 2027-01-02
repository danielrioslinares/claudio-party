"""The pages where the work is shown: the reveals of every mode, votes included."""
import time
import pygame as pg
from . import gif, i18n
from .i18n import t
from .lobby import thumb
from .ui import BLU, CARD, COR, GRN, INK, LINE, MUT, PAPER, SHADE, SKY, YEL

BROWN, DEEP = (110, 84, 10), (20, 70, 110)
RATIO = 822 / 1200


class Shows:
    # ------------------------------------------------------------ pieces
    def spoken(self):
        """True once the current sentence may be shown: the moment its voice starts."""
        if self.gate:
            if self.sound.waiting(*self.gate) and time.monotonic() < self.gate_until:
                return False
            secs = self.sound.speak(*self.gate) or 1.2 + len(self.gate[0]) / 15       # without a voice: time to read it
            self.heard = (time.monotonic() + secs + .1, self.said)
            self.gate = None
        if self.heard and time.monotonic() >= self.heard[0]:
            self.client.send({"k": "heard", "s": self.heard[1]})
            self.heard = None
        return True

    def next_button(self, u, s, x, y, w=130, h=48):
        if s["you"] == s["host"] and not s.get("locked") and u.button(t("next"), x, y, w, h, BLU, 16):
            self.client.send({"k": "next"})

    def star_button(self, u, s, x, y, w=190, h=48):
        on = s["mystar"] is True
        if u.button(t("starred" if on else "star"), x, y, w, h, YEL if on else PAPER, 16):
            self.client.send({"k": "star", "i": 0})

    def count(self, u, n, x, y):
        """So many stars."""
        for i in range(min(n, 10)):
            u.icon("st_star5", x + i * 24, y - 12, 24, YEL)

    def tag(self, u, text, x, y, c=INK, face=None, maxw=400):
        """A small label on top of a drawing. Returns its width."""
        w = min(maxw, u.width(text, 14, "B") + 24 + (24 if face else 0))
        u.box(x, y, w, 30, c, 8)
        if face:
            self.portrait(x + 18, y + 15, 10, face)
        u.text(text, x + 12 + (24 if face else 0), y + 15, 14, INK if c in (YEL, SKY, PAPER) else PAPER, "B", maxw=w - 20 - (24 if face else 0))
        return w

    def stack(self, u, parts, x, y, w, edge=()):
        """A monster: its parts one under the other. Returns the height."""
        h = w * RATIO
        u.box(x + 4, y + 5, w, h * len(parts), SHADE, 4)
        for k, i in enumerate(parts):
            self.sheets.draw(u, i, x, y + k * h, w, h, False)
        return h * 3

    def save_monster(self, parts):
        def make(path):
            out = pg.Surface((1200, 822 * 3))
            for k, i in enumerate(parts):
                out.blit(self.sheets.full(i), (0, 822 * k))
            pg.image.save(out, path)
        self.keep(make)

    def save_sheet(self, u, s, i, x, y, w=130, h=48):
        if u.button(t("savepng"), x, y, w, h, PAPER, 14):
            self.keep(lambda path: pg.image.save(self.sheets.full(i), path))

    # ------------------------------------------------------------ medley
    def p_intro(self, u, s):
        m = s["coming"]
        if self.bar(u, t("medley"), f"{t('round')} {s['round']} {t('of')} {s['rounds']}"):
            return
        u.card(240, 130, 800, 560)
        u.text(t("coming"), 640, 168, 18, MUT, "N", "c")
        u.text(t(m), 640, 214, 42, INK, "D", "c", 740)
        q = u.rect(444, 252, 392, 236)
        u.scr.blit(thumb(m, q.size, False), q)
        u.para(t("d_" + m), 300, 512, 680, 20, INK, "N", "c", lines=5)
        self.next_button(u, s, 575, 712)

    # ------------------------------------------------------------ broken sentence with three people
    def p_reveal(self, u, s):
        if self.bar(u, self.head(s), f"{t('story')} {s['book']} {t('of')} {s['books']}", False):
            return
        k = s["step"]
        if self.hero_id != s["sheet"] and s["sheet"] in self.sheets.ops:       # gets the drawing ready while the sentence is read
            self.hero_id = s["sheet"]
            self.view.load(self.sheets.ops.get(s["sheet"], []), s["replay"] if k < 2 else 0, True)
        if k == 0:
            self.view.feed()
        now = self.spoken()
        u.card(32, 92, 330, 176, YEL)
        u.text(f"{self.who(s.get('author'))['nick']} {t('wrote')}" if k >= 2 else t("someonewrote"), 52, 118, 14, BROWN, maxw=290)
        if k or now:
            u.para(s["text"], 52, 134, 290, 21 if len(s["text"]) > 45 else 24, INK, "D", lines=5)
        else:
            u.text(t("listen"), 52, 156, 20, (150, 116, 20), "D")
        if k >= 1:
            self.view.draw(u, 384, 92, 858, 588)
            self.tag(u, f"{t('drawingby')} {self.who(s['artist'])['nick']}", 396, 104)
        if k >= 2:
            u.card(32, 286, 330, 184)
            u.text(t("whowrote"), 52, 314, 19, INK, "D")
            ar, g = self.who(s["artist"]), s["guess"]
            self.portrait(80, 368, 24, ar)
            u.text(f"{ar['nick']} {t('thinks') if g else t('noguess')}", 118, 356, 14, MUT, maxw=228)
            if g:
                u.text(self.who(g)["nick"], 118, 382, 20, INK, "D", maxw=228)
                ok = g == s["author"]
                self.tag(u, t("right") if ok else t("wrong"), 52, 416, GRN if ok else COR)
        if k >= 3:
            u.card(32, 488, 330, 192, SKY)
            u.text(f"{self.who(s['describer'])['nick']} {t('described')}", 52, 514, 14, DEEP, maxw=290)
            d = s["desc"] or t("nodesc")
            if k > 3 or now:
                u.para(d, 52, 530, 290, 21 if len(d) > 45 else 24, INK, "D", lines=5)
            else:
                u.text(t("listen"), 52, 552, 20, (30, 90, 135), "D")
        u.card(32, 698, 1210, 84)
        if k >= 4:
            if s["closed"]:
                if s["mark"]:
                    m = f"{s['mark']:.1f}".replace(".", "," if i18n.LANG == "es" else ".").removesuffix(",0").removesuffix(".0")
                    w = u.text(f"{t('meaning')}: {m} {t('of')} 5", 60, 740, 24, INK, "D")
                    u.text(f"+{s['gain']}", 60 + w + 24, 740, 26, GRN if s["gain"] else COR, "D")
                    u.text(t("each"), 60 + w + 100, 741, 15, MUT, maxw=280)
                else:
                    u.text(t("novotes"), 60, 740, 24, MUT, "D")
            else:
                u.text(t("survive"), 60, 724, 20, INK, "D", maxw=290)
                u.text(f"{t('scale')}   {t('votes')}: {s['voted']}/{len(s['voters'])}", 60, 754, 14, MUT, maxw=290)
                if s["you"] in s["voters"]:
                    for v, c in enumerate((COR, (255, 138, 61), YEL, (150, 205, 90), GRN), 1):
                        x = 366 + (v - 1) * 76
                        if s["myvote"] == v:
                            u.box(x - 5, 711, 78, 62, INK, 12)
                        if u.button(str(v), x, 716, 68, 48, c, 24, tc=INK):
                            self.client.send({"k": "vote", "v": v})
                else:
                    u.text(t("cantvote"), 376, 740, 16, MUT, maxw=360)
                if s["you"] != s["artist"] and u.button(t("starred" if s["mystar"] else "star"), 766, 716, 170, 48, YEL if s["mystar"] else PAPER, 16):
                    self.client.send({"k": "vote", "star": not s["mystar"]})
        if k >= 1 and u.button(t("savepng"), 950, 716, 130, 48, PAPER, 14):
            self.save_png(self.view)
        if k >= 4 and not s["closed"]:             # the vote has its time, and nobody can skip it
            self.clock_left(u, 1094, 716)
        else:
            self.next_button(u, s, 1094, 716)

    def clock_left(self, u, x, y, tot=15):
        l = self.left() or 0
        u.text(f"{int(l + .99)} s", x + 65, y + 13, 22, COR if l < 6 else INK, "D", "c")
        u.box(x, y + 32, 130, 12, LINE, 6)
        u.box(x, y + 32, max(8, 130 * min(1, l / tot)), 12, COR if l < 6 else GRN, 6)

    # ------------------------------------------------------------ photocopy and longer chains
    def p_album(self, u, s):
        if self.bar(u, self.head(s), f"{t('chain')} {s['book']} {t('of')} {s['books']}", False):
            return
        now = self.spoken()
        n, step = s["total"], s["step"]
        cols, w, gap = (3, 390, 406) if n <= 6 else (4, 296, 305)
        h = round(w * RATIO)
        y0 = 88 if n > 3 else 200
        votes = s.get("votes", [])
        worst = max(votes.count(j) for j in range(1, n)) if votes else 0
        for j, c in enumerate(s["cells"]):
            x, y = (39 if cols == 3 else 32) + j % cols * gap, y0 + j // cols * (h + 16)
            if c is None:
                u.box(x, y, w, h, (35, 104, 98), 12)
                continue
            blamed = votes.count(j)
            mine = s["vote"] and s["myvote"] == j and j
            if mine or (blamed and blamed == worst):
                u.box(x - 7, y - 7, w + 14, h + 14, YEL if mine else COR, 12)
            by = self.who(c["by"]) if "by" in c else None
            if c.get("sheet"):
                self.sheets.draw(u, c["sheet"], x, y, w, h)
                self.tag(u, f"{by['nick']}  {c['secs']} s", x + 10, y + 10, face=by, maxw=w - 20)
                if c.get("guess"):
                    ok = j and s["cells"][j - 1] and c["guess"] == s["cells"][j - 1].get("by")
                    self.tag(u, f"{self.who(c['guess'])['nick']}?  {t('right') if ok else t('wrong')}", x + 10, y + h - 40, GRN if ok else COR, maxw=w - 20)
            else:
                first = j == 0
                u.card(x, y, w, h, YEL if first else SKY)
                u.text(t("gameasked") if "gift" in c else f"{by['nick']} {t('wrote')}", x + 22, y + 32, 15, BROWN if first else DEEP, maxw=w - 44)
                text = c.get("gift") or c.get("text") or t("nodesc")
                if j < step or now:
                    size = 30 if len(text) < 34 and w > 300 else 25 if len(text) < 60 and w > 300 else 20
                    u.para(text, x + 22, y + 56, w - 44, size, INK, "D", lines=5)
                else:
                    u.text(t("listen"), x + 22, y + 76, 22, BROWN if first else DEEP, "D")
            if blamed:
                self.tag(u, f"{blamed} {t('votesof') if blamed > 1 else t('votesof')[:-1]}", x + w - 98, y + h - 40, COR)
            if s["vote"] and j and u.click(x, y, w, h):
                self.client.send({"k": "blame", "i": j})
        if step < n:
            self.next_button(u, s, 1100, 716)
            return
        u.card(39, 672, 1202, 110)
        links = [(j, self.who(c["by"])) for j, c in enumerate(s["cells"]) if j and c]
        if s["vote"]:
            u.para(t("whobroke"), 62, 690, 220, 20, INK, "D", lines=2)
            u.text(f"{t('votes')}: {s['voted']}/{sum(p['on'] for p in s['players'])}", 62, 762, 14, MUT)
            many = links + [(0, None)]
            bw = min(150, 800 / len(many))
            for i, (j, p) in enumerate(many):
                x, on = 292 + i * bw, s["myvote"] == j
                o = u.over(x, 690, bw - 8, 74)
                u.box(x, 690, bw - 8, 74, YEL if on else (255, 249, 232) if o else PAPER, 10)
                u.box(x, 690, bw - 8, 74, INK if on else LINE, 10, 2)
                if p:
                    self.portrait(x + (bw - 8) / 2, 714, 15, p)
                u.text(p["nick"] if p else t("nobody"), x + (bw - 8) / 2, 746 if p else 727, 14, INK, "B", "c", bw - 16)
                if u.click(x, 690, bw - 8, 74):
                    self.client.send({"k": "blame", "i": j})
            self.clock_left(u, 1100, 704)
            return
        pts = {int(j): v for j, v in (s.get("points") or {}).items()}
        bw = min(190, 1030 / max(1, len(links)))
        for i, (j, p) in enumerate(links):
            x = 66 + i * bw
            self.portrait(x + 20, 727, 20, p)
            u.text(p["nick"], x + 48, 716, 15, INK, "B", maxw=bw - 54)
            u.text(f"+{pts.get(j, 0)}", x + 48, 740, 20, GRN if pts.get(j, 0) >= 40 else COR, "D")
        self.next_button(u, s, 1100, 704)

    # ------------------------------------------------------------ monster
    def p_parade(self, u, s):
        if self.bar(u, self.head(s), f"{t('monster')} {s['book']} {t('of')} {s['books']}", False):
            return
        now = self.spoken()
        self.stack(u, s["parts"], 150, 90, 336)
        done = s["step"] >= 3
        u.card(560, 150, 640, 210, YEL if done else CARD)
        u.text(t("monstername"), 592, 192, 18, BROWN if done else MUT)
        if done and now:
            u.para(s["title"] or "?", 592, 218, 576, 42 if len(s["title"]) < 24 else 32, INK, "D", lines=2)
            u.text(f"{t('namedby')} {self.who(s['namer'])['nick']}", 592, 334, 14, BROWN)
        u.card(560, 384, 640, 210)
        for k, i in enumerate(s["by"][:len(s["parts"])]):
            p = self.who(i)
            self.portrait(600, 424 + k * 62, 21, p)
            u.text(p["nick"], 636, 424 + k * 62, 19, INK, "B", maxw=250)
            u.text(t(f"k_part{k}").split(maxsplit=1)[1], 1168, 424 + k * 62, 17, MUT, "N", "r")
        if done and u.button(t("savepng"), 560, 716, 150, 48, PAPER, 15):
            self.save_monster(s["parts"])
        self.next_button(u, s, 1070, 716)

    def _zoo(self, u, s, act):
        """All the monsters side by side, or in two rows."""
        M = s["monsters"]
        rows = [M] if len(M) <= 5 else [M[:(len(M) + 1) // 2], M[(len(M) + 1) // 2:]]
        room_h = 590 / len(rows)
        i = 0
        for r, row in enumerate(rows):
            w = min(260, 1210 / len(row) - 20, (room_h - 44) / 3 / RATIO)
            h = w * RATIO
            left = 640 - (len(row) * (w + 20) - 20) / 2
            for m in row:
                x, y = left + (i - (0 if not r else len(rows[0]))) * (w + 20), 88 + r * room_h
                u.box(x + 3, y + 4, w, h * 3, SHADE, 4)
                for k, n in enumerate(m["parts"]):
                    self.sheets.draw(u, n, x, y + k * h, w, h, False)
                for k in range(3):
                    Y, on = y + k * h, s["picks"].get(str(k)) == i
                    if on:
                        u.box(x - 5, Y - 3, w + 10, h + 6, YEL, 8, 6)
                        u.disc(x + w - 18, Y + 18, 15, YEL)
                        u.icon("check", x + w - 30, Y + 6, 24, INK)
                    if act and k in m["own"]:
                        u.box(x + 6, Y + h - 26, 52, 20, PAPER, 6)
                        u.text(t("yours"), x + 32, Y + h - 16, 12, MUT, "N", "c")
                    elif act and u.over(x, Y, w, h):
                        u.hot = True
                        if not on:
                            u.box(x - 3, Y - 1, w + 6, h + 2, BLU, 8, 4)
                        if u.down:
                            act(k, i)
                u.text(m["title"] or "?", x + w / 2, y + 3 * h + 18, 15, PAPER, "D", "c", w + 14)
                i += 1

    def p_best(self, u, s):
        if self.bar(u, self.head(s)):
            return
        self._zoo(u, s, (lambda part, i: self.client.send({"k": "best", "part": part, "i": i})) if s["vote"] else None)
        if s["vote"]:
            u.card(39, 696, 1202, 84)
            u.text(t("bestsub"), 66, 724, 19, INK, "D", maxw=1140)
            for k in range(3):
                on = str(k) in s["picks"]
                u.icon("check", 66 + k * 220, 742, 24, GRN if on else LINE)
                u.text(t(f"best{k}"), 96 + k * 220, 754, 16, INK if on else MUT, "B" if on else "N")
            u.text(f"{s['voted']}/{sum(p['on'] for p in s['players'])} {t('havevoted')}", 1214, 754, 15, MUT, "N", "r")
        else:
            self.next_button(u, s, 575, 716)

    def p_champion(self, u, s):
        if self.bar(u, self.head(s), t("champion"), False):
            return
        for k, c in enumerate(s["champ"]):
            y = 88 + k * 232
            p, m = self.who(c["by"]), s["monsters"][c["b"]]
            u.card(32, y, 660, 216)
            self.sheets.draw(u, m["parts"][k], 50, y + 16, 268, 184)
            u.text(t(f"best{k}"), 346, y + 42, 24, INK, "D")
            u.text(m["title"] or "?", 346, y + 74, 16, MUT, maxw=320)
            self.portrait(368, y + 136, 24, p)
            u.text(p["nick"], 402, y + 136, 20, INK, "B", maxw=160)
            u.text(f"+{c['votes'] * 50}", 666, y + 136, 28, GRN if c["votes"] else MUT, "D", "r")
        u.card(716, 88, 532, 680, YEL)
        u.para(t("champion"), 1062, 112, 176, 27, INK, "D", "c", lines=2)
        parts = [s["monsters"][c["b"]]["parts"][k] for k, c in enumerate(s["champ"])]
        self.stack(u, parts, 736, 108, 312)
        if u.button(t("savepng"), 1072, 640, 156, 48, PAPER, 16):
            self.save_monster(parts)
        self.next_button(u, s, 1072, 704, 156)

    # ------------------------------------------------------------ cartoon, tale and many hands
    def p_cinema(self, u, s):
        if self.bar(u, self.head(s), f"{t('film')} {s['book']} {t('of')} {s['books']}", False):
            return
        F = s["frames"]
        ready = all(i in self.sheets.pics for i in F)
        if not ready or self.reel != s["book"]:
            self.reel, self.reel0 = s["book"], time.monotonic()
            for i in reversed(F):
                self.sheets.want(i)
        k = int((time.monotonic() - self.reel0) / .35) % len(F)
        self.sheets.draw(u, F[k], 32, 88, 850, 582)
        u.card(906, 88, 342, 582)
        u.text(t("byframe"), 930, 120, 20, INK, "D", maxw=300)
        step = min(50, 400 / len(F))
        for i, n in enumerate(s["by"]):
            y, p = 142 + i * step, self.who(n)
            c = PAPER if i == k else INK
            u.box(922, y, 310, step - 5, INK if i == k else PAPER, 8)
            u.text(i + 1, 944, y + step / 2 - 2, 16, c, "D", "c")
            self.portrait(982, y + step / 2 - 2, min(14, step / 2 - 5), p)
            u.text(p["nick"], 1006, y + step / 2 - 2, 15, c, "B" if i == k else "N", maxw=210)
        if s["scene"]:
            u.text(f"{t('background')}: {self.who(s['scene'])['nick']}", 930, 560, 14, MUT, maxw=300)
        self.count(u, s["stars"], 930, 588)
        self.star_button(u, s, 922, 608, 150)
        if u.button(t("savegif"), 1082, 608, 150, 48, SKY, 16, not ready):
            pics = [self.sheets.pics[i] for i in F]
            self.keep(lambda path: gif.write(path, [pg.transform.smoothscale(p, (720, 493)) for p in pics], 350), "gif")
        w = min(145, (1216 - 130 if s["you"] == s["host"] else 1216) / len(F) - 8)
        for i, n in enumerate(F):
            x = 32 + i * (w + 8)
            if i == k:
                u.box(x - 4, 684, w + 8, w * RATIO + 8, YEL, 7)
            self.sheets.draw(u, n, x, 688, w, w * RATIO, False)
        self.next_button(u, s, 1118, 716)

    def p_story(self, u, s):
        if self.bar(u, self.head(s), f"{t('story')} {s['book']} {t('of')} {s['books']}", False):
            return
        now, step, n = self.spoken(), s["step"], max(1, s["total"])
        self.hero(u, s["cover"], 32, 92, 690, 473)
        p = self.who(s["artist"])
        self.tag(u, f"{t('coverby')} {p['nick']}", 44, 104, face=p)
        u.card(32, 586, 690, 192)
        u.para(t("starhint"), 60, 606, 634, 18, INK, "D", lines=2)
        got = s["got"]
        if u.button(t("starcover"), 60, 696, 220, 52, YEL if s["mystar"] == 0 else PAPER, 16):
            self.client.send({"k": "star", "i": 0})
        self.count(u, got.count(0), 62, 678)
        self.save_sheet(u, s, s["cover"], 296, 696, 150, 52)
        self.next_button(u, s, 562, 696, 132, 52)
        h = min(125, 690 / n - 12)
        for i, q in enumerate(s["told"]):
            y, on = 92 + i * (h + 12), i + 1 == step
            if on and not now:
                continue
            u.card(748, y, 500, h, (255, 240, 196) if on else CARD)
            if on:
                u.box(748, y, 500, h, YEL, 12, 4)
            self.portrait(784, y + h / 2, 20, self.who(q["by"]))
            size = 20 if len(q["text"]) < 62 else 17
            lines = 1 if u.width(q["text"], size, "D") <= 354 else 2 if len(q["text"]) < 70 or h < 90 else 3
            u.para(q["text"], 820, y + h / 2 - lines * size * .65, 354, size, INK, "D", lines=lines)
            mine, k = s["mystar"] == i + 1, got.count(i + 1)
            u.icon("st_star5", 1192, y + h / 2 - 18, 36, YEL if mine or k else LINE)
            if k:
                u.text(k, 1210, y + h / 2 + 1, 13, INK, "B", "c")
            if u.click(1182, y, 66, h):
                self.client.send({"k": "star", "i": i + 1})

    def p_growth(self, u, s):
        if self.bar(u, self.head(s), s["text"], False):
            return
        S, step = s["stages"], s["step"]
        k = min(step, len(S) - 1)
        self.sheets.draw(u, S[k], 32, 88, 850, 582)
        u.card(906, 88, 342, 582)
        u.text(f"{t('drawing')} {s['book']} {t('of')} {s['books']}", 930, 122, 20, INK, "D")
        for i, n in enumerate(s["by"][:k + 1]):
            y, p = 152 + i * 54, self.who(n)
            on = i == k and step < len(S)
            u.box(922, y, 310, 46, INK if on else PAPER, 9)
            self.portrait(950, y + 23, 15, p)
            u.text(f"{p['nick']} {t('added')}", 976, y + 23, 16, PAPER if on else INK, "B" if on else "N", maxw=246)
        self.count(u, s["stars"], 930, 576)
        self.star_button(u, s, 922, 604, 150)
        self.save_sheet(u, s, S[-1], 1082, 604, 150)
        for i in range(k + 1):
            x = 32 + i * 153
            if i == k:
                u.box(x - 5, 683, 155, 109, YEL, 8)
            self.sheets.draw(u, S[i], x, 688, 145, 99, False)
        self.next_button(u, s, 1118, 716)

    # ------------------------------------------------------------ whose is it?
    def p_unveil(self, u, s):
        if self.bar(u, self.head(s), f"{t('drawing')} {s['book']} {t('of')} {s['books']}", False):
            return
        self.hero(u, s["sheet"], 32, 92, 850, 582)
        p = self.who(s["by"])
        u.card(906, 92, 342, 300, YEL)
        u.para(s["text"], 930, 112, 294, 15, BROWN, "N", "c", lines=3)
        self.portrait(1077, 246, 54, p)
        u.text(t("itsby"), 1077, 172, 16, BROWN, "N", "c")
        u.text(p["nick"], 1077, 330, 30, INK, "D", "c", 300)
        self.count(u, s["stars"], 1077 - min(10, s["stars"]) * 12, 366)
        u.card(906, 408, 342, 266)
        u.text(t("foundout") if s["right"] else t("nobodyknew"), 930, 438, 18, INK, "D")
        for i, n in enumerate(s["right"]):
            q = self.who(n)
            x, y = 930 + i % 2 * 156, 474 + i // 2 * 40
            self.portrait(x + 14, y, 14, q)
            u.text(q["nick"], x + 34, y, 15, INK, maxw=76)
            u.text("+50", x + 142, y, 15, GRN, "B", "r")
        self.save_sheet(u, s, s["sheet"], 32, 706, 150)
        self.next_button(u, s, 1118, 706)

    # ------------------------------------------------------------ fake title
    def p_truth(self, u, s):
        if self.bar(u, self.head(s), f"{t('drawing')} {s['book']} {t('of')} {s['books']}", False):
            return
        self.hero(u, s["sheet"], 32, 92, 690, 473)
        a = self.who(s["artist"])
        self.tag(u, f"{t('drawingby')} {a['nick']}", 44, 104, face=a)
        u.card(32, 586, 690, 192)
        gain = {int(k): v for k, v in s["gain"].items()}
        for i, p in enumerate(s["players"]):
            x, y = 62 + i % 5 * 106, 626 + i // 5 * 72
            self.portrait(x, y, 18, p)
            u.text(f"+{gain.get(p['id'], 0)}", x + 25, y - 8, 18, GRN if gain.get(p["id"]) else MUT, "D")
            u.text(p["nick"], x + 25, y + 13, 12, INK, maxw=74)
        self.save_sheet(u, s, s["sheet"], 592, 606, 116)
        self.next_button(u, s, 592, 672, 116)
        h = self._rows(len(s["titles"]))
        for i, (x, by, fell) in enumerate(zip(s["titles"], s["liars"], s["fell"])):
            y, real = 92 + i * (h + 10), by == -1
            u.card(748, y, 500, h, (206, 240, 214) if real else CARD)
            if real:
                u.box(748, y, 500, h, GRN, 12, 4)
            big = h > 90
            size = 22 if big else 17
            u.text(x, 774, y + h * (.33 if h > 50 else .32), size, INK, "D", maxw=452 if big else 440)
            line = y + h * .72
            r = min(14, h * .17)
            if real:
                u.icon("check", 772, line - 14, 28, GRN)
                u.text(t("realtitle"), 804, line, 15, GRN, "B")
            elif by > 0:
                self.portrait(788, line, r, self.who(by))
                u.text(f"{t('inventedby')} {self.who(by)['nick']}", 808, line, 15, MUT, maxw=220)
            else:
                u.text(t("invgame"), 774, line, 15, MUT)
            for j, f in enumerate(fell):
                self.portrait(1222 - j * (2 * r + 7), line, r + 2, self.who(f))

    # ------------------------------------------------------------ the mole
    def p_unmask(self, u, s):
        if self.bar(u, self.head(s), f"{t('theword')}:  {s['word'].upper()}", False, note=s.get("note", "")):
            return
        self.view.draw(u, 16, 86, 920, 630)
        p = self.who(s["who"])
        u.card(952, 86, 312, 262, (217, 200, 245))
        self.portrait(1108, 148, 42, p)
        u.text(f"{p['nick']} {t('wasmole')}", 1108, 216, 21, INK, "D", "c", 284)
        u.para(t("escaped") if not s["caught"] else t("caughtright") if s["hit"] else t("wascaught"), 972, 240, 272, 17, INK, "N", "c", lines=3)
        if s["last"]:
            u.text(f"{t('moresaid')}: «{s['last']}»", 1108, 318, 15, INK, "B", "c", 272)
        u.card(952, 362, 312, 424)
        gain = {int(k): v for k, v in s["gain"].items()}
        step = min(40, 404 / len(s["crew"]))
        for i, n in enumerate(s["crew"]):
            q, y = self.who(n), 384 + i * step
            self.portrait(976, y, min(14, step / 2 - 2), q)
            u.text(q["nick"], 998, y, 15, INK, "B", maxw=92)
            at = s["votes"].get(str(n))
            if at:
                u.icon("next", 1090, y - 10, 20, MUT)
                self.portrait(1126, y, 11, self.who(at))
                u.text(self.who(at)["nick"], 1142, y, 13, GRN if at == s["who"] else MUT, maxw=62)
            g = gain.get(n, 0)
            u.text(f"+{g}", 1250, y, 16, GRN if g else MUT, "D", "r")
        self.next_button(u, s, 806, 728)
        if u.button(t("savepng"), 656, 728, 140, 48, PAPER, 14):
            self.save_png(self.view)
