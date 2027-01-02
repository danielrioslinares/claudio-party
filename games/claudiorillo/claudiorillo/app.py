"""The window: the main loop, what arrives from the room, the home page and the statistics. The pages of a game: lobby.py, turns.py and shows.py."""
import os, socket, threading, time, traceback, uuid
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
import pygame as pg
from . import i18n, store, words
from .i18n import t
from common import net, profile, voice
from .lobby import Lobby
from .modes import CFG, FUN, MODES
from .net import Client, Finder, Server, VERSION
from .room import Room
from .sheets import Sheets
from .shows import Shows
from .sound import Sound
from .studio import Shared, Studio
from .turns import Turns, WRITES
from .ui import BLU, CARD, COR, GRN, H, INK, LINE, MUT, PAPER, PEOPLE, SKY, UI, W, YEL


class App(Lobby, Turns, Shows):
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
        self.maxp, self.pw, self.joinpw = 10, "", ""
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
        self.view, self.studio = Shared(self._op, self._live), None          # view: what the others draw, and the canvas of The mole
        self.sheets, self.hero_id = Sheets(), None
        self.chat, self.guess_text, self.text, self.sent = [], "", "", None
        self.said = self.gate = self.heard = None
        self.faces, self.panel, self.picked, self.reel = {}, None, None, None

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
        if not self.ui.held:                                   # while the hand draws, nothing else
            self.sheets.work()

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
                self.view.load(m["ops"])
                self.view.sent = False
                self.hero_id = None
                if self.studio:
                    self.studio.reset(m["ops"])
                self.base_ops = m["ops"]
            elif k == "copied":
                if self.studio:
                    self.studio.reset(m["ops"])
            elif k == "clear":
                self.sheets.clear()
                self.sheets.size = (720, 493) if self.st and self.st["cfg"]["mode"] == "cartoon" else (900, 616)
                self.hero_id = None
            elif k == "sheet":
                self.sheets.add(m["i"], m["ops"], not m.get("under"))
            elif k == "voices":
                self.sound.prepare(m["items"])
            elif k == "op":
                self.view.add(m["o"])
                self.view.sent = False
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

    def _op(self, o):
        self.client.send({"k": "op", "o": o})

    def _undo(self):
        self.client.send({"k": "undo"})

    def _live(self, h, p):
        self.client.send({"k": "live", "h": h, "p": p})

    def new_state(self, m):
        old = self.st
        self.st, self.st_at, self.lost = m, time.monotonic(), False
        self.screen = "room"
        ph, me = m["phase"], m["you"]
        if ph != "lobby":
            self.panel = None
        key = (ph, *(m.get(k) for k in ("round", "turn", "page", "book", "word_n", "now", "lap")))
        if key != getattr(self, "key", None):
            self.key, self.sent, self.guess_text, self.picked, self.closing = key, None, "", None, False
            task = m.get("task")
            writes = (ph == "page" and m["playing"] and task in WRITES) or (ph == "invent" and m["artist"] != me) or (ph == "lastword" and m.get("mole"))
            self.ui.focus = "text" if writes else "guess" if ph == "draw" and m["drawer"] != me else None
            self.text = m.get("draft", "")
            if m.get("playing") and not writes and ph in ("draw", "page", "sketch"):
                self.studio = Studio(False, self._op, self._undo, self._live if ph == "draw" else None, m["twist"])
                if m.get("part") is not None:
                    self.studio.part = m["part"]
                    if m["part"]:                              # room for the strip of the part above
                        self.studio.area = (160, 181, 752, 515)
                self.studio.reset(self.base_ops, self.sheets.ops.get(m.get("base"), []))
            elif ph != "turn_end":
                self.studio = None
            self.base_ops = []
            if old and old["phase"] in ("lobby", "over") and ph not in ("lobby", "over"):
                self.chat = []
                self.keep_cfg(m["cfg"])
            if ph in ("draw", "page", "sketch", "names", "invent", "believe", "accuse") or (ph == "strokes" and m["now"] == me):
                self.sound.play("start")
            if ph in ("turn_end", "truth", "unmask"):
                self.sound.play("end")
        if m.get("say") and m["cue"] != self.said:
            self.said = m["cue"]
            self.gate, self.gate_until, self.heard = tuple(m["say"]), time.monotonic() + 4, None
        elif not m.get("say"):
            self.gate = self.heard = None

    def keep_cfg(self, cfg):
        """The next room begins with the mode and the settings of this one."""
        if self.server:
            self.set["cfg"] = {k: v for k, v in cfg.items() if k in CFG or k == "sets"}

    def hero(self, u, i, x, y, w, h):
        """One finished drawing, big and with all its detail. Its small copy fills the gap while that is not ready."""
        if self.hero_id != i and i in self.sheets.ops:
            self.hero_id = i
            self.view.load(self.sheets.ops[i], final=True)
        if self.view.queue:
            self.view.feed(20)
            self.sheets.draw(u, i, x, y, w, h)
        else:
            self.view.draw(u, x, y, w, h)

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
        words.sets.cache_clear()                               # words that were added while the game was open
        cfg = self.set.get("cfg")
        r = Room(self.set["room"].strip() or f"{t('roomof')} {self.set['nick']}"[:24], self.maxp, self.pw, self.set["token"], self.board, **(cfg if isinstance(cfg, dict) else {}))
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
            if self.st:
                self.keep_cfg(self.st["cfg"])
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
        self.maxp = self.stepper(t("players"), 92, 424, self.maxp, 2, 10, w=244)
        self.pw = u.field("pw", 352, 424, 244, self.pw, 30, t("optional"), t("password"), secret=True)
        u.box(92, 490, 504, 64, (255, 240, 196), 10)
        u.para(t("inroom"), 112, 502, 464, 16, (110, 84, 10), "N", "c", lines=2)
        if u.button(t("create"), 92, 584, 504, 58, YEL, 21):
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
            u.text(f"{t(r['mode']) if r['mode'] in MODES else ''}  {r['players']}/{r['most']}  {r['ip']}", 1086, y + 17, 13, MUT, "N", "r", 205)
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

    def stepper(self, label, x, y, v, lo, hi, step=1, w=152, show=None):
        u = self.ui
        u.text(label, x, y - 12, 13, MUT)
        u.box(x, y, w, 38, PAPER, 8)
        u.box(x, y, w, 38, LINE, 8, 2)
        u.text(v if show is None else show, x + w / 2, y + 19, 16, INK, "N", "c")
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
        picture = v.doc.flat()
        self.keep(lambda path: pg.image.save(picture, path))

    def keep(self, make, end="png"):
        """Saves a picture in the folder of pictures, without making the window wait. make(path) writes it."""
        def work():
            try:
                p = os.path.join(store.pictures(), time.strftime("claudiorillo_%Y-%m-%d_%H-%M-%S.") + end)
                make(p)
                self.tell(f"{t('saved')} {p}", 5)
            except (OSError, pg.error, TypeError, ValueError) as e:
                self.tell(str(e), 5)
        self.tell(t("saving"), 30)
        self.saver = threading.Thread(target=work, daemon=True)
        self.saver.start()

    def s_stats(self):
        u, s = self.ui, self.sum
        u.card(16, 14, 1248, 56)
        u.text(t("stats"), 36, 42, 24, INK, "D")
        if u.button(t("back"), 1128, 22, 120, 36, PAPER, 15):
            self.screen = "home"
        pct = lambda a, b: f"{100 * s.get(a, 0) / s[b]:.0f} %" if s.get(b, 0) >= 10 else f"{s.get(a, 0):.0f}/{s.get(b, 0)}"
        sec = lambda v: f"{v:.1f} s" if v else "-"
        cols = [(t("s_general"), YEL, [("s_games", s["games"]), ("s_wins", pct("wins", "contests")), ("s_streak", s["best_streak"]), ("s_duo", s["duo"]), ("s_stars", s.get("stars", 0))]),
                (t("guess"), SKY, [("s_guess", pct("guess_ok", "guess_n")), ("s_avg", sec(s.get("guess_t", 0) / max(1, s.get("guess_ok", 0)))), ("s_best", sec(s["guess_best"])), ("s_draw", pct("draw_ok", "draw_n")), ("s_name", pct("name_ok", "name_n"))]),
                (t("s_chains"), (150, 222, 160), [("s_auth", pct("auth_ok", "auth_n")), ("s_mean", pct("mean_ok", "mean_n")), ("s_link", pct("link_ok", "link_n")), ("s_part", s.get("part_n", 0))]),
                (t("s_lies"), (217, 200, 245), [("s_real", pct("real_ok", "real_n")), ("s_fool", s.get("fool_n", 0)), ("s_mole", pct("mole_ok", "mole_n")), ("s_hide", pct("hide_ok", "hide_n"))])]
        for i, (h, c, rows) in enumerate(cols):
            x = 64 + i * 292
            u.card(x, 120, 276, 560)
            u.box(x, 120, 276, 58, c, 12)
            u.text(h, x + 22, 149, 22, INK, "D", maxw=236)
            for j, (k, v) in enumerate(rows):
                y = 206 + j * 96
                u.text(t(k), x + 22, y, 15, MUT, maxw=236)
                u.text(v, x + 22, y + 36, 34, INK, "D")
        u.text("%  " + t("s_after"), 640, 716, 14, (220, 236, 230), "N", "c")

    # ------------------------------------------------------------ room
    def s_room(self):
        s = self.st
        left = self.left()
        if left is not None and left < .45 and not self.closing and s["phase"] in ("draw", "page", "sketch", "strokes"):      # a stroke that is not finished counts too
            self.closing = True
            for canvas in (self.studio, self.view):
                if canvas:
                    canvas.finish()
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

    def bar(self, u, title, sub="", timer=True, left=None, note=""):
        """The bar on top. left: seconds, if not those of the page; note: small words under the sub title. True when the person left the room."""
        s = self.st
        u.card(16, 14, 1248, 56)
        u.text(title, 36, 42, 21, INK, "D", maxw=236)
        if sub:
            u.text(sub, 567, 33 if note else 42, 18, INK, "D", "c", 580)
        if note:
            u.text(note, 567, 56, 13, MUT, "N", "c", 580)
        self.switches(u)
        l = self.left() if left is None else left
        if timer and l is not None:
            tot = max(getattr(self, "_tot", (None, 1))[1] if getattr(self, "_tot", (None,))[0] == self.key else 1, l)
            self._tot = (self.key, tot)
            c = COR if l < min(11, tot * .4) else INK
            u.text(f"{int(l + .99)} s", 1140, 42, 18, c, "D", "r")
            u.box(940, 35, 140, 14, LINE, 7)
            u.box(940, 35, max(8, 140 * l / tot), 14, COR if c == COR else GRN, 7)
            k = int(l)
            if l < 6 and k != getattr(self, "_tick", None) and s["phase"] in ("draw", "page", "sketch", "names", "invent", "believe", "strokes", "accuse", "lastword"):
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
            if s["mode"] not in FUN:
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
