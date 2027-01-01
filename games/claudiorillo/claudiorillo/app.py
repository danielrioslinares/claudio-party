"""Screens and the main loop."""
import os, socket, time, traceback, uuid
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
import pygame as pg
from . import i18n, store
from .i18n import t
from common import net, profile, voice
from .net import Client, Finder, Server, VERSION, local_ips
from .room import Room
from .sound import Sound
from .studio import Studio, View
from .ui import BLU, CARD, COR, GRN, H, INK, LINE, MUT, PAPER, PEOPLE, SKY, UI, W, YEL


class App:
    def __init__(self, size=None):
        pg.init()
        pg.key.set_repeat(380, 35)
        if not size:
            dw, dh = pg.display.get_desktop_sizes()[0]
            k = min(1.6, dw * .9 / W, dh * .86 / H)
            size = (int(W * k), int(H * k))
        self.scr = pg.display.set_mode(size, pg.RESIZABLE)
        pg.display.set_caption("Claudiorillo")
        self.ui = UI(self.scr)
        im = pg.Surface((64, 64), pg.SRCALPHA)
        pg.draw.circle(im, YEL, (32, 32), 31)
        for x in (22, 42):
            pg.draw.circle(im, INK, (x, 27), 5)
        pg.draw.arc(im, INK, (17, 20, 30, 30), 3.5, 5.9, 4)
        pg.display.set_icon(im)
        self.set = store.settings()
        # A second window on the same computer plays as someone else, and does not touch the saved profile.
        self.lock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.lock.bind(("127.0.0.1", 5052))
            self.main = True
        except OSError:
            self.main = False
            self.set["token"] = uuid.uuid4().hex
            self.set["color"] = (self.set["color"] + 1 + int(time.time()) % 7) % 8
        self.owner, self.faces = profile.current(), {}
        if self.owner:                                         # every profile has its own seat in a room, and its own colour
            self.set["token"] = uuid.uuid5(uuid.NAMESPACE_OID, self.set["token"] + self.owner.id).hex
            self.set["nick"], self.set["color"] = self.owner.name, self.set.get("colors", {}).get(self.owner.id, self.set["color"]) % 8
        i18n.LANG = self.set["lang"]
        self.stats, self.sound = store.Stats(), Sound()
        self.sound.voice, self.sound.on = self.set["voice"], self.set["sound"]
        self.screen, self.error, self.note = "home", "", ("", 0)
        self.mode, self.rounds, self.maxp, self.pw, self.joinpw = "guess", 3, 10, "", ""
        self.server = self.client = self.talk = None
        self.pressed = None
        self.router, self.finder = None, Finder()
        self.free = None
        self.running, self.full = True, False
        self.clock = pg.time.Clock()
        self._clear()
        what, where = net.wish()                             # of the launcher
        if what == "host":
            self.host()
        elif what == "join":
            self.set["ip"] = net.shown(*where)
            self.connect(self.set["ip"], "")

    def _clear(self):
        self.st, self.st_at, self.lost = None, 0, False
        self.view, self.studio = View(), None
        self.chat, self.guess_text, self.text, self.sent = [], "", "", None
        self.said = self.gate = self.heard = None
        self.faces = {}

    # ------------------------------------------------------------ main loop
    def run(self):
        while self.running:
            self.frame(pg.event.get())
            pg.display.flip()
            self.clock.tick(60)
        self.quit_room()
        self.finder.stop()
        self.sound.close()
        self.save_set()
        pg.quit()

    def frame(self, events):
        for e in events:
            if e.type == pg.QUIT:
                self.running = False
            elif e.type == pg.VIDEORESIZE:
                self.scr = pg.display.get_surface()
                self.ui.resize(self.scr)
            elif e.type == pg.KEYDOWN and e.key == pg.K_F11:
                self.full = not self.full
                pg.display.toggle_fullscreen()
                self.ui.resize(pg.display.get_surface())
            elif e.type == pg.KEYDOWN and e.key in (pg.K_F4, pg.K_F5):
                if self.talk and self.pressed != e.key:        # not again and again while it is held
                    self.switch("f4" if e.key == pg.K_F4 else "f5")
                self.pressed = e.key
            elif e.type == pg.KEYUP:
                self.pressed = None
        self.network()
        self.ui.block = None
        self.ui.begin(events)
        getattr(self, "s_" + self.screen)()
        if self.note[1] > time.time():
            w = self.ui.width(self.note[0], 15) + 40
            w = min(w, W - 40)
            self.ui.box(W / 2 - w / 2, 744, w, 38, INK, 10)
            self.ui.text(self.note[0], W / 2, 763, 15, PAPER, "N", "c", w - 24)
        self.ui.end()

    def save_set(self):
        if self.main:
            try:
                kept = store.load("settings.json", {})
                if self.owner:                                 # token and colour of the profile stay apart
                    kept.setdefault("colors", {})[self.owner.id] = self.set["color"]
                store.save("settings.json", {**self.set, **{k: kept[k] for k in ("token", "color", "nick", "colors") if self.owner and k in kept}})
            except OSError:
                pass

    def tell(self, s, secs=3):
        self.note = (s, time.time() + secs)

    # ------------------------------------------------------------ talking
    def company(self):
        """The microphone is only open while there is somebody to talk to."""
        if any(p["on"] and p["id"] != self.st["you"] for p in self.st["players"]):
            if not self.talk:
                line = self.client
                self.talk = voice.Voice(lambda text: line.send({"k": "voice", "v": text}))
        else:
            self.quiet()

    def quiet(self):
        if self.talk:
            self.talk.close()
            self.talk = None

    def switch(self, key):
        self.talk.key(key)
        self.tell(t("v_" + self.talk.mic if key == "f4" else f"v_sound{int(self.talk.sound)}"))

    def switches(self, u):
        """Two small buttons in the bar: the own microphone, and the voices of the others."""
        if not self.talk:
            return
        mic, sound = self.talk.mic, self.talk.sound
        for x, key, on, icon, tip in ((866, "f4", mic == "on", "mic" if mic == "on" else "nomic", "v_" + mic), (901, "f5", sound, "sound" if sound else "nosound", f"v_sound{int(sound)}")):
            u.box(x, 26, 31, 31, (206, 240, 214) if on else (255, 205, 196), 8)
            u.icon(icon, x + 3, 29, 25, INK)
            if u.over(x, 26, 31, 31):
                u.tip = (t(tip), x - 60, 66)
            if u.click(x, 26, 31, 31):
                self.switch(key)

    # ------------------------------------------------------------ network
    def network(self):
        c = self.client
        if not c:
            return
        while self.client is c and not c.inbox.empty():
            m = c.inbox.get()
            k = m["k"]
            if k == "state":
                self.new_state(m)
                self.company()
            elif k == "voice":
                if self.talk:
                    self.talk.hear(m["i"], m["v"])
            elif k == "ops":
                self.view.load(m["ops"], m.get("replay", 0), m.get("final", False))
                if self.studio:
                    self.studio.reset(m["ops"])
                self.base_ops = m["ops"]
            elif k == "voices":
                self.sound.prepare(m["items"])
            elif k == "op":
                self.view.add(m["o"])
            elif k == "undo":
                self.view.undo()
            elif k == "live":
                self.view.on_live(m["h"], m["p"])
            elif k == "chat":
                self.chat = (self.chat + [m])[-40:]
                if m["g"] in ("ok", "join"):
                    self.sound.play(m["g"])
            elif k == "result":
                if self.main:
                    self.stats.add(m)
                self.sound.play("win" if m["won"] is not False else "end")
            elif k == "match":
                try:
                    profile.keep(profile.clean_match(m["match"]), [profile.clean(c) for c in m["cards"]])
                except profile.WRONG:
                    pass
            elif k == "faces":
                self.faces = {int(i): f for i, f in m["f"].items() if profile.clean({"face": f})["face"]}
            elif k == "net":
                self.lost = True
                self.quiet()
            elif k == "error":
                self.quit_room()
                self.error, self.screen = t("e_" + m["e"]), "home"

    def new_state(self, m):
        old = self.st
        self.st, self.st_at, self.lost = m, time.monotonic(), False
        self.screen = "room"
        ph = m["phase"]
        key = (ph, m.get("turn"), m.get("round"), m.get("story"))
        if key != getattr(self, "key", None):
            self.key = key
            self.sent = None
            self.guess_text = ""
            self.ui.focus = {"draw": "guess", "write": "text", "describe": "text"}.get(ph)
            if ph in ("write", "describe"):
                self.text = m.get("draft", "")
            if (ph == "draw" and m["drawer"] == m["you"]) or (ph == "draw2" and m["playing"]):
                self.studio = Studio(False, lambda o: self.client.send({"k": "op", "o": o}), lambda: self.client.send({"k": "undo"}),
                                     (lambda h, p: self.client.send({"k": "live", "h": h, "p": p})) if ph == "draw" else None)
                self.studio.reset(self.base_ops)
            elif ph != "turn_end":
                self.studio = None
            if ph == "choose" and old and old["phase"] in ("lobby", "over"):
                self.chat = []
            if ph in ("draw", "write", "draw2", "describe"):
                self.sound.play("start")
            if ph == "turn_end":
                self.sound.play("end")
        if ph == "reveal" and m["step"] in (0, 3):
            k = (m["round"], m["story"], m["step"])
            if self.said != k:
                self.said = k
                self.gate = (m["text"], m["lang"]) if m["step"] == 0 else (m["desc"], m["dlang"])
                self.gate_until = time.monotonic() + 4
                self.heard = None

    def left(self):
        s = self.st
        return None if s["left"] is None else max(0, s["left"] - (time.monotonic() - self.st_at))

    def hello(self, pw):
        return dict(k="hello", v=VERSION, token=self.set["token"], nick=self.set["nick"].strip(), color=self.set["color"], lang=i18n.LANG, pw=pw, card=profile.card("claudiorillo"))

    def host(self):
        if not self.set["nick"].strip():
            self.error, self.ui.focus = t("e_nick"), "nick"
            return
        self.board = store.load("board.json", {})
        r = Room(self.set["room"].strip() or f"{t('roomof')} {self.set['nick']}"[:24], self.mode, self.rounds, self.maxp, self.pw, self.set["token"], board=self.board)
        s = Server(r)
        if s.start():
            self.error = t("e_port")
            return
        self.server, self.router = s, net.Router(s.port)
        self.router.start()
        self.connect(net.shown("127.0.0.1", s.port), self.pw)

    def connect(self, address, pw):
        if not self.set["nick"].strip():
            self.error, self.ui.focus = t("e_nick"), "nick"
            return
        try:
            ip, port = net.split(address)
        except ValueError:
            self.error, self.ui.focus = t("e_ip"), "ip"
            return
        self.save_set()
        self._clear()
        self.key, self.base_ops = None, []
        self.error, self.screen = "", "connecting"
        self.client = Client(ip, port, self.hello(pw))

    def quit_room(self):
        self.sound.hush()
        self.quiet()
        if self.client:
            self.client.close()
        if self.server:
            self.server.stop()
            self.router.close_later()
            try:
                store.save("board.json", self.board)
            except OSError:
                pass
        self.client = self.server = None
        self._clear()

    # ------------------------------------------------------------ home
    def s_home(self):
        u, s = self.ui, self.set
        x = 64
        for i, ch in enumerate("Claudiorillo"):
            x += u.text(ch, x, 92 + (4 if i % 2 else -4), 76, (YEL, COR, SKY, (140, 220, 150))[i % 4], "D")
        u.text(t("tag"), 68, 152, 19, (220, 236, 230))
        if self.error:
            u.box(64, 180, 1152, 34, COR, 8)
            u.text(self.error, W / 2, 197, 16, PAPER, "B", "c", 1130)
        n = u.lang(1132, 20, i18n.LANG)
        if n != i18n.LANG:
            i18n.LANG = s["lang"] = n
        # create
        u.card(64, 230, 560, 520)
        u.text(t("create"), 92, 268, 28, INK, "D")
        u.text(t("createsub"), 92, 296, 14, MUT)
        s["room"] = u.field("room", 92, 340, 504, s["room"], 24, f"{t('roomof')} {s['nick'] or '...'}", t("roomname"))
        u.text(t("mode"), 92, 402, 13, MUT)
        for i, (k, d) in enumerate((("guess", "from2"), ("broken", "from3"))):
            X = 92 + i * 256
            if self.mode_card(k, d, X, 416, 248, 78, self.mode == k):
                self.mode = k
                self.rounds = 3 if k == "guess" else 1
        self.maxp = self.stepper(t("players"), 92, 536, self.maxp, 2, 10)
        self.rounds = self.stepper(t("rounds"), 260, 536, self.rounds, 1, 5)
        self.pw = u.field("pw", 428, 536, 168, self.pw, 30, t("optional"), t("password"), secret=True)
        if u.button(t("create"), 92, 612, 504, 54, YEL, 20):
            self.host()
        if u.button(t("freedraw"), 92, 686, 504, 44, PAPER, 16):
            self.free = self.free or Studio()
            self.screen = "free"
        # join
        u.card(656, 230, 560, 318)
        u.text(t("joinroom"), 684, 268, 28, INK, "D")
        s["ip"] = u.field("ip", 684, 318, 340, s["ip"], 60, "192.168.1.20", t("ip"))
        self.joinpw = u.field("jpw", 1036, 318, 152, self.joinpw, 30, t("optional"), t("password"), secret=True)
        if u.button(t("join"), 684, 370, 504, 46, BLU, 19) or u.enter in ("ip", "jpw"):
            self.connect(s["ip"], self.joinpw)
        rooms = self.finder.rooms()[:2]
        u.text(t("lan") if rooms else t("nolan"), 684, 442, 14, MUT)
        for i, r in enumerate(rooms):
            y = 458 + i * 40
            u.box(684, y, 504, 35, PAPER, 8)
            u.text(r["name"], 696, y + 17, 15, maxw=170)
            u.text(f"{t(r['mode']) if r['mode'] in ('guess', 'broken') else ''}  {r['players']}/{r['most']}  {r['ip']}", 1086, y + 17, 13, MUT, "N", "r", 205)
            if u.button(t("join"), 1098, y + 3, 82, 26, BLU, 13):
                s["ip"] = net.shown(r["ip"], r["port"])
                if r["locked"] and not self.joinpw:
                    u.focus, u.clicked_field = "jpw", True
                else:
                    self.connect(s["ip"], self.joinpw)
        # you
        u.card(656, 566, 560, 184)
        u.text(t("you"), 684, 598, 22, INK, "D")
        if self.owner and self.owner.face:
            u.photo(738, 672, 42, s["color"], self.owner.face)
        else:
            u.face(738, 672, 42, s["color"])
        s["nick"] = u.field("nick", 806, 626, 200, s["nick"], 14, t("nickph"), t("nick"))
        for i, c in enumerate(PEOPLE):
            X, Y = 1034 + i % 4 * 40, 626 + i // 4 * 38
            if i == s["color"]:
                u.disc(X, Y, 17, INK)
                u.disc(X, Y, 15, CARD)
            u.disc(X, Y, 12, c)
            if u.click(X - 17, Y - 17, 34, 34):
                s["color"] = i
        if u.button(t("stats"), 806, 690, 200, 40, PAPER, 15):
            self.sum, self.screen = self.stats.summary(), "stats"
        for i, k in enumerate(("sound", "voice")):
            X = 1022 + i * 92
            u.box(X, 696, 22, 22, PAPER, 5)
            u.box(X, 696, 22, 22, LINE, 5, 2)
            if s[k]:
                u.icon("check", X, 696, 22, GRN)
            u.text(t(k), X + 28, 707, 14, maxw=62)
            if u.click(X, 694, 88, 26):
                s[k] = not s[k]
                self.sound.on, self.sound.voice = s["sound"], s["voice"]

    def mode_card(self, k, d, x, y, w, h, sel):
        u = self.ui
        u.box(x, y, w, h, PAPER, 10)
        u.box(x, y, w, h, BLU if sel else LINE, 10, 3 if sel else 2)
        u.text(t(k), x + 16, y + h * .36, 17, INK, "D")
        u.text(t(d), x + 16, y + h * .7, 13, MUT)
        return u.click(x, y, w, h)

    def stepper(self, label, x, y, v, lo, hi, step=1, w=152, fmt="{}"):
        u = self.ui
        u.text(label, x, y - 12, 13, MUT)
        u.box(x, y, w, 38, PAPER, 8)
        u.box(x, y, w, 38, LINE, 8, 2)
        u.text(fmt.format(v), x + w / 2, y + 19, 16, INK, "N", "c")
        for s, X in (("−", x + 4), ("+", x + w - 36)):
            u.box(X, y + 4, 32, 30, CARD, 6)
            u.text(s, X + 16, y + 18, 18, INK, "B", "c")
            if u.click(X, y + 4, 32, 30):
                v = max(lo, min(hi, v + (step if s == "+" else -step)))
        return v

    def s_connecting(self):
        u = self.ui
        u.card(440, 320, 400, 160)
        u.text(t("connecting"), 640, 366, 24, INK, "D", "c")
        if u.button(t("cancel"), 560, 410, 160, 42, PAPER, 16):
            self.quit_room()
            self.screen = "home"

    # ------------------------------------------------------------ free drawing and statistics
    def s_free(self):
        u, st = self.ui, self.free
        u.card(16, 14, 1248, 56)
        u.text("Claudiorillo", 36, 42, 24, INK, "D")
        if u.button(t("savepng"), 966, 22, 150, 36, YEL, 15):
            self.save_png(st)
        back = u.button(t("back"), 1128, 22, 120, 36, PAPER, 15)
        st.draw_all(u)
        st.layers(u, 952, 86, 312)
        if back:
            self.screen, u.block = "home", None

    def save_png(self, v):
        try:
            p = os.path.join(store.pictures(), time.strftime("claudiorillo_%Y-%m-%d_%H-%M-%S.png"))
            pg.image.save(v.doc.flat(), p)
            self.tell(f"{t('saved')} {p}", 5)
        except (OSError, pg.error, TypeError) as e:
            self.tell(str(e), 5)

    def s_stats(self):
        u, s = self.ui, self.sum
        u.card(16, 14, 1248, 56)
        u.text(t("stats"), 36, 42, 24, INK, "D")
        if u.button(t("back"), 1128, 22, 120, 36, PAPER, 15):
            self.screen = "home"
        pct = lambda a, b: f"{100 * s.get(a, 0) / s[b]:.0f} %" if s.get(b, 0) >= 10 else f"{s.get(a, 0):.0f}/{s.get(b, 0)}"
        sec = lambda v: f"{v:.1f} s" if v else "-"
        cols = [(t("s_general"), YEL, [("s_games", s["games"]), ("s_wins", pct("wins", "contests")), ("s_streak", s["best_streak"]), ("s_duo", s["duo"])]),
                (t("guess"), SKY, [("s_guess", pct("guess_ok", "guess_n")), ("s_avg", sec(s.get("guess_t", 0) / max(1, s.get("guess_ok", 0)))), ("s_best", sec(s["guess_best"])), ("s_draw", pct("draw_ok", "draw_n"))]),
                (t("broken"), (150, 222, 160), [("s_auth", pct("auth_ok", "auth_n")), ("s_mean", pct("mean_ok", "mean_n")), ("s_stars", s.get("stars", 0))])]
        for i, (h, c, rows) in enumerate(cols):
            x = 64 + i * 392
            u.card(x, 120, 368, 560)
            u.box(x, 120, 368, 64, c, 12)
            u.text(h, x + 24, 152, 24, INK, "D")
            for j, (k, v) in enumerate(rows):
                y = 214 + j * 112
                u.text(t(k), x + 24, y, 15, MUT, maxw=320)
                u.text(v, x + 24, y + 42, 42, INK, "D")
        u.text("%  " + t("s_after"), 640, 716, 14, (220, 236, 230), "N", "c")

    # ------------------------------------------------------------ room
    def s_room(self):
        s = self.st
        getattr(self, "p_" + s["phase"])(self.ui, s)
        if self.lost:
            self.ui.box(390, 70, 500, 34, COR, 8)
            self.ui.text(t("reconnect"), 640, 87, 16, PAPER, "B", "c")

    def who(self, i):
        return next((p for p in self.st["players"] if p["id"] == i), dict(nick="?", color=0, score=0, id=0))

    def portrait(self, x, y, r, p, dim=False):
        """The picture of a player's profile, or the face in their colour. Whoever talks has a green ring."""
        if self.talk and (voice.ME if p["id"] == self.st["you"] else p["id"]) in self.talk.talking():
            self.ui.disc(x, y, r + max(3, r * .16), GRN)
        if p["id"] in self.faces:
            self.ui.photo(x, y, r, p["color"], self.faces[p["id"]], dim)
        else:
            self.ui.face(x, y, r, p["color"], dim)

    def bar(self, u, title, sub="", timer=True):
        s = self.st
        u.card(16, 14, 1248, 56)
        u.text(title, 36, 42, 21, INK, "D", maxw=230)
        if sub:
            u.text(sub, 565, 42, 18, INK, "D", "c", 580)
        self.switches(u)
        l = self.left()
        if timer and l is not None:
            c = COR if l < 11 else INK
            u.text(f"{int(l + .99)} s", 1140, 42, 18, c, "D", "r")
            tot = max(getattr(self, "_tot", (None, 1))[1] if getattr(self, "_tot", (None,))[0] == self.key else 1, l)
            self._tot = (self.key, tot)
            u.box(940, 35, 140, 14, LINE, 7)
            u.box(940, 35, max(8, 140 * l / tot), 14, c if l < 11 else GRN, 7)
            k = int(l)
            if l < 6 and k != getattr(self, "_tick", None) and s["phase"] in ("draw", "write", "draw2", "describe"):
                self.sound.play("tick")
            self._tick = k
        if u.button(t("leave"), 1160, 24, 90, 32, PAPER, 14):
            self.quit_room()
            self.screen = "home"
            return True
        return False

    def players(self, u, x, y, w, h):
        s = self.st
        u.card(x, y, w, h)
        u.text(t("players"), x + 18, y + 25, 18, INK, "D")
        ps = sorted(s["players"], key=lambda p: -p["score"])
        step = min(34, (h - 48) / max(1, len(ps)))
        for i, p in enumerate(ps):
            Y = y + 58 + i * step
            self.portrait(x + 30, Y, min(13, step / 2 - 1), p, not p["on"])
            d = s.get("drawer") == p["id"] and s["phase"] in ("choose", "draw", "turn_end")
            nm = p["nick"] + (f" ({t('draws')})" if d else "")
            u.text(nm, x + 50, Y, 15, INK if p["on"] else MUT, "B" if p["id"] == s["you"] else "N", maxw=w - 150)
            if p["done"]:
                u.icon("check", x + w - 88, Y - 11, 22, GRN)
            u.text(p["score"], x + w - 18, Y, 15, INK, "B", "r")

    def chat_box(self, u, x, y, w, h, can, why=""):
        u.card(x, y, w, h)
        u.text(t("answers"), x + 18, y + 25, 18, INK, "D")
        n = int((h - 98) / 25)
        for i, m in enumerate(self.chat[-n:]):
            Y = y + 56 + i * 25
            g = m["g"]
            if g == "say" or g == "in":
                k = u.text(m["n"], x + 18, Y, 14, MUT, maxw=100)
                u.text(m["t"], x + 26 + k, Y, 15, GRN if g == "in" else INK, maxw=w - 46 - k)
            elif g == "near":
                u.text(f"{m['t']}: {t('c_near')}", x + 18, Y, 14, (176, 104, 0), "B", maxw=w - 34)
            else:
                u.text(f"{m['t']} {t('c_' + g)}", x + 18, Y, 14, GRN if g == "ok" else MUT, "B" if g == "ok" else "N", maxw=w - 34)
        if can:
            if u.focus is None and not u.down:
                u.focus = "guess"
            self.guess_text = u.field("guess", x + 12, y + h - 48, w - 24, self.guess_text, 60, why or t("typeguess"))
            if u.enter == "guess" and self.guess_text.strip():
                self.client.send({"k": "chat", "t": self.guess_text})
                self.guess_text = ""
        else:
            u.box(x + 12, y + h - 48, w - 24, 36, (228, 232, 227), 8)
            u.text(why, x + w / 2, y + h - 30, 13, MUT, "N", "c", w - 36)

    # -- lobby
    def p_lobby(self, u, s):
        if self.bar(u, s["name"], "", False):
            return
        host = s["you"] == s["host"]
        u.card(32, 92, 560, 676)
        u.text(f"{t('players')}  {len(s['players'])}/{s['max']}", 60, 126, 22, INK, "D")
        for i, p in enumerate(s["players"]):
            x, y = 60 + i % 2 * 256, 152 + i // 2 * 62
            u.box(x, y, 246, 54, PAPER, 10)
            self.portrait(x + 30, y + 27, 18, p)
            u.text(p["nick"], x + 58, y + (20 if p["id"] == s["host"] else 27), 16, INK, "B" if p["id"] == s["you"] else "N", maxw=176)
            if p["id"] == s["host"]:
                u.text(t("host"), x + 58, y + 39, 12, MUT)
            if p.get("elo") is not None:
                u.text(f"ELO {p['elo']:.0f}", x + 234, y + 39, 12, MUT, "N", "r")
        c = s["cfg"]
        for i, (k, d) in enumerate((("guess", "from2"), ("broken", "from3"))):
            if self.mode_card(k, d, 60 + i * 256, 480, 246, 70, c["mode"] == k) and host and c["mode"] != k:
                self.client.send({"k": "cfg", "mode": k, "rounds": 3 if k == "guess" else 1})
        r = self.stepper(t("rounds"), 60, 588, c["rounds"], 1, 5, w=246)
        opts = [60, 80, 100, 120, 180]
        i = opts.index(c["draw"])
        j = self.stepper(t("drawtime"), 316, 588, i, 0, 4, w=246, fmt="")
        u.text(f"{c['draw']} s", 439, 607, 16, INK, "N", "c")
        if host and (r != c["rounds"] or j != i):
            self.client.send({"k": "cfg", "rounds": r, "draw": opts[j]})
        n = len(s["players"])
        if host:
            if u.button(t("start") if n >= s["min"] else f"{t('need')} {s['min']}", 60, 672, 502, 58, YEL, 21, n < s["min"]):
                self.client.send({"k": "start"})
        else:
            u.box(60, 672, 502, 58, (228, 232, 227), 10)
            u.text(t("waithost"), 311, 701, 16, MUT, "N", "c", 480)
        y = 92
        if self.server:
            if not hasattr(self, "_ips") or self._ips[0] < time.time() - 5:
                self._ips = (time.time(), local_ips())
            ips = self._ips[1][:4] or ["127.0.0.1"]
            d = 50 if len(ips) > 2 else 0
            u.card(624, 92, 624, 330 + d)
            u.text(t("share"), 652, 126, 22, INK, "D")
            u.text(t("sharelan"), 652, 160, 14, MUT)
            for i, ip in enumerate(ips):
                self.address(u, 652 + i % 2 * 290, 174 + i // 2 * 50, 274, net.shown(ip, self.server.port))
            u.text(t("sharenet"), 652, 250 + d, 14, MUT)
            r = self.router
            if r.state == "open":
                self.address(u, 652, 264 + d, 340, r.address)
            elif u.button(t("openport"), 652, 264 + d, 340, 40, BLU, 15, r.state == "asking"):
                r.start()
            u.para(t("r_" + r.state), 652, 322 + d, 568, 15, GRN if r.state == "open" else INK if r.state in ("idle", "asking") else (170, 60, 50))
            y = 440 + d
        self.board_card(u, s, 624, y, 624, 768 - y)

    def address(self, u, x, y, w, a):
        u.box(x, y, w, 44, PAPER, 8)
        u.text(a, x + 14, y + 22, 18, INK, "B", maxw=w - 100)
        if u.button(t("copy"), x + w - 80, y + 6, 72, 28, YEL, 13):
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

    # -- mode 1
    def p_choose(self, u, s):
        if self.bar(u, f"{t('turn')} {s['turn']} {t('of')} {s['turns']}"):
            return
        me = s["drawer"] == s["you"]
        if me:
            u.card(140, 180, 680, 360)
            u.text(t("choose"), 480, 232, 30, INK, "D", "c")
            for i, (w, k, c) in enumerate(zip(s["options"], ("easy", "medium", "hard"), ((150, 222, 160), YEL, (255, 150, 130)))):
                x = 172 + i * 210
                if u.button(w, x, 310, 196, 120, c, 24):
                    self.client.send({"k": "pick", "i": i})
                u.text(t(k), x + 98, 464, 15, MUT, "N", "c")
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
            if self.bar(u, f"{t('turn')} {s['turn']} {t('of')} {s['turns']}", f"{t('draw')}:  {s['word'].upper()}"):
                return
            self.studio.draw_all(u)
            y = self.studio.layers(u, 952, 86, 312) + 14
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
                if ch != " ":
                    u.box(x + 2, 55, k - 5, 3, INK, 0)
                    if ch != "_":
                        u.text(ch.upper(), x + k / 2, 40, 20, INK, "D", "c")
                x += k
        self.view.draw(u, 16, 86, 920, 630)
        u.text(f"{self.who(s['drawer'])['nick']} {t('draws')}", 26, 748, 18, PAPER, "D")
        self.players(u, 952, 86, 312, 300)
        done = any(p["id"] == s["you"] and p["done"] for p in s["players"])
        self.chat_box(u, 952, 402, 312, 384, True, t("solvedchat") if done else "")

    def p_turn_end(self, u, s):
        if self.bar(u, f"{t('turn')} {s['turn']} {t('of')} {s['turns']}", f"{t('theword')}:  {s['word'].upper()}"):
            return
        v = self.studio if self.studio and s["drawer"] == s["you"] else self.view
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

    # -- mode 2
    def head(self, s):
        return f"{t('round')} {s['round']} {t('of')} {s['rounds']}"

    def idle(self, u, s):
        u.card(300, 240, 460, 200)
        u.para(t("watching"), 330, 300, 400, 20, INK, "D", "c")
        self.players(u, 952, 86, 312, 420)

    def is_done(self, s):
        return any(p["id"] == s["you"] and p["done"] for p in s["players"])

    def sentence(self, u, s, x, y, w, ph):
        """Text box that saves as you type, with a Done button."""
        done = self.is_done(s)
        if done:
            u.box(x, y, w, 50, (228, 232, 227), 8)
            u.text(self.text, x + 14, y + 25, 19, maxw=w - 28)
        else:
            self.text = u.field("text", x, y, w, self.text, 90, ph, None, 50, 19)
        if self.text != self.sent:
            self.sent = self.text
            self.client.send({"k": "draft", "t": self.text})
        if done:
            if u.button(t("edit"), x + w + 14, y, 130, 46, PAPER, 17):
                self.client.send({"k": "done", "v": False})
                u.focus, u.clicked_field = "text", True
        elif u.button(t("done"), x + w + 14, y, 130, 46, GRN, 18, not self.text.strip(), PAPER) or (u.enter == "text" and self.text.strip()):
            self.client.send({"k": "done"})
        return done

    def p_write(self, u, s):
        if self.bar(u, self.head(s)):
            return
        if not s["playing"]:
            return self.idle(u, s)
        u.card(64, 240, 860, 300)
        u.text(t("write"), 494, 296, 32, INK, "D", "c")
        u.text(t("writesub"), 494, 342, 17, MUT, "N", "c", 800)
        if self.sentence(u, s, 104, 400, 636, t("writeph")):
            u.text(t("waiting"), 494, 500, 16, MUT, "N", "c")
        self.players(u, 952, 86, 312, 420)

    def p_draw2(self, u, s):
        if self.bar(u, self.head(s), f"{t('draw')}:  {s.get('text', '')}" if s["playing"] else ""):
            return
        if not s["playing"] or not self.studio:
            return self.idle(u, s)
        others = [p for p in s["players"] if p["id"] != s["you"]]
        if not s["guess"]:
            return self.who_first(u, s, others)
        self.studio.draw_all(u)
        y = self.studio.layers(u, 952, 86, 312) + 14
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
        n = sum(p["done"] for p in s["players"])
        d = self.is_done(s)
        if u.button(f"{t('waiting')} {n}/{len(s['players'])}" if d else t("done"), 964, 732, 288, 42, PAPER if d else GRN, 17, tc=INK if d else PAPER):
            self.client.send({"k": "done", "v": not d})

    def who_first(self, u, s, others):
        """Nobody draws before saying who wrote the sentence, so that it is not forgotten."""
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

    def p_describe(self, u, s):
        if self.bar(u, self.head(s), t("describe") if s["playing"] else ""):
            return
        if not s["playing"]:
            return self.idle(u, s)
        self.view.draw(u, 54, 86, 846, 580)
        u.card(16, 690, 920, 92)
        self.sentence(u, s, 36, 711, 738, t("describeph"))
        self.players(u, 952, 86, 312, 420)

    def spoken(self):
        """True once the current sentence may be shown: the moment its voice starts."""
        if self.gate:
            if self.sound.waiting(*self.gate) and time.monotonic() < self.gate_until:
                return False
            secs = self.sound.speak(*self.gate) or 1.2 + len(self.gate[0]) / 15       # without a voice: time to read it
            self.heard = (time.monotonic() + secs + .1, list(self.said))
            self.gate = None
        if self.heard and time.monotonic() >= self.heard[0]:
            self.client.send({"k": "heard", "s": self.heard[1]})
            self.heard = None
        return True

    def p_reveal(self, u, s):
        if self.bar(u, t("broken"), f"{t('story')} {s['story']} {t('of')} {s['stories']}", False):
            return
        k = s["step"]
        if k == 0:
            self.view.feed()     # gets the drawing ready while the sentence is read
        if k not in (0, 3):
            self.gate = None
        now = self.spoken()
        u.card(32, 92, 330, 176, YEL)
        a = self.who(s.get("author"))
        u.text(f"{a['nick']} {t('wrote')}" if k >= 2 else t("someonewrote"), 52, 118, 14, (110, 84, 10), maxw=290)
        if k or now:
            u.para(s["text"], 52, 134, 290, 21 if len(s["text"]) > 45 else 24, INK, "D", lines=5)
        else:
            u.text(t("listen"), 52, 156, 20, (150, 116, 20), "D")
        if k >= 1:
            self.view.draw(u, 384, 92, 858, 588)
            n = f"{t('drawingby')} {self.who(s['artist'])['nick']}"
            w = u.width(n, 14, "B") + 28
            u.box(396, 104, w, 30, INK, 8)
            u.text(n, 410, 119, 14, PAPER, "B")
        if k >= 2:
            u.card(32, 286, 330, 184)
            u.text(t("whowrote"), 52, 314, 19, INK, "D")
            ar, g = self.who(s["artist"]), s["guess"]
            self.portrait(80, 368, 24, ar)
            u.text(f"{ar['nick']} {t('thinks') if g else t('noguess')}", 118, 356, 14, MUT, maxw=228)
            if g:
                u.text(self.who(g)["nick"], 118, 382, 20, INK, "D", maxw=228)
                ok = g == s["author"]
                m = t("right") if ok else t("wrong")
                w = u.width(m, 14, "B") + 28
                u.box(52, 416, w, 32, GRN if ok else COR, 8)
                u.text(m, 66, 432, 14, PAPER, "B")
        if k >= 3:
            u.card(32, 488, 330, 192, SKY)
            u.text(f"{self.who(s['describer'])['nick']} {t('described')}", 52, 514, 14, (20, 70, 110), maxw=290)
            d = s["desc"] or t("nodesc")
            if k > 3 or now:
                u.para(d, 52, 530, 290, 21 if len(d) > 45 else 24, INK, "D", lines=5)
            else:
                u.text(t("listen"), 52, 552, 20, (30, 90, 135), "D")
        u.card(32, 698, 1210, 84)
        nxt = s["you"] == s["host"]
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
            l = self.left() or 0
            u.text(f"{int(l + .99)} s", 1159, 729, 22, COR if l < 6 else INK, "D", "c")
            u.box(1094, 748, 130, 12, LINE, 6)
            u.box(1094, 748, max(8, 130 * min(1, l / 15)), 12, COR if l < 6 else GRN, 6)
        elif nxt and u.button(t("next"), 1094, 716, 130, 48, BLU, 16):
            self.client.send({"k": "next"})

    # -- end
    def p_over(self, u, s):
        if self.bar(u, s["name"], t("over"), False):
            return
        u.card(32, 92, 720, 676)
        win = [self.who(i) for i in s["winners"]]
        if s["duo"]:
            head = f"{t('duo')}: {sum(p['score'] for p in s['players']) // max(1, len(s['players']))}"
        elif len(win) == 1:
            head = f"{t('winner')} {win[0]['nick']}"
        else:
            head = t("tie")
        for i, p in enumerate(win[:3]):
            self.portrait(392 + (i - (len(win[:3]) - 1) / 2) * 90, 170, 40, p)
        u.text(head, 392, 248 if win else 180, 34, INK, "D", "c", 660)
        for i, p in enumerate(sorted(s["players"], key=lambda p: -p["score"])):
            y = 306 + i * 38
            u.text(i + 1, 96, y, 18, MUT, "D", "c")
            self.portrait(136, y, 15, p, not p["on"])
            u.text(p["nick"], 166, y, 18, INK, "B" if p["id"] == s["you"] else "N", maxw=360)
            u.text(f"{p['score']} {t('points')}", 700, y, 18, INK, "D", "r")
        if s["you"] == s["host"]:
            if u.button(t("again"), 64, 700, 320, 50, YEL, 18, len(s["players"]) < s["min"]):
                self.client.send({"k": "start"})
            if u.button(t("tolobby"), 400, 700, 320, 50, PAPER, 18):
                self.client.send({"k": "lobby"})
        else:
            u.text(t("waithost"), 392, 726, 16, MUT, "N", "c")
        self.board_card(u, s, 784, 92, 464, 676)


def main():
    try:
        App().run()
    except Exception:
        p = os.path.join(store.folder(), "error.log")
        with open(p, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S\n") + traceback.format_exc() + "\n")
        try:
            pg.display.message_box("Claudiorillo", f"Error. {p}", "error")
        except pg.error:
            pass
        raise


if __name__ == "__main__":
    main()
