"""The pages where people do something: choose, draw, write, name, invent, believe and point."""
from . import modes
from .i18n import t
from .ui import BLU, CARD, COR, GRN, INK, LINE, MUT, PAPER, SKY, YEL

PALE = (228, 232, 227)
BROWN = (110, 84, 10)
WRITES = ("write", "describe", "name", "begin", "go")


class Turns:
    # ------------------------------------------------------------ pieces
    def head(self, s):
        one = f"{t('round')} {s['round']} {t('of')} {s['rounds']}"
        return f"{t(s['mode'])}  ·  {one}" if s["rounds"] > 1 else t(s["mode"])

    def idle(self, u, s, text="watching"):
        u.card(300, 240, 460, 200)
        u.para(t(text), 330, 300, 400, 20, INK, "D", "c")
        self.players(u, 952, 86, 312, 420)

    def is_done(self, s):
        return any(p["id"] == s["you"] and p["done"] for p in s["players"])

    def finished(self, u, s, x, y, w, h, ready=True, last=False):
        """The button "Done". last: one cannot come back from it."""
        d = self.is_done(s)
        n = sum(p["done"] for p in s["players"] if p["on"])
        if u.button(f"{t('waiting')} {n}/{sum(p['on'] for p in s['players'])}" if d else t("done"), x, y, w, h, PAPER if d else GRN, 17, not d and not ready, INK if d else PAPER) and not (d and last):
            self.client.send({"k": "done", "v": not d})

    def sentence(self, u, s, x, y, w, ph, most=90, below=False):
        """Text box that saves as you type, with a Done button."""
        done = self.is_done(s)
        if done:
            u.box(x, y, w, 50, PALE, 8)
            u.text(self.text, x + 14, y + 25, 19, maxw=w - 28)
        else:
            self.text = u.field("text", x, y, w, self.text, most, ph, None, 50, 19)
        if self.text != self.sent:
            self.sent = self.text
            self.client.send({"k": "draft", "t": self.text})
        X, Y, W = (x + w - 150, y + 64, 150) if below else (x + w + 14, y, 130)
        if done:
            if u.button(t("edit"), X, Y, W, 46, PAPER, 17):
                self.client.send({"k": "done", "v": False})
                u.focus, u.clicked_field = "text", True
        elif u.button(t("done"), X, Y, W, 46, GRN, 18, not self.text.strip(), PAPER) or (u.enter == "text" and self.text.strip()):
            self.client.send({"k": "done"})
        return done

    def twist_note(self, u, s, x, y, w):
        """Which twist this drawing has, if any. Returns the y below."""
        if s.get("twist", "none") in ("none", "line"):           # the studio itself explains the line
            return y
        u.card(x, y, w, 54, YEL)
        u.text(t("w_" + s["twist"]), x + 16, y + 18, 16, INK, "D")
        u.text(t("x_" + s["twist"]), x + 16, y + 39, 12, BROWN, maxw=w - 28)
        return y + 68

    def paint(self, u, s, title, info, extra=None):
        """The studio, with what to do and "Done" on the right."""
        if self.bar(u, self.head(s), title):
            return
        if not s["playing"] or not self.studio:
            return self.idle(u, s)
        self.studio.hidden = self.studio.twist == "blind" and not self.is_done(s)
        self.studio.draw_all(u)
        y = self.twist_note(u, s, 952, self.studio.layers(u, 952, 86, 312) + 14, 312)
        u.card(952, y, 312, 786 - y)
        y = u.para(info, 970, y + 14, 276, 15, INK, lines=6) + 12
        if extra:
            extra(y)
        step = min(44, 288 / len(s["players"]))
        for i, p in enumerate(s["players"]):     # who has finished
            x = 1108 + (i - (len(s["players"]) - 1) / 2) * step
            self.portrait(x, 700, min(15, step / 2 - 2), p, not p["on"] or not p["done"])
            if p["done"]:
                u.icon("check", x - 2, 700, 18, GRN)
        self.finished(u, s, 964, 732, 288, 42, last=s["twist"] == "blind")

    # ------------------------------------------------------------ draw and guess
    def p_choose(self, u, s):
        if self.bar(u, f"{t('turn')} {s['turn']} {t('of')} {s['turns']}"):
            return
        me = s["drawer"] == s["you"]
        if me:
            u.card(140, 180, 680, 360)
            u.text(t("choose"), 480, 232, 30, INK, "D", "c")
            for i, (w, note, k, c) in enumerate(zip(s["options"], s["notes"], ("easy", "medium", "hard"), ((150, 222, 160), YEL, (255, 150, 130)))):
                x = 172 + i * 210
                if u.button(w, x, 300, 196, 110, c, 24):
                    self.client.send({"k": "pick", "i": i})
                u.text(t(k), x + 98, 434, 15, MUT, "N", "c")
                if note:
                    u.para(note, x, 450, 196, 13, MUT, "N", "c", lines=4)
        else:
            p = self.who(s["drawer"])
            u.card(240, 220, 480, 260)
            self.portrait(480, 310, 44, p)
            u.text(f"{p['nick']} {t('choosing')}", 480, 410, 22, INK, "D", "c", 450)
        self.players(u, 952, 86, 312, 300)
        self.chat_box(u, 952, 402, 312, 384, not me, t("chatoff") if me else "")

    def p_draw(self, u, s):
        me = s["drawer"] == s["you"]
        if me and self.studio:
            if self.bar(u, f"{t('turn')} {s['turn']} {t('of')} {s['turns']}", f"{t('draw')}:  {s['word'].upper()}", note=s.get("note", "")):
                return
            self.studio.draw_all(u)
            y = self.twist_note(u, s, 952, self.studio.layers(u, 952, 86, 312) + 14, 312)
            h = min(200, 52 + 34 * len(s["players"]), (786 - y) * .5)
            self.players(u, 952, y, 312, h)
            self.chat_box(u, 952, y + h + 14, 312, 772 - y - h, False, t("chatoff"))
            return
        if self.bar(u, f"{t('turn')} {s['turn']} {t('of')} {s['turns']}"):
            return
        if "word" not in s:
            h = s["hint"]
            k = min(26, 560 / max(1, len(h)))
            x = 580 - k * len(h) / 2
            for ch in h:
                if ch == "_" or ch.isalnum():
                    u.box(x + 2, 55, k - 5, 3, INK, 0)
                if ch not in " _":
                    u.text(ch.upper(), x + k / 2, 40, min(20, k * .8), INK, "D", "c")
                x += k
        self.view.draw(u, 16, 86, 920, 630)
        note = f"  ({t('w_' + s['twist'])})" if s["twist"] != "none" else ""
        u.text(f"{self.who(s['drawer'])['nick']} {t('draws')}{note}", 26, 748, 18, PAPER, "D")
        self.players(u, 952, 86, 312, 300)
        self.chat_box(u, 952, 402, 312, 384, True, t("solvedchat") if self.is_done(s) else "")

    def p_turn_end(self, u, s):
        if self.bar(u, f"{t('turn')} {s['turn']} {t('of')} {s['turns']}", f"{t('theword')}:  {s['word'].upper()}", note=s.get("note", "")):
            return
        v = self.studio if self.studio and s["drawer"] == s["you"] else self.view
        if v is self.studio:
            v.hidden = False
        v.draw(u, 16, 86, 920, 630)
        if u.button(t("savepng"), 786, 732, 150, 40, PAPER, 15):
            self.save_png(v)
        u.card(952, 86, 312, 700)
        g = s["gain"]
        for i, p in enumerate(sorted(s["players"], key=lambda p: -p["score"])):
            y = 122 + i * 56
            self.portrait(986, y, 18, p, not p["on"])
            u.text(p["nick"], 1014, y, 16, maxw=110)
            k = g.get(str(p["id"]), g.get(p["id"], 0))
            u.text(f"+{k}", 1186, y, 17, GRN if k else MUT, "B", "r")
            u.text(p["score"], 1246, y, 18, INK, "D", "r")

    # ------------------------------------------------------------ the turns of a chain
    def p_page(self, u, s):
        if not s["playing"]:
            return None if self.bar(u, self.head(s)) else self.idle(u, s)
        getattr(self, "k_" + s["task"])(u, s)

    def _write(self, u, s, title, sub, ph, quote=""):
        if self.bar(u, self.head(s), f"{s['page']} {t('of')} {s['pages']}" if s["pages"] > 3 else ""):
            return
        y = 180 if quote else 240
        u.card(64, y, 860, 540 + 20 - y if not quote else 400)
        if quote:
            u.box(104, y + 30, 780, 84, YEL, 10)
            lines = 2 if u.width(quote, 22, "D") > 740 else 1
            u.para(quote, 124, y + 72 - lines * 14.3, 740, 22, INK, "D", "c", lines=2)
            y += 110
        u.text(title, 494, y + 56, 32, INK, "D", "c", 800)
        u.text(sub, 494, y + 102, 17, MUT, "N", "c", 800)
        if self.sentence(u, s, 104, y + 160, 636, ph):
            u.text(t("waiting"), 494, y + 250, 16, MUT, "N", "c")
        self.players(u, 952, 86, 312, 420)

    def k_write(self, u, s):
        self._write(u, s, t("write"), t("writesub"), t("writeph"))

    def k_begin(self, u, s):
        self._write(u, s, t("t_begin"), t("t_beginsub"), t("t_beginph"))

    def k_go(self, u, s):
        self._write(u, s, t("t_go"), t("t_gosub"), t("t_goph"), s["text"])

    def k_describe(self, u, s):
        if self.bar(u, self.head(s), t("describe")):
            return
        self.hero(u, s["see"], 54, 86, 846, 580)
        u.card(16, 690, 920, 92)
        self.sentence(u, s, 36, 711, 738, t("describeph"))
        self.players(u, 952, 86, 312, 420)

    def k_name(self, u, s):
        if self.bar(u, self.head(s), t("t_name")):
            return
        self.stack(u, s["parts"], 70, 88, 333)
        u.card(440, 230, 484, 260)
        u.para(t("t_name"), 466, 258, 432, 26, INK, "D", "c", lines=2)
        self.sentence(u, s, 466, 340, 432, t("t_nameph"), 40, True)
        self.players(u, 952, 86, 312, 420)

    def k_draw(self, u, s):
        """Broken sentence. Nobody draws before saying who wrote the sentence, so that it is not forgotten."""
        others = [p for p in s["players"] if p["id"] != s["you"]]
        if not s["guess"]:
            if not self.bar(u, self.head(s), f"{t('draw')}:  {s['text']}"):
                self.who_first(u, s, others)
            return
        if self.bar(u, self.head(s), f"{t('draw')}:  {s['text']}") or not self.studio:
            return
        self.studio.hidden = self.studio.twist == "blind" and not self.is_done(s)
        self.studio.draw_all(u)
        y = self.twist_note(u, s, 952, self.studio.layers(u, 952, 86, 312) + 14, 312)
        rows = (len(others) + 1) // 2
        rh = min(38, (786 - 66 - y - 44) / max(1, rows))
        u.card(952, y, 312, 786 - y)
        u.text(t("whowrote"), 970, y + 24, 18, INK, "D")
        for i, p in enumerate(others):
            x, Y = 964 + i % 2 * 146, y + 44 + i // 2 * rh
            u.box(x, Y, 141, rh - 4, YEL if s["guess"] == p["id"] else PAPER, 7)
            self.portrait(x + 17, Y + rh / 2 - 2, min(12, rh / 2 - 4), p)
            u.text(p["nick"], x + 34, Y + rh / 2 - 2, 14, maxw=100)
            if u.click(x, Y, 141, rh - 4):
                self.client.send({"k": "author", "i": p["id"]})
        self.finished(u, s, 964, 732, 288, 42, last=s["twist"] == "blind")

    def who_first(self, u, s, others):
        rows = (len(others) + 2) // 3
        h = 236 + rows * 76
        y = 86 + (700 - h) / 2
        u.card(64, y, 860, h)
        u.text(t("whofirst"), 494, y + 48, 28, INK, "D", "c", 800)
        u.box(104, y + 84, 780, 76, YEL, 10)
        u.para(s["text"], 124, y + (96 if u.width(s["text"], 21, "D") > 740 else 108), 740, 21, INK, "D", "c", lines=2)
        for i, p in enumerate(others):
            row = others[i // 3 * 3:i // 3 * 3 + 3]
            x, Y = 494 - len(row) * 130 + i % 3 * 260 + 5, y + 176 + i // 3 * 76
            o = u.over(x, Y, 250, 64)
            u.box(x, Y, 250, 64, (255, 240, 196) if o else PAPER, 10)
            u.box(x, Y, 250, 64, BLU if o else LINE, 10, 2)
            self.portrait(x + 36, Y + 32, 22, p)
            u.text(p["nick"], x + 70, Y + 32, 18, INK, "B", maxw=168)
            if u.click(x, Y, 250, 64):
                self.client.send({"k": "author", "i": p["id"]})
        u.text(t("whosub"), 494, y + h - 30, 15, MUT, "N", "c", 800)
        self.players(u, 952, 86, 312, 420)

    def k_gift(self, u, s):
        self.paint(u, s, f"{t('k_gift')}:  {s['text']}", t("i_gift"))

    def k_copy(self, u, s):
        look = (self.left() or 0) - s["secs"]
        if look > 0:
            if not self.bar(u, self.head(s), t("k_look"), left=look):
                self.hero(u, s["see"], 190, 92, 900, 616)
                u.text(t("k_copy"), 640, 744, 22, PAPER, "D", "c")
            return
        self.paint(u, s, t("k_copy"), t("i_copy"))

    def k_part(self, u, s):
        k = s["part"]
        if self.studio:
            self.studio.strip = self.sheets.pics.get(s["see"]) if s["see"] else None
            if s["see"]:
                self.sheets.want(s["see"])
        self.paint(u, s, t(f"k_part{k}"), t(f"i_part{k}"))

    def k_scene(self, u, s):
        self.paint(u, s, t("k_scene"), t("i_scene"))

    def k_frame(self, u, s):
        self.paint(u, s, t("k_frame"), t("i_frame1" if s["cfg"]["alone"] else "i_frame"))

    def k_next(self, u, s):
        if self.studio:
            self.studio.ghost = self.sheets.pics.get(s["see"])
            self.sheets.want(s["see"])

        def more(y):
            if s["twist"] != "line" and u.button(t("copyframe"), 964, y, 288, 42, SKY, 15, bool(self.studio.doc.ops) or bool(self.studio.queue) or self.is_done(s)):
                self.client.send({"k": "copy"})
        self.paint(u, s, f"{t('k_next')}  ({s['frame']} {t('of')} {s['frames']})", t("i_next"), more)

    def k_cover(self, u, s):
        def more(y):
            for line in s["story"]:
                y = u.para(line, 970, y, 276, 13 if len(s["story"]) > 4 else 15, MUT, lines=4) + 6
        self.paint(u, s, t("k_cover"), "", more)

    def k_add(self, u, s):
        self.paint(u, s, f"{t('k_gift')}:  {s['text']}", t("i_gone") if s.get("gone") else t("i_add") if s["page"] > 1 else t("i_add0"))

    # ------------------------------------------------------------ whose is it? and fake title
    def p_sketch(self, u, s):
        title = {"question": s["text"], "scribble": t("thescribble"), "free": t("freetheme"), "gift": f"{t('k_gift')}:  {s['text']}"}[s["start"]]

        def more(y):
            if s["start"] == "free" and s["you"] == s["host"] and u.button(t("goon"), 964, 628, 288, 40, PAPER, 15):
                self.client.send({"k": "next"})
        self.paint(u, s, title, t("i_sketch_" + s["start"]), more)

    def _mark(self, u, s, n, x, y):
        """A star on the corner of a drawing."""
        on = s["star"] == n
        u.disc(x, y, 19, INK if on else PAPER)
        u.icon("st_star5", x - 13, y - 13, 26, YEL if on else LINE)
        if u.click(x - 19, y - 19, 38, 38):
            self.client.send({"k": "star", "i": n})
            return True
        return False

    def p_names(self, u, s):
        if self.bar(u, self.head(s), s["text"] or t({"scribble": "thescribble"}.get(s["cfg"]["start"], "freetheme"))):
            return
        wall = [n for n in range(len(s["wall"])) if n != s["own"]]
        people = [self.who(i) for i in s["people"] if i != s["you"]]
        names = {int(n): i for n, i in s["names"].items()}
        few = len(wall) <= 4
        if self.picked not in wall:
            self.picked = next((n for n in wall if n not in names), wall[0] if wall else None)
        cols = 2 if few else 3
        rows = max(1, (len(wall) + cols - 1) // cols)
        cw = 896 / cols
        w = min(cw - 14, (694 / rows - (54 if few else 44)) / .685)
        h = w * .685
        for j, n in enumerate(wall):
            x, y = 20 + j % cols * cw + (cw - 14 - w) / 2, 84 + j // cols * (h + (54 if few else 44))
            if not few and n == self.picked:
                u.box(x - 5, y - 5, w + 10, h + 44, BLU, 8)
            self.sheets.draw(u, s["wall"][n], x, y, w, h, few or n != self.picked)
            star = self._mark(u, s, n, x + w - 24, y + 24)
            if few:                              # the names are under each drawing
                bw = (w + 4) / max(1, len(people))
                for k, p in enumerate(people):
                    X, on = x + k * bw, names.get(n) == p["id"]
                    taken = not on and p["id"] in names.values()
                    u.box(X, y + h + 8, bw - 4, 36, INK if on else PALE if taken else PAPER, 8)
                    self.portrait(X + 20, y + h + 26, 12, p, taken)
                    u.text(p["nick"], X + 38, y + h + 26, 14, PAPER if on else MUT if taken else INK, "B" if on else "N", maxw=bw - 46)
                    if u.click(X, y + h + 8, bw - 4, 36):
                        self.client.send({"k": "name", "n": n, "i": p["id"]})
            else:
                p = self.who(names[n]) if n in names else None
                u.box(x, y + h + 4, w, 30, PAPER, 6)
                if p:
                    self.portrait(x + 18, y + h + 19, 11, p)
                u.text(p["nick"] if p else "?", x + 36, y + h + 19, 15, INK if p else MUT, "B", maxw=w - 44)
                if not star and u.click(x, y, w, h + 36):
                    self.picked = n
        u.card(932, 84, 332, 170, YEL)
        u.text(t("namesall"), 952, 112, 15, BROWN, maxw=292)
        u.para(t("namesub"), 952, 132, 292, 20, INK, "D", lines=4)
        y = 268
        if few:
            self.players(u, 932, y, 332, 300)
        else:
            u.card(932, y, 332, 50 + len(people) * 40)
            u.text(t("nametap"), 952, y + 24, 14, MUT, maxw=292)
            for k, p in enumerate(people):
                Y = y + 42 + k * 40
                on, taken = names.get(self.picked) == p["id"], p["id"] in names.values()
                u.box(944, Y, 308, 36, INK if on else PALE if taken else PAPER, 8)
                self.portrait(966, Y + 18, 13, p, taken and not on)
                u.text(p["nick"], 990, Y + 18, 16, PAPER if on else MUT if taken else INK, "B", maxw=250)
                if u.click(944, Y, 308, 36) and self.picked is not None:
                    self.client.send({"k": "name", "n": self.picked, "i": p["id"]})
                    if not on:
                        self.picked = next((n for n in wall if n not in names and n != self.picked), self.picked)
        u.text(f"{len(names)} {t('of')} {len(wall)} {t('named')}", 1098, 716, 16, PAPER, "D", "c")
        self.finished(u, s, 944, 732, 308, 46)

    def _rows(self, n):
        """Height of each title, so that up to ten fit."""
        return min(125, 690 / n - 10)

    def p_invent(self, u, s):
        mine = s["artist"] == s["you"]
        if self.bar(u, self.head(s), f"{t('drawing')} {s['book']} {t('of')} {s['books']}"):
            return
        self.hero(u, s["sheet"], 24, 88, 760, 521)
        u.card(804, 88, 452, 300)
        if mine:
            u.text(t("yourdrawing"), 830, 126, 24, INK, "D")
            y = u.para(t("yourtitle"), 830, 152, 400, 16, MUT, lines=3)
            u.para(s["text"], 830, y + 16, 400, 26, INK, "D", lines=4)
        else:
            u.text(t("invent"), 830, 126, 26, INK, "D", maxw=400)
            u.para(t("inventsub"), 830, 148, 400, 15, MUT, lines=2)
            self.sentence(u, s, 830, 214, 400, t("inventph"), 60, True)
            if s["close"]:
                u.para(t("tooclose"), 830, 282, 240, 16, COR, "B", lines=3)
        self.players(u, 804, 404, 452, 374)

    def p_believe(self, u, s):
        mine = s["artist"] == s["you"]
        if self.bar(u, self.head(s), f"{t('drawing')} {s['book']} {t('of')} {s['books']}"):
            return
        self.hero(u, s["sheet"], 32, 92, 690, 473)
        u.card(32, 586, 690, 192)
        u.text(t("dontsay" if mine else "believe"), 60, 632, 27, INK, "D", maxw=640)
        if not mine:
            u.text(t("believesub"), 60, 670, 17, MUT)
        u.text(f"{s['voted']} {t('of')} {sum(p['on'] for p in s['players'] if p['id'] != s['artist'])} {t('havevoted')}", 60, 734, 17, INK, "B")
        h = self._rows(len(s["titles"]))
        for i, x in enumerate(s["titles"]):
            y, on, own = 92 + i * (h + 10), s["mine"] == i, s["own"] == i
            over = not mine and not own and u.over(748, y, 500, h)
            u.card(748, y, 500, h, YEL if on else (255, 249, 232) if over else CARD)
            self._title(u, x, 774, y, 452 - (70 if own else 0), h, MUT if own else INK)
            if own:
                u.text(t("yours"), 1226, y + h / 2, 14, MUT, "N", "r")
            if not mine and not own and u.click(748, y, 500, h):
                self.client.send({"k": "believe", "i": i})

    def _title(self, u, text, x, y, w, h, c=INK):
        size = 23 if h > 90 else 19 if h > 66 else 17
        two = h > 66 and u.width(text, size, "D") > w
        u.para(text, x, y + h / 2 - size * (1.3 if two else .65), w, size, c, "D", lines=2 if two else 1) if two else u.text(text, x, y + h / 2, size, c, "D", maxw=w)

    # ------------------------------------------------------------ the mole
    def _word(self, u, s, x, y, w):
        """What this person knows of the word. Returns the y below."""
        u.card(x, y, w, 128, (217, 200, 245) if s.get("mole") else YEL)
        if s.get("mole"):
            u.text(t("youmole"), x + 18, y + 28, 22, INK, "D", maxw=w - 36)
            u.text(t("moleknows"), x + 18, y + 56, 14, INK)
            u.text(s["kind"], x + 18, y + 80, 21, INK, "D", maxw=w - 36)
            u.text(t("molehint"), x + 18, y + 108, 12, INK, maxw=w - 36)
        else:
            u.text(t("yourword"), x + 18, y + 26, 14, BROWN)
            u.text(s["word"].upper(), x + 18, y + 54, 24, INK, "D", maxw=w - 36)
            u.para(t("crewhint"), x + 18, y + 76, w - 36, 12, BROWN, lines=3)
        return y + 142

    def _crew(self, u, s, x, y, w, h, act=None, now=None, mine=None, votes=None):
        """Everybody with their pen. act: what a click on somebody does."""
        step = min(62, h / len(s["crew"]))
        for i, k in enumerate(s["crew"]):
            p, Y = self.who(k), y + i * step
            me = k == s["you"]
            on = k == now or k == mine
            over = act and not me and u.over(x, Y, w, step - 6)
            u.box(x, Y, w, step - 6, YEL if on else (255, 249, 232) if over else PAPER, 9)
            r = min(18, step / 2 - 6)
            self.portrait(x + 26, Y + step / 2 - 3, r, p, not p.get("on", True))
            u.text(p["nick"], x + 52, Y + step / 2 - (10 if step > 44 else 3), 16, INK, "B" if me else "N", maxw=w - 170 if step <= 44 else w - 110)
            if step > 44:
                u.box(x + 52, Y + step / 2 + 7, 84, 7, s["pens"][str(k)], 3)
            else:
                u.box(x + w - 110, Y + step / 2 - 6, 44, 7, s["pens"][str(k)], 3)
            if k == mine:
                u.icon("check", x + w - 38, Y + step / 2 - 17, 28, INK)
            if act and not me and u.click(x, Y, w, step - 6):
                act(k)

    def p_strokes(self, u, s):
        me = s["now"] == s["you"]
        if self.bar(u, self.head(s), f"{t('word')} {s['word_n']} {t('of')} {s['words']}   ·   {t('lap')} {s['lap']} {t('of')} {s['laps']}"):
            return
        pen = s["pens"].get(str(s["you"]))
        if me:
            self.view.turn(u, 16, 86, 920, 630, pen)
        else:
            self.view.draw(u, 16, 86, 920, 630)
        if me:
            u.box(16, 728, 920, 46, pen, 10)
            u.text(t("yourstroke"), 476, 751, 22, PAPER if sum(pen) < 480 else INK, "D", "c")
        else:
            u.text(f"{t('strokeof')} {self.who(s['now'])['nick']}", 26, 750, 19, PAPER, "D")
        y = self._word(u, s, 952, 86, 312) if s["playing"] else 86
        u.card(952, y, 312, 786 - y)
        self._crew(u, s, 964, y + 12, 288, 786 - y - 18, now=s["now"])

    def p_accuse(self, u, s):
        if self.bar(u, self.head(s), f"{t('yourword')}:  {s['word'].upper()}" if s.get("word") else f"{t('moleknows')}: {s['kind']}"):
            return
        self.view.draw(u, 16, 86, 920, 630)
        u.text(t("youmole") + "  " + t("molehint") if s.get("mole") else t("pointat"), 26, 750, 17, PAPER, "D", maxw=900)
        u.card(952, 86, 312, 700)
        u.text(t("whomole"), 974, 122, 24, INK, "D", maxw=272)
        self._crew(u, s, 964, 148, 288, 590, act=(lambda k: self.client.send({"k": "accuse", "i": k})) if s["playing"] else None, mine=s["mine"])
        u.text(f"{s['voted']} {t('of')} {len(s['crew'])} {t('havevoted')}", 1108, 764, 16, INK, "D", "c")

    def p_lastword(self, u, s):
        if self.bar(u, self.head(s), t("whomole")):
            return
        self.view.draw(u, 16, 86, 920, 630)
        u.card(952, 86, 312, 420)
        p = self.who(s["who"])
        self.portrait(1108, 160, 48, p)
        if s.get("mole"):
            u.para(t("caughtmole"), 972, 226, 272, 19, INK, "D", "c", lines=4)
            u.text(f"{t('moleknows')}: {s['kind']}", 1108, 342, 15, MUT, "N", "c", 272)
            self.text = u.field("text", 972, 366, 272, self.text, 40, t("lastwordph"), None, 46, 18)
            if u.button(t("done"), 972, 426, 272, 46, GRN, 18, not self.text.strip(), PAPER) or (u.enter == "text" and self.text.strip()):
                self.client.send({"k": "word", "t": self.text})
        else:
            u.text(p["nick"], 1108, 236, 24, INK, "D", "c", 272)
            u.para(t("caughtother"), 972, 262, 272, 17, INK, "N", "c", lines=5)
        self.players(u, 952, 522, 312, 264)


assert all(hasattr(Turns, "k_" + s["task"]) for m in modes.CHAINS for s in modes.plan(m, dict(modes.CFG, still=True), 5))
