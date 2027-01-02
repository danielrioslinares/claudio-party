"""The room before a game: who is there, which mode, and its settings. Also the end of a game."""
import functools, pathlib, time
import pygame as pg
from common import net
from . import i18n, modes
from .i18n import t
from .net import local_ips
from .ui import BLU, GRN, H, INK, MUT, PAPER, SHADE, SKY, W, YEL

PALE = (228, 232, 227)
PICTURES = pathlib.Path(__file__).resolve().parent / "modos"


@functools.lru_cache(40)
def thumb(mode, size, off):
    """The small picture of a mode. A file that is missing leaves an empty one."""
    try:
        im = pg.transform.smoothscale(pg.image.load(str(PICTURES / f"{mode}.png")).convert(), size)
    except (pg.error, FileNotFoundError):
        im = pg.Surface(size)
        im.fill(SKY)
    if off:
        g = pg.transform.grayscale(im)
        g.set_alpha(110)
        im.fill((222, 227, 222))
        im.blit(g, (0, 0))
    return im


class Lobby:
    def minutes(self, mode, cfg):
        """The longest that a round takes with the people who are here, in minutes."""
        n = max(modes.LEAST[mode], len(self.st["players"]))
        return max(1, round(modes.seconds(mode, cfg, n) / 60))

    def set_cfg(self, **k):
        if self.st["you"] == self.st["host"]:
            self.client.send({"k": "cfg", **k})

    def p_lobby(self, u, s):
        if self.panel:
            u.block = (0, 0, W, H)
        if self.bar(u, s["name"], "", False):
            return
        host = s["you"] == s["host"]
        if self.server:
            self._top(u)
        if u.button(t("boardb"), 1016, 24, 134, 32, PAPER, 14):
            self.panel = "board"
        c, n = s["cfg"], len(s["players"])
        # people, settings and start
        u.card(24, 88, 330, 690)
        u.text(f"{t('players')}  {n}/{s['max']}", 48, 116, 20, INK, "D")
        for i, p in enumerate(s["players"]):
            x, y = 44 + i % 2 * 147, 136 + i // 2 * 41
            u.box(x, y, 143, 37, PAPER, 8)
            self.portrait(x + 20, y + 18, 13, p)
            under = "  ".join(([t("host")] if p["id"] == s["host"] else []) + ([f"ELO {p['elo']:.0f}"] if p.get("elo") is not None else []))
            u.text(p["nick"], x + 39, y + (13 if under else 18), 14, INK, "B" if p["id"] == s["you"] else "N", maxw=100)
            if under:
                u.text(under, x + 39, y + 28, 10, MUT, maxw=100)
        self._settings(u, c, 48, 372, 282)
        if host:
            if u.button(t("start") if n >= s["min"] else f"{t('need')} {s['min']}", 48, 706, 282, 54, YEL, 20, n < s["min"]):
                self.client.send({"k": "start"})
        else:
            u.box(48, 706, 282, 54, PALE, 10)
            u.text(t("waithost"), 189, 733, 14, MUT, "N", "c", 262)
        # the modes
        shown = c["mode"]
        for i, m in enumerate(modes.MODES):
            x, y = 372 + i % 4 * 224, 88 + i // 4 * 234
            off = n < modes.LEAST[m]
            o = u.over(x, y, 212, 222)
            if o:
                shown = m
            if c["mode"] == m:
                u.box(x - 5, y - 5, 222, 232, BLU, 15)
                u.box(x, y, 212, 222, PAPER, 11)
            else:
                u.card(x, y, 212, 222, (222, 227, 222) if off else (255, 249, 232) if o and host else PAPER)
            q = u.rect(x + 8, y + 8, 196, 118)
            u.scr.blit(thumb(m, q.size, off), q)
            ink = (140, 148, 146) if off else INK
            u.text(t(m), x + 14, y + 151, 19, ink, "D", maxw=184)
            u.text(f"{t('needs')} {modes.LEAST[m]} {t('needs2')}", x + 14, y + 177, 14, (176, 60, 50) if off else MUT, maxw=184)
            u.text(f"{self.minutes(m, c)} {t('minutes')}", x + 14, y + 199, 14, ink if off else MUT, maxw=184)
            if host and c["mode"] != m and u.click(x, y, 212, 222):
                self.client.send({"k": "cfg", "mode": m})
        x, y = 372 + 3 * 224, 88 + 2 * 234
        u.card(x, y, 212, 222, YEL)
        u.text(t(shown), x + 16, y + 26, 18, INK, "D", maxw=180)
        u.para(t("d_" + shown), x + 16, y + 46, 182, 14, INK, lead=1.27, lines=10)
        if self.panel:
            self._panel(u, s)

    def _top(self, u):
        """The address for the others: over the internet if the router lets them in, or else in this house."""
        if not hasattr(self, "_ips") or self._ips[0] < time.time() - 5:
            self._ips = (time.time(), local_ips())
        r = self.router
        ips = self._ips[1][:4] or ["127.0.0.1"]
        u.text(t("friendstype"), 426, 42, 14, MUT, "N", "r", 156)
        self.address(u, 434, 24, 268, r.address if r.state == "open" else net.shown(ips[0], self.server.port), 36)
        if u.button(t("connection"), 712, 24, 130, 32, (206, 240, 214) if r.state == "open" else YEL if r.state in ("no", "shared") else PAPER, 14):
            self.panel = "net"

    def _panel(self, u, s):
        """Connection or leaderboard, on top of the room. A click beside it closes it."""
        x, y, w, h = (320, 110, 640, 420) if self.panel == "net" else (380, 110, 520, 440)
        veil = pg.Surface(u.scr.get_size(), pg.SRCALPHA)
        veil.fill((*SHADE, 170))
        u.scr.blit(veil, (0, 0))
        u._popup = True
        if self.panel == "board":
            self.board_card(u, s, x, y, w, h)
        elif self.server:
            r, ips = self.router, self._ips[1][:4] or ["127.0.0.1"]
            u.card(x, y, w, h)
            u.text(t("share"), x + 28, y + 34, 22, INK, "D")
            u.text(t("sharelan"), x + 28, y + 76, 14, MUT)
            for i, ip in enumerate(ips):
                self.address(u, x + 28 + i % 2 * 296, y + 90 + i // 2 * 52, 284, net.shown(ip, self.server.port))
            u.text(t("sharenet"), x + 28, y + 216, 14, MUT)
            if r.state == "open":
                self.address(u, x + 28, y + 230, 340, r.address)
            elif u.button(t("openport"), x + 28, y + 230, 340, 40, BLU, 15, r.state == "asking"):
                r.start()
            u.para(t("r_" + r.state), x + 28, y + 292, 584, 15, GRN if r.state == "open" else INK if r.state in ("idle", "asking") else (170, 60, 50))
        close = u.button(t("close"), x + w - 138, y + h - 54, 114, 36, PAPER, 15)
        if close or (u.down and not u.over(x, y, w, h)):
            self.panel = None
        u._popup = False

    def address(self, u, x, y, w, a, h=44):
        u.box(x, y, w, h, PAPER, 8)
        u.text(a, x + 14, y + h / 2, 18, INK, "B", maxw=w - 100)
        if u.button(t("copy"), x + w - 78, y + h / 2 - 15, 72, 26, YEL, 13):
            try:
                pg.scrap.put_text(a)
                self.tell(f"{t('copied')}: {a}")
            except pg.error:
                self.tell(a, 8)

    def board_card(self, u, s, x, y, w, h):
        u.card(x, y, w, h)
        u.text(t("board"), x + 28, y + 34, 22, INK, "D")
        if not s.get("board"):
            u.text(t("noboard"), x + 28, y + 76, 15, MUT)
        for i, b in enumerate(s.get("board", [])[:int((h - 70) / 32)]):
            Y = y + 74 + i * 32
            u.text(f"{i + 1}. {b['nick']}", x + 28, Y, 16, maxw=w * .45)
            u.text(f"{b['wins']} {t('wins') if b['wins'] != 1 else t('wins')[:-1]}", x + w * .74, Y, 15, INK, "B", "r")
            u.text(f"{b['pts']} {t('points')}", x + w - 28, Y, 14, MUT, "N", "r")

    # ------------------------------------------------------------ settings
    def chips(self, u, label, x, y, w, items, cols, on, tips=()):
        """Small buttons under a name. items: (value, text); on: the values that are chosen; tips: what each says when the mouse is on it.
        Returns (the clicked value or None, the y below)."""
        u.text(label, x, y + 7, 13, MUT, maxw=w)
        hit, y = None, y + 18
        cw = (w + 6) / cols
        for i, (v, text) in enumerate(items):
            X, Y = x + i % cols * cw, y + i // cols * 33
            o = u.over(X, Y, cw - 6, 29)
            u.box(X, Y, cw - 6, 29, YEL if v in on else (255, 249, 232) if o else PAPER, 7)
            u.text(text, X + (cw - 6) / 2, Y + 14.5, 13, INK, "B" if v in on else "N", "c", cw - 14)
            if o and tips:
                u.tip = (tips[i], X, Y + 32)
            if u.click(X, Y, cw - 6, 29):
                hit = v
        return hit, y + (len(items) + cols - 1) // cols * 33 + 7

    def _settings(self, u, c, x, y, w):
        """Only what the chosen mode uses."""
        m, half = c["mode"], (w - 12) / 2
        v = self.stepper(t("rounds"), x, y + 12, c["rounds"], 1, 5, w=half)
        if v != c["rounds"]:
            self.set_cfg(rounds=v)
        steps = {"guess": ("drawtime", "draw", modes.CHOICES["draw"], "{} s"), "broken": ("drawtime", "draw", (120, 180), "{} s"), "cartoon": ("frames", "frames", modes.CHOICES["frames"], "{}")}.get(m)
        if steps:
            name, key, every, fmt = steps
            i = every.index(max(c[key], every[0]))
            j = self.stepper(t(name), x + half + 12, y + 12, i, 0, len(every) - 1, w=half, show=fmt.format(every[i]))
            if j != i:
                self.set_cfg(**{key: every[j]})
        y += 60
        yes = [(True, t("yes")), (False, t("no"))]
        if m in modes.WORDS and len(self.st["sets"]) > 1:
            some = [(q["id"], q["es" if i18n.LANG == "es" else "en"]) for q in self.st["sets"]][:12]
            hit, y = self.chips(u, t("sets"), x, y, w, some, 2 if len(some) < 7 else 3, c["sets"], [f"{q['n']} {t('nwords')}" for q in self.st["sets"]])
            if hit is not None:
                self.set_cfg(sets=[i for i in c["sets"] if i != hit] if hit in c["sets"] else c["sets"] + [hit])
        if m == "broken":
            hit, y = self.chips(u, t("links"), x, y, w, [(k, str(k)) for k in modes.CHOICES["links"]], 3, [c["links"]])
            if hit:
                self.set_cfg(links=hit)
        if m == "whose":
            hit, y = self.chips(u, t("startwith"), x, y, w, [(k, t("q_" + k)) for k in modes.CHOICES["start"]], 3, [c["start"]])
            if hit:
                self.set_cfg(start=hit)
        if m == "hands":
            hit, y = self.chips(u, t("gap"), x, y, w, yes, 2, [c["gap"]])
            if hit is not None:
                self.set_cfg(gap=hit)
        if m == "cartoon":
            half += 6
            a, _ = self.chips(u, t("still"), x, y, half - 6, yes, 2, [c["still"]])
            b, y = self.chips(u, t("alone"), x + half + 6, y, half - 6, yes, 2, [c["alone"]])
            if a is not None:
                self.set_cfg(still=a)
            if b is not None:
                self.set_cfg(alone=b)
        if m in modes.TWISTED:
            hit, y = self.chips(u, t("twist"), x, y, w, [(k, t("w_" + k)) for k in modes.TWISTS], 3, [c["twist"]])
            if hit:
                self.set_cfg(twist=hit)
            u.para(t("x_" + c["twist"]), x, y - 4, w, 13, MUT, lines=2)

    # ------------------------------------------------------------ the end of a game
    def p_over(self, u, s):
        if self.bar(u, s["name"], t("over"), False):
            return
        u.card(32, 92, 720, 676)
        win = [self.who(i) for i in s["winners"]]
        easy = s["easy"]
        if easy:
            head = t("thanks")
            u.text(t("nopoints"), 392, 222, 16, MUT, "N", "c", 660)
        elif s["duo"]:
            head = f"{t('duo')}: {sum(p['score'] for p in s['players']) // max(1, len(s['players']))}"
        elif len(win) == 1:
            head = f"{t('winner')} {win[0]['nick']}"
        else:
            head = t("tie")
        for i, p in enumerate(win[:3]):
            self.portrait(392 + (i - (len(win[:3]) - 1) / 2) * 90, 170, 40, p)
        u.text(head, 392, 248 if win else 180, 34, INK, "D", "c", 660)
        for i, p in enumerate(sorted(s["players"], key=lambda p: -p["stars" if easy else "score"])):
            y = 306 + i * 38
            if not easy:
                u.text(i + 1, 96, y, 18, MUT, "D", "c")
            self.portrait(136, y, 15, p, not p["on"])
            u.text(p["nick"], 166, y, 18, INK, "B" if p["id"] == s["you"] else "N", maxw=300)
            if not easy:
                u.text(f"{p['score']} {t('points')}", 700, y, 18, INK, "D", "r")
            if p["stars"]:
                x = 690 if easy else 540
                u.icon("st_star5", x - 14, y - 12, 24, YEL)
                u.text(p["stars"], x - 20, y, 17, INK, "D", "r")
        if s["you"] == s["host"]:
            if u.button(t("again"), 64, 700, 320, 50, YEL, 18, len(s["players"]) < s["min"]):
                self.client.send({"k": "start"})
            if u.button(t("tolobby"), 400, 700, 320, 50, PAPER, 18):
                self.client.send({"k": "lobby"})
        else:
            u.text(t("waithost"), 392, 726, 16, MUT, "N", "c")
        self.board_card(u, s, 784, 92, 464, 676)
