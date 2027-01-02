"""The window: menu, table and mouse."""
import math
import os
import secrets
import threading
import time
import urllib.request

from common import net, profile, voice
from common.files import read_json, write_json

from .cast import CAST
from .draw import FONT, SUITS, Pen, symbol
from .looks import PARTS, clean_look, random_look
from .net import Client
from .rules import CHANCES, COLOURS, DARK_TIME, LARGEST, LEAST, MAX_PLAYERS, MOST, PLAYING, POINTS, SLOW, TARGETS, TURN_TIME, TURN_TIMES, is_legal
from .sdl import Screen
from .server import EMOTES, VERSION, Server
from .shapes import curve, line, oval
from .sound import Sounds

W, H = 1440, 900
CX, CY = 720, 390                 # centre of the table
SETTINGS = os.path.join(os.path.expanduser("~"), ".cluno.json")
EMOTE_TIME = 1.5
WOBBLE = 0.22                     # seconds per drawing
PEEK_TIME = 2.2                   # how long the eyes of somebody who peeked stay on their victim
NOTE_TIME, FADE = 7.0, 1.2         # how long a note about what happened stays, and how long it takes to disappear
QUIETER = .55                     # how loud the cards of the others are, next to mine
JX, JY = 784, 390                 # where the pile is
# What the host can ban, as an example card and in words
KINDS = {k: ({"c": "wild", "v": k[4:] or "?"} if k[:4] == "wild" else {"c": "green", "v": "7", "j": True} if k == "j" else {"c": "blue", "v": "3", "dark": True} if k == "dark" else {"c": COLOURS[i % 4], "v": k},
             {"rev": "the direction changes", "skip": "the next one loses their turn", "wild": "always matches, you choose the colour",
              "wild+4": "always matches, you choose the colour, and the next one takes 4",
              "dark": "the lights go out for two seconds (only if cheating is allowed)", "j": "everybody has to touch it, the last one takes %d" % SLOW}.get(k, "the next one takes %s or answers" % k[1:])) for i, k in enumerate(CHANCES)}
USUAL = {"banned": [], "most": MOST, "time": TURN_TIME, "points": POINTS, "cheating": True}       # the match settings, see Game.choose
RETRY_TIME = 40                   # after losing the connection, keep trying this long


class Field:
    def __init__(self, text, limit):
        self.text, self.limit = text, limit


class App:
    def __init__(self, size=(1280, 800)):
        self.screen = Screen("Cluno", size, FONT)
        self.pen = Pen(self.screen)
        self.set = read_json(SETTINGS, {})
        self.night = bool(self.set.get("night", time.localtime().tm_hour >= 20 or time.localtime().tm_hour < 7))
        who = profile.current()
        self.sounds = Sounds(self.set.get("sounds") is not False)
        self.look_of = "look " + who.id if who else "look"                  # every profile has a face of its own
        self.look = clean_look(self.set.get(self.look_of) or self.set.get("look"))
        self.fields = {"name": Field(who.name if who else str(self.set.get("name", ""))[:12], 12),
                       "address": Field(str(self.set.get("address", ""))[:80], 80)}
        self.focus = None if self.fields["name"].text else "name"
        self.note = ""
        self.running, self.now = True, 0.0
        self.server = self.net = self.router = self.finder = self.closing = self.talk = None
        self.retry = None                   # after a lost connection: [where, when to try again, when to give up]
        self.mouse, self.click, self.released = (-1, -1), None, False
        self.clear_table()
        what, where = net.wish()                                            # of the launcher
        if what == "host":
            self.host()
        elif what == "join":
            self.fields["address"].text = net.shown(*where)
            self.connect(*where)

    def clear_table(self):
        self.st = None
        self.token_key = None
        self.sel = self.near = -1           # my lifted card, neighbour under the mouse (player id)
        self.sent_hover = None
        self.sent_at = 0.0
        self.mode = None                    # None, "accuse"
        self.drag = None                    # card I hold with the mouse: [id, where I took it, moved?]
        self.peeks = []                     # who was seen peeking: (player, victim, until)
        self.touched, self.touch_at = set(), 0.0      # who has touched the J, and when I saw it
        self.choosing = False               # the match settings are open
        self.honours = True                 # after a match: who won it, or the table of its last round
        self.dark_end = -99.0               # when the lights go on again
        self.about = None                   # the computer player under the mouse: (what it is like, x, y)
        self.my_turn = False
        self.turn_at = 0.0
        self.ticked = 0                     # the last second of my turn that was heard
        self.wild = None                    # wild card waiting for its colour
        self.jump = False                   # and whether I play it although it is not my turn
        self.hint = 0.0                     # until when I am told how to play out of turn
        self.left_one = None                # the player on my left
        self.hover, self.emo, self.bub = {}, {}, {}
        self.flights, self.notes, self.peeked = [], [], None          # notes: [text, since when, where it is now]
        self.state_at = 0.0
        self.public_ip, self.copied = None, 0.0

    # ------------------------------------------------------------ basics
    def save(self):
        self.set.update({self.look_of: self.look, "night": self.night, **{k: f.text for k, f in self.fields.items()}})
        try:
            write_json(SETTINGS, self.set)
        except OSError:
            pass

    def send(self, t, **kw):
        if self.net:
            self.net.send(dict(kw, t=t))

    def P(self, x, y):
        return self.ox + x * self.k, self.oy + y * self.k

    def put(self, pair, x, y, angle=0):
        self.screen.draw(pair[self.pen.frame % len(pair)], *self.P(x, y), angle)

    def text(self, t, x, y, size=26, colour="ink", tilt=0.0, align="left"):
        pair = self.pen.text(t, size, colour, tilt)
        w = pair[0].w / self.k
        self.put(pair, x + (w / 2 if align == "left" else -w / 2 if align == "right" else 0), y)
        return w

    def inside(self, x, y, w, h, pos=None):
        mx, my = pos or self.mouse
        return x <= mx < x + w and y <= my < y + h

    def hit(self, x, y, w, h):
        """Was this rectangle clicked? Uses the click up, so nothing below gets it."""
        if self.click and self.inside(x, y, w, h, self.click):
            self.click = None
            return True
        return False

    def button(self, label, x, y, w, h, bg="card", fg="ink", size=26, on=True, tilt=0.0):
        over = on and self.inside(x, y, w, h)
        self.put(self.pen.panel(w + 8, h + 8, "hi" if over else bg, "ink" if on else "rule"), x + w / 2, y + h / 2, tilt)
        self.text(label, x + w / 2, y + h / 2, size, ("onhi" if over else fg) if on else "rule", tilt, "centre")
        return on and self.hit(x, y, w, h)

    def face(self, look, emote, x, y, zoom=1.0, eyes=(0, 0)):
        pair, pupils = self.pen.face(look, emote, zoom)
        self.put(pair, x, y - 21 * zoom)
        for ex, ey in pupils:
            self.put(self.pen.pupil(zoom), x + (ex + eyes[0] * 4) * zoom, y + (ey + eyes[1] * 4) * zoom)

    # ------------------------------------------------------------ main loop
    def run(self):
        while self.running:
            self.step(self.screen.events())
            self.screen.show()
        self.leave()
        self.save()
        self.sounds.close()
        self.screen.close()
        if self.closing:
            self.closing.join(4)                # give the router time to close the port

    def step(self, events):
        before, self.now = self.now, time.monotonic()
        self.passed = min(.1, self.now - before)
        w, h = self.screen.size()
        self.k = max(.3, min(w / W, h / H))
        self.ox, self.oy = (w - W * self.k) / 2, (h - H * self.k) / 2
        self.pen.setup(self.k, self.night)
        self.pen.frame = int(self.now / WOBBLE) % 2
        self.click, self.released = None, False
        unscale = lambda x, y: ((x - self.ox) / self.k, (y - self.oy) / self.k)
        for e in events:
            if e[0] in ("down", "up") and self.talk:
                self.talk.clicked()                           # so that nobody hears it
            if e[0] == "quit":
                self.running = False
            elif e[0] == "lost":
                self.pen.forget()
            elif e[0] == "move":
                self.mouse = unscale(*e[1:])
            elif e[0] == "down":
                self.mouse = unscale(*e[2:])
                if e[1] == 1:
                    self.click = self.mouse
            elif e[0] == "up":
                self.mouse = unscale(*e[2:])
                self.released = self.released or e[1] == 1
            elif e[0] == "key":
                self.key(e[1])
            elif e[0] == "text":
                self.typed(e[1])
        if self.net:
            self.receive()
        elif self.retry:
            self.try_again()
        self.screen.draw(self.pen.background((w, h), self.ox, self.oy, bool(self.st))[self.pen.frame], w / 2, h / 2)
        if self.st:
            self.table()
        else:
            self.menu()

    def key(self, k):
        if k == "f11":
            self.screen.fullscreen()
        elif k == "f6":
            self.hush()
        elif k in ("f4", "f5", "f7"):
            if self.talk:
                self.talk.key("clicks" if k == "f7" else k)
        elif self.st:
            if k == "escape":
                self.mode = self.wild = self.drag = None
        elif self.focus:
            f = self.fields[self.focus]
            if k == "backspace":
                f.text = f.text[:-1]
            elif k == "tab":
                self.focus = "address" if self.focus == "name" else "name"
            elif k == "paste":
                self.typed(self.screen.clipboard().strip())
            elif k in ("enter", "escape"):
                self.focus = None

    def typed(self, text):
        if self.st:
            for ch in text:
                if ch in "123456789":
                    self.send("emote", e=EMOTES[int(ch) - 1])
        elif self.focus:
            f = self.fields[self.focus]
            text = "".join(c for c in text if c.isprintable())
            f.text = (f.text + text)[:f.limit]

    # ------------------------------------------------------------ menu
    def field(self, name, label, x, y, w):
        f, on = self.fields[name], self.focus == name
        self.text(label, x + 4, y - 20, 26)
        self.put(self.pen.panel(w + 8, 62, "card", "redink" if on else "ink"), x + w / 2, y + 27)
        shown = f.text
        while self.pen.width(shown, 30) > w - 40:
            shown = shown[1:]
        tw = self.text(shown, x + 16, y + 27, 30) if shown else 0
        if on and int(self.now * 2) % 2:
            self.text("|", x + 17 + tw, y + 26, 30, "redink")
        if self.hit(x, y, w, 54):
            self.focus = name
        elif self.click and on and not self.inside(x, y, w, 54, self.click):
            self.focus = None

    def menu(self):
        self.text("Cluno", 390, 130, 170, "ink", -4)
        self.text("an endless deck of cards and very few morals", 392, 246, 31, "redink")
        for i, c in enumerate([{"c": "red", "v": "3"}, {"c": "gold", "v": "0"}, {"c": "blue", "v": "+5"}, {"c": "wild", "v": "?"}]):
            self.put(self.pen.card(c), 1092 + i * 78, 150 + abs(i - 1.5) * 10, (i - 1.5) * 9)
        self.face(self.look, None, 165, 232, 2.1, self.eyes_to(165, 232, *self.mouse))
        for i, (name, n) in enumerate(PARTS):
            y = 352 + i * 44
            self.text(name, 165, y + 19, 25, align="centre")
            for x, sign, step in ((40, "<", -1), (252, ">", 1)):
                if self.button(sign, x, y, 38, 38, size=24):
                    self.look = [(v + step) % n if j == i else v for j, v in enumerate(self.look)]
        if self.button("surprise me", 85, 758, 160, 44, "pink", size=25):
            self.look = random_look()
        self.field("name", "Your name", 392, 340, 300)
        self.put(self.pen.panel(478, 330, "card"), 625, 615)
        self.text("Host a game", 416, 490, 40)
        for i, t in enumerate(("Friends only need your address.", "You see it at the table, and it is", "the same for all games.")):
            self.text(t, 416, 534 + i * 32, 25)
        if self.button("Host", 416, 684, 420, 64, "pink", size=36):
            self.host()
        self.put(self.pen.panel(528, 330, "card"), 1140, 615)
        self.text("Join a game", 904, 490, 40)
        self.text("Ask the host for their address.", 904, 530, 25)
        self.field("address", "Address (like 85.12.34.56)", 904, 590, 470)
        self.nearby()
        if self.net or self.retry:
            self.button("Knocking...", 904, 684, 470, 64, size=36, on=False)
        elif self.button("Join", 904, 684, 470, 64, "blue", size=36):
            self.join()
        if self.note:
            for i, t in enumerate(self.pen.wrap(self.note, 28, 980)):
                self.text(t, 392, 812 + i * 32, 28, "redink")
        self.theme_button(62, 822)
        self.sound_button(232, 822)

    def nearby(self):
        """Tables found in this network: one click and you are in."""
        if not self.finder:
            self.finder = net.Finder("cluno")
            self.harder_at = -99
        games = self.finder.found()[:4]
        self.put(self.pen.panel(528, 170, "card"), 1140, 354)
        self.text("Tables on your network", 904, 298, 30)
        if not games:
            busy = self.now - self.harder_at < 6
            self.text("looking" + "." * (1 + int(self.now * 2) % 3), 904, 336, 24, "redink")
            self.text("Somebody has to press Host first.", 904, 366, 22)
            if self.button("asking everybody..." if busy else "search harder", 904, 384, 220, 44, size=24, on=not busy):
                self.harder_at = self.now
                self.finder.search_harder()
        wide = len(games) < 3
        for i, (host, game) in enumerate(games):
            port, name, n = game["port"], game["name"], game["players"]
            x, y, w = (904, 322 + i * 56, 470) if wide else (904 + i % 2 * 240, 322 + i // 2 * 56, 230)
            label = "%s's table (%d)" % (name, n) if wide else "%s (%d)" % (name, n)
            if game["version"] != str(VERSION):
                self.button(label + (": other version" if wide else " old"), x, y, w, 48, size=25 if wide else 22, on=False)
            elif self.button(label, x, y, w, 48, "green", size=28 if wide else 24, on=not self.net):
                self.connect(host, port)

    def theme_button(self, x, y, w=160, size=24):
        if self.button("day mode" if self.night else "night mode", x, y, w, 46, size=size):
            self.night = not self.night

    def hush(self):
        self.sounds.on = self.set["sounds"] = not self.sounds.on
        self.sounds.play("card")
        self.save()

    def sound_button(self, x, y):
        """A loudspeaker, with waves or crossed out."""
        on, over = self.sounds.on, self.inside(x, y, 46, 46)
        ink = "onhi" if over else "ink"
        more = [curve((3 + 6 * i, -5 - 4 * i), (6 + 7 * i, 0), (3 + 6 * i, 5 + 4 * i)) for i in range(2)] if on else [line((4, -6), (14, 6)), line((14, -6), (4, 6))]
        pressed = self.button("", x, y, 46, 46)
        self.put(self.pen.shape("speaker%d%d" % (on, over), 46, 46, [(line((-15, -5), (-9, -5), (-1, -12), (-1, 12), (-9, 5), (-15, 5), (-15, -5)), 0, ink, True)] + [(q, 3, ink, False) for q in more]), x + 23, y + 23)
        if over:
            self.tip("sounds %s  F6" % ("on" if on else "off"), x + 23, y + 74 if y < 400 else y - 26)
        if pressed:
            self.hush()

    def hello(self, **kw):
        return dict({"t": "hello", "ver": VERSION, "name": self.fields["name"].text or "Player", "look": self.look, "card": profile.card("cluno")}, **kw)

    def host(self):
        self.retry = None
        if self.net:
            self.leave()
        key = secrets.token_urlsafe(16)
        self.server = Server(host_key=key, announce=True, settings={k: self.set[k] for k in USUAL if k in self.set})
        err = self.server.start_thread()
        if err:
            self.note, self.server = err, None
            return
        self.note = ""
        self.net = Client("127.0.0.1", self.server.port, self.hello(host=key))
        self.router = net.Router(self.server.port)
        self.router.start()
        self.save()

    def join(self):
        try:
            host, port = net.split(self.fields["address"].text)
        except ValueError:
            self.note = "Write the address like 85.12.34.56."
            return
        self.connect(host, port)

    def connect(self, host, port):
        self.note = ""
        where = "%s:%d" % (host, port)
        seats = self.set.get("seats") if isinstance(self.set.get("seats"), dict) else {}
        self.net = Client(host, port, self.hello(token=str(seats.get(where, ""))))
        self.token_key = where
        self.table_at = host, port
        self.save()

    def try_again(self):
        """The connection was lost: go back to my seat without asking."""
        where, when, end = self.retry
        if self.now > end:
            self.retry, self.note = None, "Connection lost. Press Join to take your seat again."
        elif self.now > when:
            self.retry[1] = self.now + 2
            note = self.note
            self.connect(*where)
            self.note = note

    def leave(self, note=""):
        if self.net:
            self.net.close()
        if self.server:
            self.server.stop()
        if self.router:
            self.closing = self.router.close_later()
        if self.finder:
            self.finder.stop()
        self.net = self.server = self.router = self.finder = self.retry = None
        self.quiet()
        self.clear_table()
        self.note = note

    def quiet(self):
        if self.talk:
            self.talk.close()
            self.talk = None

    # ------------------------------------------------------------ messages from the host
    def receive(self):
        for m in self.net.poll():
            t = m.get("t")
            if t == "welcome":
                self.retry, self.note = None, ""
                if self.finder:
                    self.finder.stop()
                    self.finder = None
                if self.token_key:
                    self.set["seats"] = {self.token_key: m["token"]}      # lets me take my seat back
                    self.save()
            elif t == "bye":
                self.retry = None
                self.leave(m.get("text", ""))
                return
            elif t == "state":
                old, self.st = self.st, m
                self.state_at = self.now
                if m["phase"] == "touch" and not (old and old["phase"] == "touch"):
                    self.touched, self.touch_at = set(m["touched"]), self.now
                    self.sounds.play("joker", wait=.25)                       # when the card is there
                if m["phase"] in PLAYING:
                    self.choosing, self.honours = False, True
                if m["dark"]:
                    if self.dark_end <= self.now:
                        self.sounds.play("dark", wait=max(0, m["dark"] - DARK_TIME))
                        self.sounds.play("light", wait=m["dark"])
                    self.dark_end = self.now + m["dark"]
                elif self.dark_end > self.now + .2:
                    self.dark_end = self.now
                self.seats = {p["id"]: p for p in m["players"]}
                if not any(p["id"] != m["you"] and not p["bot"] and not p["away"] for p in m["players"]):
                    self.quiet()                      # nobody to talk to: the microphone stays closed
                elif not self.talk:
                    line = self.net
                    self.talk = voice.Voice(lambda text: line.send({"t": "voice", "v": text}), mouse=True)
                if not old or old["cur"] != m["cur"]:
                    self.hover.pop(m["cur"], None)
                    self.sent_hover = None
                mine = m["phase"] == "play" and m["cur"] == m["you"]
                if m["phase"] != "play" or not mine and not self.jump or all(c["id"] != self.wild for c in m["hand"]):
                    self.wild = None
                if mine and not self.my_turn:
                    self.turn_at, self.ticked = self.now, 0
                    self.sounds.play("turn", wait=.45)                        # after the card that came before
                self.my_turn = mine
                if not m["accuse"] and self.mode == "accuse":
                    self.mode = None
            elif t == "voice":
                if self.talk:
                    self.talk.hear(m["p"], m["v"])
            elif t == "match":
                try:
                    profile.keep(profile.clean_match(m["match"]), [profile.clean(c) for c in m["cards"]])
                except profile.WRONG:
                    pass
            elif t == "peeked":
                self.peeked = (m["seat"], m["card"], self.now + 1.6)
            elif t == "fx" and self.st:
                self.effect(m)
        if self.net and not self.net.alive:
            error, playing, retry = self.net.error or "Connection lost.", self.st and not self.server, self.retry
            if playing:
                retry = [self.table_at, self.now + 1, self.now + RETRY_TIME]
                error += " Trying to get back to your seat..."
            elif retry:
                error = self.note
            elif error.startswith("Can't reach") and not net.is_public(self.table_at[0]):
                error += " On the host's computer, Windows must let Cluno through its firewall, on private and public networks."
            self.leave(error)
            self.retry = retry

    def name(self, pid):
        if pid == self.st["you"]:
            return "You"
        return self.seats[pid]["name"] if pid in self.seats else "Someone"

    def say(self, text):
        self.notes.insert(0, [text, self.now, None])

    @staticmethod
    def plus(n):
        return "+%d" % n if n else "Full hand: no punishment"

    def bubble(self, pid, text, seconds=1.8):
        self.bub[pid] = (text, self.now + seconds)

    def effect(self, m):
        k, p = m["k"], m.get("p")
        if k == "hover":
            self.hover[p] = m["i"]
        elif k == "peek":
            self.peeks = [q for q in self.peeks if q[0] != p] + [(p, m["at"], self.now + PEEK_TIME)]
        elif k == "emote":
            self.emo[p] = (m["e"], self.now + EMOTE_TIME)
        elif k == "say":
            self.bubble(p, m["text"], 3)
            self.sounds.play("cluno", wait=.3)
        elif k == "touch":
            self.touched.add(p)
            if p != self.st["you"]:
                self.sounds.play("touch", QUIETER)
        elif k == "slow":
            names = " and ".join(self.name(q) for q in m["who"])
            you = m["who"] == [self.st["you"]]
            self.say("%s did not touch the J. %s" % (names, self.plus(m["n"])) if len(m["who"]) > 1 else
                     "%s %s the last to touch the J%s. %s" % (names, "were" if you else "was", " (%.1f s)" % m["s"] if m["s"] else "", self.plus(m["n"])))
        elif k == "log":
            self.say(m["text"])
        elif k == "play":
            self.hover.pop(p, None)
            self.flights.append((p, None, self.now, self.st["pile"][-1]))
            self.sounds.play("card", 1 if p == self.st["you"] else QUIETER, .2)            # when it lands
        elif k == "draw":
            self.bubble(p, "+%d" % m["n"])
            for i in range(min(m["n"], 5)):
                self.flights.append((None, p, self.now + i * .07, None))
                self.sounds.play("take", (1 if p == self.st["you"] else QUIETER) * .88 ** i, i * .07)
        elif k == "accuse":
            by, who = m["by"], m["who"]
            whom = "you" if who == self.st["you"] else self.name(who)
            self.sounds.play("caught" if m["ok"] else "innocent")
            if m.get("immune"):
                self.say("%s caught %s: %s. %s is immune, and smiles." % (self.name(by), whom, m["what"], self.name(who)))
                self.emo[who], self.emo[by] = ("teeth", self.now + 2.6), ("rage", self.now + 2.6)
            elif m["ok"]:
                self.say("%s caught %s: %s. %s" % (self.name(by), whom, m["what"], self.plus(m["n"])))
                self.emo[who], self.emo[by] = ("shock", self.now + 1.8), ("cool", self.now + 1.8)
            else:
                self.say("%s accused %s: innocent! %s" % (self.name(by), whom, self.plus(m["n"]) + (" for %s" % ("you" if by == self.st["you"] else self.name(by)) if m["n"] else "")))
                self.emo[who], self.emo[by] = ("rage", self.now + 1.8), ("cry", self.now + 1.8)
            self.bubble(by, "Cheater!")
        elif k == "late":
            self.say("%s also saw it, but a bit late." % self.name(m["by"]))
        elif k == "win":
            self.say(("You won the round!" if p == self.st["you"] else "%s won the round!" % self.name(p)))
            self.emo[p] = ("cool", self.now + 5)
            self.sounds.play("win", wait=.5)

    # ------------------------------------------------------------ geometry
    def others(self):
        """Everyone but me, clockwise from my left, with their angle around the table."""
        ps = self.st["players"]
        i = next(i for i, p in enumerate(ps) if p["id"] == self.st["you"])
        rest = ps[i + 1:] + ps[:i]
        m = len(rest)
        gap = max(45.0, 360.0 / (m + 1))
        return [(p, 90 + gap + (j * (360 - 2 * gap) / (m - 1) if m > 1 else 0)) for j, p in enumerate(rest)]

    @staticmethod
    def at(angle, r):
        a = math.radians(angle)
        return CX + r * math.cos(a), CY + r * math.sin(a)

    @staticmethod
    def eyes_to(x, y, tx, ty):
        d = math.hypot(tx - x, ty - y) or 1
        return ((tx - x) / d, (ty - y) / d) if d > 12 else (0, 0)

    def where(self, pid):
        """Rough place of a player's cards, for flying cards."""
        if pid is None:
            return CX - 58, CY
        if pid == self.st["you"]:
            return CX, 740
        for p, a in self.others():
            if p["id"] == pid:
                return self.at(a, 212)
        return CX, CY

    # ------------------------------------------------------------ the table
    def table(self):
        st, me = self.st, self.st["you"]
        play = st["phase"] == "play"
        self.owe = self.seats[me]["owe"] if st["phase"] in PLAYING else 0
        mine = play and st["cur"] == me and not self.owe
        self.room = max(0, st["most"] - len(st["hand"])) if st["most"] else 10 ** 6
        self.need = min(self.owe - st["took"], self.room) if self.owe else 0        # with a full hand there is nothing to take
        others = self.others()
        zoom = 1.0
        asking, choosing, click = self.wild is not None, self.choosing, self.click
        if asking or choosing:
            self.click = None                          # the question on top goes first
        self.peeks = [q for q in self.peeks if q[2] > self.now]
        if st["phase"] == "over":
            pos = self.results()
            self.my_corner(pos)
            self.speakers(pos, .6)
            self.panel_right(False)
            if self.st:
                self.my_hand(False)
                self.bubbles(pos, .6)
                self.friends()
                self.match_settings(click if choosing else None)
            return
        self.arrows()
        self.piles(mine)
        self.near, self.left_one = -1, others[0][0]["id"] if others else None
        for p, a in others:                            # which neighbour is under the mouse?
            if (p is others[0][0] or p is others[-1][0]) and play and st["cheating"]:
                r = math.hypot(self.mouse[0] - CX, self.mouse[1] - CY)
                ang = math.degrees(math.atan2(self.mouse[1] - CY, self.mouse[0] - CX))
                if 150 < r < 375 and abs((ang - a + 180) % 360 - 180) < max(17, 7 + 9 * zoom) and self.hand_index() < 0 and not self.drag:
                    self.near = p["id"]
        pos = {}
        for p, a in others:
            x, y = self.at(a, 335)
            y += 14 if abs(a - 270) < 12 else 0
            if isinstance(p["look"], str):                 # a tall hat needs room at the top of the window
                y = max(y, 6 - CAST[p["look"]]["skin"]["top"] * zoom)
            pos[p["id"]] = (x, y)
        pos[me] = (88, 632)
        for p, a in sorted(others, key=lambda q: q[0]["id"] == self.near):
            self.seat(p, a, zoom, pos, len(others))
        self.fly()
        self.my_corner(pos)
        self.speakers(pos, zoom)
        self.panel_right(mine)
        if not self.st:                                # I just left
            return
        self.debts(others, zoom)
        dark = self.darkness()
        if dark:
            self.lights_out(dark)
        else:
            self.banner(mine)
        self.my_hand(mine)
        if dark < 1:
            self.the_j(others)
            self.bubbles(pos, zoom)
        self.peek_card(others)
        if st["phase"] == "lobby":
            self.waiting()
            self.friends()
            self.what_they_are_like()
            self.match_settings(click if choosing else None)
        if asking and self.wild is not None:
            self.click = click
            self.ask_colour()
        self.tell_others()

    def darkness(self):
        """0: the lights are on, 1: they are off. In between for the moment that they need."""
        left = self.dark_end - self.now
        return max(0.0, min(1.0, (DARK_TIME - left) / .1, 1 + left / .3)) if left < DARK_TIME else 0.0

    def lights_out(self, dark):
        """Nothing at all, not even eyes. Only my own cards, which are drawn later."""
        self.screen.shade((8, 10, 20), dark)
        if dark == 1:
            self.text("Lights out!", CX, CY, 62, "hi", -3, "centre")

    def what_they_are_like(self):
        if self.about and not self.choosing:
            text, x, y = self.about
            w = self.pen.width(text, 24) / 2 + 30
            self.tip(text, min(max(x, w), W - w), y)
        self.about = None

    def arrows(self):
        d = self.st["dir"]
        q = []
        for a in (45, 135, 225, 315):
            a0, a1 = math.radians(a - 26 * d), math.radians(a + 26 * d)
            x, y, t = 138 * math.cos(a1), 138 * math.sin(a1), a1 + d * math.pi / 2
            q += [(oval(0, 0, 138, None, a0, a1), 4, "redink", False),
                  (line((x - 17 * math.cos(t - .6), y - 17 * math.sin(t - .6)), (x, y), (x - 17 * math.cos(t + .6), y - 17 * math.sin(t + .6))), 4, "redink", False)]
        self.put(self.pen.shape("arrows%d" % d, 310, 310, q), CX, CY)

    def piles(self, mine):
        st = self.st
        if not st["pile"]:
            return
        can = mine and not st["drawn"] and self.room or self.need             # draw one, or take those you owe
        for i in range(2):
            self.put(self.pen.back(i, can and self.inside(618, 333, 88, 116) and i == 1, 1.9), 660 + i * 4, 392 - i * 4, -5 + i * 7)
        pile = st["pile"]
        if any(f[0] is not None and self.now - f[2] < .28 for f in self.flights) and len(pile) > 1:
            pile = pile[:-1]
        if pile[-1]["c"] == "wild" and st["phase"] in PLAYING:
            col = pile[-1]["col"]
            self.put(self.pen.panel(176, 40, col), CX + 30, 492)
            self.text("wild, now %s" % {"gold": "yellow"}.get(col, col), CX + 30, 492, 23, align="centre")
        for i, c in enumerate(pile):
            j = len(pile) - 1 - i
            self.put(self.pen.card(c, .74), JX + (0, 13, 24)[j], JY - (0, 9, 16)[j], 6 + (c["id"] * 37 % 11 - 5) * bool(j) + j * 7)
        if can and self.hit(618, 333, 88, 116):
            self.send("take" if self.owe else "draw")

    def seat(self, p, a, zoom, pos, count):
        st, pid = self.st, p["id"]
        turn, near = st["cur"] == pid and st["phase"] == "play", self.near == pid
        n = p["n"]
        shown = min(n, 26 if near else 8)
        size = max(zoom, .95) * 1.2 if near else zoom
        spread = min(6.8, 48 / max(1, shown)) if near else min(5.2 * zoom, max(.4, (270 / max(6, count - 1) * 3.7 * .86 - 38 * zoom) / 3.7 / max(1, shown - 1)))
        lift = self.hover.get(pid, -1) if turn else -1
        if lift >= shown:
            lift %= shown or 1
        over = -1
        radius = 200 if near else 212 + (1 - zoom) * 18
        if near and self.mode != "accuse":
            ang = (math.degrees(math.atan2(self.mouse[1] - CY, self.mouse[0] - CX)) - a + 180) % 360 - 180
            r = math.hypot(self.mouse[0] - CX, self.mouse[1] - CY)
            if 158 < r < 246 and shown and abs(ang) < spread * shown / 2 + 5:
                over = shown - 1 if pid == self.left_one else 0     # only the card at my end of their hand, see Game.peek
        for i in sorted(range(shown), key=lambda i: i == over):     # the one to peek at is on top
            ang = a - (i - (shown - 1) / 2) * spread                # their first card is on their left, as they face the table
            r = radius - (38 * zoom if i == lift else 14 if i == over else 0)
            x, y = self.at(ang, r)
            self.put(self.pen.back(i, i == lift or i == over, size), x, y, ang + 90)
        if over >= 0 and self.click:
            self.click = None
            self.send("peek", seat=pid)
        x, y = pos[pid]
        emo = self.emo.get(pid)
        eyes = self.eyes(pid, pos)
        if self.mode == "accuse":
            self.put(self.pen.shape("ring", 110, 110, [(oval(0, 0, 47), 4, "redink", False)], zoom), x, y)
        mood = emo[0] if emo and emo[1] > self.now else "rage" if self.angry(p) else None
        self.face(p["look"], mood if not eyes else None, x, y, zoom, eyes or (0, 0))
        hot = math.hypot(self.mouse[0] - x, self.mouse[1] - y) < 40 * zoom
        if hot and st["phase"] == "lobby" and isinstance(p["look"], str):
            self.about = CAST[p["look"]]["about"], x, y + 36 * zoom + 62
        label = p["name"] + (" (away)" if p["away"] else "") + (" %d" % n if st["phase"] != "lobby" else "")
        size = 31
        if count > 6:                                         # long names next to each other
            size = min(size, size * (2105 / (count + 1) - 20) / self.pen.width(label, size))
        half = round(self.pen.text(label, size, "ink")[0].w / self.k / 12) * 6 + 12
        lx, ly = self.beside(x, y + 36 * zoom + size * .55, half, size / 2 + 4)
        colour = "redink" if self.mode == "accuse" and hot else "onhi" if turn else "ink"
        self.put(self.pen.panel(half * 2, size + 8, "hi" if turn else "paper", None), lx, ly)
        self.text(label, lx, ly, size, colour, align="centre")
        if self.mode == "accuse" and hot and self.click:
            self.click, self.mode = None, None
            self.send("accuse", seat=pid)

    def angry(self, p):
        """Some lose their temper when they have more cards than anybody else, see cast.py. Everybody can count cards."""
        return isinstance(p["look"], str) and CAST[p["look"]]["play"]["temper"] and self.st["phase"] not in ("lobby", "over") and all(p["n"] > q["n"] for q in self.st["players"] if q is not p)

    def beside(self, x, y, half, high):
        """The middle of a name tag: as far off the cards as it can while still below the face, and never on the buttons or the notes."""
        playing = self.st["phase"] != "lobby"
        near = max(0, abs(y - CY) - high)                        # how far its nearest edge is above or below the middle
        if playing and abs(x - CX) > 40 and near < 258:
            far = max(abs(x - CX), math.sqrt(258 ** 2 - near ** 2) + half)
            x += math.copysign(min(50, far - abs(x - CX)), x - CX)
        left = 262 if playing and not 464 < y + high < 600 else 314
        return max(left + half, min(1140 - half, x)), y

    def eyes(self, pid, pos):
        """Somebody who peeks looks at their victim. That is all that the others can see of it."""
        at = {**pos, self.st["you"]: (CX, 740)}                  # I sit at the bottom of the table
        victim = next((q[1] for q in self.peeks if q[0] == pid), None)
        return self.eyes_to(*at[pid], *at[victim]) if victim in at else None

    def fly(self):
        self.flights = [f for f in self.flights if self.now - f[2] < .3]
        for src, dst, t0, card in self.flights:
            t = (self.now - t0) / .28
            if not 0 <= t <= 1:
                continue
            t = t * t * (3 - 2 * t)
            (x0, y0), (x1, y1) = self.where(src), (784, 390) if card else self.where(dst)
            pair = self.pen.card(card, .74) if card else self.pen.back(0, False, 1.2)
            self.put(pair, x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)

    # ------------------------------------------------------------ my things
    def my_corner(self, pos):
        st, me = self.st, self.st["you"]
        self.text("Cluno", 48, 66, 88, "ink", -4)
        if st["phase"] == "play":
            left = st["left"] - (self.now - self.state_at)
            answer = st["attack"] and st["open"] and st["cur"] == me
            if self.mode == "accuse":
                msg = "Who is cheating? Click them."
            elif answer:
                msg = "Answer with a + of the same colour or number, or " + ("take %d from the deck." % self.need if self.need else "go on: your hand is full.")
            elif self.owe:
                msg = "Click the deck to take your cards: %d of %d." % (st["took"], st["took"] + self.need) if self.need else "Your hand is full, you take no more."
            elif st["cur"] == me:
                card = "any card" if st["cheating"] else "a card that matches"
                msg = "Play a card, or pass." if st["drawn"] else "Play %s, or draw." % card if self.room else "Your hand is full. Play %s, or pass." % card
            elif st["attack"]:
                msg = "%s must answer or take %d." % (self.name(st["cur"]), st["attack"]) + " Count!" * st["cheating"]
            else:
                msg = "%s is choosing..." % self.name(st["cur"])
            if left < 15:
                msg += " %d s" % max(0, left)
            second = math.ceil(left)
            if st["cur"] == me and second != self.ticked and 0 < second <= min(10, st["time"] // 2):
                self.ticked = second
                self.sounds.play("tick")
        elif st["phase"] == "touch":
            msg = "Waiting for the others to touch the J." if me in self.touched else "Touch the J! The last one takes %d." % SLOW
        elif st["phase"] == "verdict":
            left = max(0, st["left"] - (self.now - self.state_at))
            msg = ("That was your last card. Look innocent... %d" if st["winner"] == me else
                   self.name(st["winner"]) + " has no cards left! Did they cheat? Accuse now: %d") % (left + 1)
        else:
            msg = ""
        for i, t in enumerate(self.pen.wrap(msg, 27, 262)):
            self.text(t, 52, 146 + i * 31, 27, "redink")
        p = self.seats[me]
        emo = self.emo.get(me)
        x, y = pos[me]
        eyes = self.eyes(me, pos)
        self.face(p["look"], emo[0] if emo and emo[1] > self.now and not eyes else None, x, y, 1.15, eyes or (0, 0))
        self.text(p["name"], 146, 616, 28)
        self.fit("%d cards, %s" % (p["n"], "%d points" % p["points"] if st["match"]["goal"] else "%d won" % p["wins"]), 146, 648, 24, 176)
        for i, e in enumerate(EMOTES):
            ex, ey = 78 + (i % 3) * 86, 726 + (i // 3) * 68
            over = self.inside(ex - 42, ey - 40, 84, 66)
            self.face(p["look"], e, ex, ey, .62 if over else .52)
            if self.hit(ex - 42, ey - 40, 84, 66):
                self.send("emote", e=e)

    def speakers(self, pos, zoom):
        """Waves next to everybody who is talking, and the two switches."""
        if not self.talk:
            return
        waves = [(curve((10 + 9 * i, -7 - 5 * i), (14 + 10 * i, 0), (10 + 9 * i, 7 + 5 * i)), 3.6, "redink", False) for i in range(3)]
        for who in self.talk.talking():
            pid = self.st["you"] if who == voice.ME else who
            if pid in pos:
                size = 1 if pid == self.st["you"] else zoom
                side = -1 if pos[pid][0] > CX + 40 or self.st["phase"] == "over" and pid != self.st["you"] else 1    # towards the table, or away from the names in the results
                shape = [([(x * side, y) for x, y in q], *rest) for q, *rest in waves]
                x, y = (pos[pid][0] + 42, pos[pid][1] - 56) if pid == self.st["you"] else (pos[pid][0] + side * 38 * size, pos[pid][1] + 4)
                self.put(self.pen.shape("waves%d" % side, 100, 60, shape, size), x, y)
        mic, sound = self.talk.mic, self.talk.sound
        if self.button({"on": "mic on  F4", "off": "mic off  F4", "none": "no mic found"}[mic], 46, 454, 122, 42, "green" if mic == "on" else "pink", size=21):
            self.talk.key("f4")
        if self.button("voices %s  F5" % ("on" if sound else "off"), 178, 454, 130, 42, "green" if sound else "pink", size=21):
            self.talk.key("f5")
        if self.button("my mouse clicks: %s  F7" % ("silent" if self.talk.clicks else "heard"), 46, 500, 262, 42, "green" if self.talk.clicks else "pink", size=21):
            self.talk.key("clicks")

    def remarks(self):
        """What has just happened, a yellow note for each thing. The newest is on top, and after a while they fade away."""
        y = 100
        for note in self.notes:
            lines = self.pen.wrap(note[0], 24, 222)
            h, age = 26 + len(lines) * 27, self.now - note[1]
            if y + h > 590 and age < NOTE_TIME:                       # no room: those at the bottom go now
                note[1], age = self.now - NOTE_TIME, NOTE_TIME
            note[2] = y - 24 if note[2] is None else note[2] + (y - note[2]) * (1 - math.exp(-13 * self.passed))
            self.screen.alpha = min(1, age / .15, 1 - (age - NOTE_TIME) / FADE)
            self.put(self.pen.panel(262, h, "hi", None), 1274, note[2] + h / 2)
            for i, t in enumerate(lines):
                self.text(t, 1161, note[2] + 27 + i * 27, 24, "onhi")
            y += h + 10
        self.screen.alpha = 1.0
        self.notes = [q for q in self.notes if self.now - q[1] < NOTE_TIME + FADE]

    def panel_right(self, mine):
        st, x, w = self.st, 1186, 214
        self.remarks()
        self.theme_button(1282, 34, 118, 22)
        self.sound_button(1228, 34)
        if self.button("leave", 1140, 34, 80, 46, size=24):
            self.leave()
            return
        if st["phase"] not in PLAYING:
            return
        if mine and (st["drawn"] or not self.room) and self.button("Pass", x, 684, w, 60, "blue", size=32):
            self.send("pass")
        elif self.owe and not self.need:
            if self.button("Go on", x, 684, w, 60, "green", size=32):
                self.send("takeall")
        elif self.owe:
            if self.button("Take all %d" % self.need if not st["took"] else "Take the other %d" % self.need, x, 610 if st["cheating"] else 684, w, 60, "green", size=32 if not st["took"] else 27):
                self.send("takeall")
            if st["cheating"] and self.inside(x, 684, w, 60):
                self.tip("not all of them: this is cheating", 1270, 584)
            if st["cheating"] and self.button("That's all!", x, 684, w, 60, "blue", size=32):
                self.send("stop")
        if st["cheating"] and self.button("never mind" if self.mode == "accuse" else "Cheater!", x, 764, w, 90, "card", "redink", size=44, on=st["accuse"]):
            if st["phase"] == "verdict":
                self.send("accuse", seat=st["winner"])
            else:
                self.mode = None if self.mode == "accuse" else "accuse"

    def layout(self):
        n = len(self.st["hand"])
        gap = min(84.0, 520 / (n - 1)) if n > 1 else 0
        k = min(1.0, 6 / max(1, n - 1))
        return n, gap, k

    def hand_index(self):
        """Card under the mouse. The visible strip counts, so lifting never flickers."""
        n, gap, k = self.layout()
        mx, my = self.mouse
        if my < 700 or not n:
            if not (0 <= self.sel < n and my > 640 and abs(mx - (CX + (self.sel - (n - 1) / 2) * gap)) < 60):
                return -1
            return self.sel
        left = CX - (n - 1) / 2 * gap - 60
        if not left <= mx <= CX + (n - 1) / 2 * gap + 60:
            return -1
        return min(n - 1, int((mx - left) / gap)) if gap else 0

    def tip(self, text, x, y):
        w = self.pen.text(text, 24, "redink")[0].w / self.k
        self.put(self.pen.panel(round(w) + 32, 40, "card", "redink"), x, y)
        self.text(text, x, y, 24, "redink", align="centre")

    def debts(self, others, zoom):
        """A note next to everybody who still has to take cards."""
        if self.st["phase"] not in PLAYING:
            return
        for p, a in others:
            if p["owe"] and not 0 < self.st["most"] <= p["n"]:
                x, y = self.at(a, 270)
                self.put(self.pen.panel(110, 38, "card", "redink"), x, y)
                self.text("takes %d" % p["owe"], x, y, 23, "redink", align="centre")

    def banner(self, mine):
        """Big and impossible to miss: it is your turn, or you have to take cards."""
        touch = self.st["phase"] == "touch" and self.st["you"] not in self.touched
        text = "Touch the J!" if touch else "Your turn!" if mine else ("Take %d!" % (self.st["took"] + self.need) if self.need else "Full hand!") if self.owe else ""
        if not text or self.wild is not None or self.drag and self.drag[2]:
            return
        t = self.now - (self.touch_at if touch else self.turn_at)
        jump = 26 * abs(math.sin(t * 9)) * max(0, 1 - t / 1.4)
        self.put(self.pen.panel(420 if touch else 360, 96, "hi" if mine else "pink", width=5), CX, 614 - jump)
        self.text(text, CX, 614 - jump, 68, "onhi" if mine else "ink", align="centre")

    def the_j(self, others):
        """A J was played: everybody has to touch it. Whoever has done so leaves a hand on it."""
        st, me = self.st, self.st["you"]
        if st["phase"] != "touch" or any(f[0] is not None for f in self.flights):
            return
        mine = me in self.touched
        self.put(self.pen.card(st["pile"][-1], 1.25), JX, JY, 0 if mine else 5 * math.sin(self.now * 13))
        for p, a in others + [(self.seats[me], 90)]:
            if p["id"] in self.touched:
                self.put(self.pen.hand(p["look"]), JX + 70 * math.cos(math.radians(a)), JY + 96 * math.sin(math.radians(a)), a - 90)
        if not mine and self.hit(JX - 86, JY - 118, 172, 236):
            self.touched.add(me)
            self.sounds.play("touch")
            self.send("touch", s=round(self.now - self.touch_at, 3))

    def drop_zone(self):
        """Where a dragged card would land: "pile", "hand" (nothing happens) or "off" the table."""
        x, y = self.mouse
        if math.hypot(x - CX, y - CY) < 284:
            return "pile"
        return "hand" if abs(x - CX) < 340 and 600 < y < H else "off"

    def my_hand(self, mine):
        """Click a card, or drop it on the table, to play it. Drop it outside the table to hide it, at any time.
        Out of turn only dropping counts. If the host does not allow cheating, only what is right can be done."""
        st, hand = self.st, self.st["hand"]
        n, gap, k = self.layout()
        play = st["phase"] == "play" and self.wild is None
        answer = play and st["cur"] == st["you"] and st["attack"] and st["open"]
        held = next((i for i, c in enumerate(hand) if self.drag and c["id"] == self.drag[0]), -1) if play else -1
        if held < 0:
            self.drag = None
        elif not self.drag[2]:
            self.drag[2] = math.dist(self.mouse, self.drag[1]) > 14
        moving = held >= 0 and self.drag[2]
        self.sel = held if held >= 0 else self.hand_index() if play else -1
        order = [i for i in range(n) if i != self.sel] + ([self.sel] if self.sel >= 0 else [])
        for i in order:
            d = i - (n - 1) / 2
            x, y, angle = CX + d * gap, 771 + d * d * 3 * k * k - (50 if i == self.sel else 0), d * 4 * k
            if i == held and moving:
                x, y, angle = *self.mouse, 0
            self.put(self.pen.card(hand[i]), x, y, angle)
        if self.sel < 0:
            return
        c = hand[self.sel]
        zone = self.drop_zone() if moving else "pile"
        cheating, match = st["cheating"], is_legal(c, st["pile"][-1])
        early = play and st["cur"] != st["you"] and not self.owe
        jump = early and cheating and n > 1                      # anybody can play at any moment, but it is cheating. Not the last card
        mine = mine or answer and c["v"][0] == "+"
        can_play = jump or mine and (match or cheating)
        tip = None
        if zone == "off":
            tip = None if not cheating else "let go to hide it" if n > 1 else "not your last card"
        elif jump and self.now < self.hint and not moving:
            tip = "not your turn: drag it onto the table to cheat"
        elif jump:
            tip = "not your turn: this is cheating" if moving and zone == "pile" else None
        elif zone == "pile" and mine and not match:
            tip = "doesn't match: this is cheating" if cheating else "doesn't match"
        elif zone == "pile" and early and moving:
            tip = "your last card has to wait for your turn" if cheating else "not your turn"
        elif zone == "pile" and moving and not can_play:
            tip = "only a + can answer" if answer else "take your cards first"
        if tip:
            w = self.pen.width(tip, 24)
            self.tip(tip, *(min(max(self.mouse[0], w / 2 + 24), W - w / 2 - 24), max(30, self.mouse[1] - 112)) if moving else (CX, 536))
        if play and self.click and held < 0:
            if self.mode == "accuse":
                self.mode = None
            else:
                self.drag = [c["id"], self.click, False]
            self.click = None
        if self.released and self.drag:
            moved, self.drag = self.drag[2], None
            if zone == "off" and n > 1 and cheating:
                self.send("hide", id=c["id"])
            elif jump and not moved:                                 # a click may come a moment too late: nobody cheats by accident
                self.hint = self.now + 2.5
            elif zone == "pile" and can_play and c["c"] == "wild":
                self.wild, self.jump = c["id"], jump
            elif zone == "pile" and can_play:
                self.send("play", id=c["id"], jump=jump)

    def ask_colour(self):
        self.put(self.pen.panel(470, 190, "card"), CX, 390)
        self.text("Which colour?", CX, 332, 36, align="centre")
        for i, s in enumerate(SUITS[:4]):
            x = CX - 162 + i * 108
            big = self.inside(x - 50, 360, 100, 100)
            blob = [(line(*[(-34, y * 9 - 34) if (y % 2) else (34, y * 9 - 34) for y in range(9)]), 11, s, False), (symbol(s, 24), 4, "ink", False)]
            self.put(self.pen.shape("blob" + s, 96, 96, blob, 1.15 if big else 1), x, 416)
            if self.hit(x - 50, 360, 100, 110):
                self.send("play", id=self.wild, col=s, jump=self.jump)
                self.wild = None
                return
        if self.click:
            self.click = self.wild = None

    def bubbles(self, pos, zoom):
        for pid, (text, until) in list(self.bub.items()):
            if until < self.now or pid not in pos:
                del self.bub[pid]
                continue
            x, y = pos[pid]
            w = self.pen.text(text, 30, "redink")[0].w / self.k
            x += (60 * zoom + w / 2) * (1 if x >= CX - 40 or pid == self.st["you"] else -1)
            y -= 86 if pid == self.st["you"] else 40 * zoom
            self.put(self.pen.panel(round(w) + 34, 50, "card", "redink"), x, y)
            self.text(text, x, y, 30, "redink", align="centre")

    def peek_card(self, others):
        if not self.peeked or self.peeked[2] < self.now:
            self.peeked = None
            return
        a = next((a for p, a in others if p["id"] == self.peeked[0]), None)
        if a is not None:
            x, y = self.at(a, 150)
            self.put(self.pen.card(self.peeked[1]), x, min(y, 560), 8)

    # ------------------------------------------------------------ before and after a round
    def waiting(self):
        st, n = self.st, len(self.st["players"])
        self.put(self.pen.panel(400, 330, "card"), CX, CY)
        self.text("%d of %d seats taken" % (n, MAX_PLAYERS), CX, 262, 34, align="centre")
        if st["host"] == st["you"]:
            self.more_or_fewer(540, 290, 176)
            if self.button("Deal!" if n > 1 else "waiting for players", 540, 356, 362, 104, "pink", size=44 if n > 1 else 32, on=n > 1):
                self.send("start")
            self.settings_button(540, 484, 362)
        else:
            self.text("Waiting for the host to deal.", CX, 312, 28, align="centre")
            for i, t in enumerate(self.agreed()):
                self.text(t, CX, 344 + i * 26, 23, align="centre")
            self.without(CX, 496)

    def agreed(self):
        """The match settings in words, for those who can't change them."""
        st = self.st
        return "A hand holds %s cards." % (st["most"] or "any number of"), "A turn lasts %d seconds." % st["time"], \
            "%d points win the match." % st["points"] if st["points"] else "Every round stands alone.", "Cheating is allowed." if st["cheating"] else "Cheating is not possible."

    def more_or_fewer(self, x, y, w, size=24):
        players = self.st["players"]
        if self.button("add computer", x, y, w, 48, size=size, on=len(players) < MAX_PLAYERS):
            self.send("addbot")
        if self.button("remove one", x + w + 10, y, w, 48, size=size, on=any(p["bot"] for p in players)):
            self.send("kickbot")

    def settings_button(self, x, y, w, size=25, word=" banned"):
        n = len(self.st["banned"])
        if self.button("match settings" + (" (%d%s)" % (n, word) if n else ""), x, y, w, 48, size=size):
            self.choosing = True

    def without(self, x, y, wide=350):
        """The cards that the host has banned, for everybody to see."""
        banned = self.st["banned"]
        if banned:
            self.text("The host has banned", x, y - 42, 23, align="centre")
            for i, k in enumerate(banned):
                self.example(k, x + (i - (len(banned) - 1) / 2) * min(38, wide / len(banned)), y + 8, .28, True)

    def example(self, kind, x, y, zoom, banned):
        self.put(self.pen.card(KINDS[kind][0], zoom), x, y)
        if banned:
            self.put(self.pen.shape("cross", 124, 174, [(line((-50, -72), (50, 72)), 11, "redink", False), (line((50, -72), (-50, 72)), 11, "redink", False)], zoom), x, y)

    def match_settings(self, click):
        """Which cards appear, how many computer players there are and cards fit into a hand, how long a turn is, what wins the
        match, and whether cheating is possible. Only the host gets here, between rounds."""
        if not self.choosing or self.st["host"] != self.st["you"]:
            self.choosing = False
            return
        self.click = click
        st, top, high = self.st, 44, 744
        self.put(self.pen.panel(680, high, "card", width=4), CX, top + high / 2)
        self.text("Match settings", CX, 84, 42, align="centre")
        banned, words = st["banned"], "Click a card to ban it. The numbers always stay."
        for i, k in enumerate(KINDS):
            x, y = CX - 265 + i % 6 * 106, 206 + i // 6 * 136
            over = self.inside(x - 50, y - 66, 100, 132)
            self.example(k, x, y, .78 if over else .72, k in banned)
            if over:
                words = KINDS[k][1]
            if self.hit(x - 50, y - 66, 100, 132):
                self.choose(banned=[q for q in KINDS if (q in banned) != (q == k)])
        self.text(words, CX, 120, 25, "redink" if words[:5] != "Click" else "ink", align="centre")
        bots = sum(p["bot"] for p in st["players"])
        by = self.stepper("Computer players", str(bots), 446, bots > 0, len(st["players"]) < MAX_PLAYERS)
        if by:
            self.send("addbot" if by > 0 else "kickbot")
        for i, (name, what, steps, shown) in enumerate((
                ("Most cards in a hand", "most", (*range(LEAST, LARGEST + 1, 2), 0), lambda n: str(n or "no limit")),
                ("Seconds for a turn", "time", TURN_TIMES, str),
                ("Points that win the match", "points", TARGETS, lambda n: str(n or "one round")),
                ("Cheating", "cheating", (False, True), lambda yes: "allowed" if yes else "forbidden"))):
            at = min(range(len(steps)), key=lambda j: abs(steps[j] - st[what]))
            by = self.stepper(name, shown(st[what]), 498 + i * 52, at > 0, at < len(steps) - 1)
            if by:
                self.choose(**{what: steps[at + by]})
        if self.button("as usual", CX - 212, 708, 200, 52, size=26, on=any(st[k] != v for k, v in USUAL.items())):
            self.choose(**USUAL)
        if self.button("done", CX + 12, 708, 200, 52, "pink", size=28) or self.click and not self.inside(CX - 340, top, 680, high, self.click):
            self.choosing = False
        self.click = None

    def stepper(self, name, value, y, less, more):
        """One line of the match settings, with < and >. -> -1, 1 or 0, whichever was clicked"""
        self.text(name, CX - 290, y, 28)
        self.text(value, CX + 160, y, 34 if value.isdigit() else 26, "redink", align="centre")
        return self.button(">", CX + 226, y - 22, 44, 44, size=26, on=more) - self.button("<", CX + 50, y - 22, 44, 44, size=26, on=less)

    def choose(self, **settings):
        """Change match settings. They are remembered for my next table."""
        self.st.update(settings), self.set.update(settings)
        for what, value in settings.items():
            self.send("choose", k=what, v=value)
        self.save()

    def results(self):
        """The round is over: who won, and how often everybody cheated. -> where each face is"""
        st, me = self.st, self.st["you"]
        cheated = "did" in st["players"][0]                         # not if the host did not allow it in this round
        cheats = lambda p: sum(p["did"][:5]) if cheated else 0
        match, goal = st["match"], st["match"]["goal"]
        if match["over"] and self.honours:
            return self.match_won()
        order = (lambda p: (-p["points"], p["left"])) if goal else (lambda p: (-cheats(p), -p["did"][5] if cheated else 0, p["left"], p["id"] != st["winner"]))
        players = sorted(st["players"], key=order)
        self.put(self.pen.panel(792, 656, "card"), 735, 346)
        title = (self.name(st["winner"]) + " won" + (" round %d!" % match["round"] if goal else "!")) if st["winner"] else "Round over"
        self.fit(title, 735, 62, 50, 420, "redink", "centre")
        if match["over"]:
            if self.button("the match", 366, 36, 124, 42, size=22):
                self.honours = True
        elif goal:
            self.text("%d points win" % goal, 372, 50, 20)
            self.text("the match", 372, 74, 20)
        most = max(map(cheats, players))
        names = [self.name(p["id"]) for p in players if cheats(p) == most]
        times = ("once" if most == 1 else "%d times" % most) + " each" * (len(names) > 1)
        names = "%d players" % len(names) if len(names) > 3 else " and ".join([", ".join(names[:-1])] * (len(names) > 1) + names[-1:])
        self.text("Nobody could cheat in this round." if not cheated else "Nobody cheated. Really?" if not most else "%s cheated the most: %s" % (names, times), 735, 108, 28, align="centre")
        columns = (("cards", "left"), ("", "peeked"), ("hid a", "card"), ("wrong", "card"), ("out of", "turn"), ("took", "fewer"), ("all", "cheats"), ("times", "caught"), ("false", "alarms")) if cheated else (("cards", "left"), ("rounds", "won"))
        columns = ((("", "points"),) if goal else ()) + columns
        first, step = (592, 54) if goal and cheated else (598, 61)
        for i, (one, two) in enumerate(columns):
            self.fit(one, first + i * step, 146, 19, step - 7, align="centre")
            self.fit(two, first + i * step, 166, 19, step - 7, align="centre")
        self.put(self.pen.shape("under", 760, 12, [(line((-372, 0), (372, 0)), 3, "ink", False)]), 735, 186)
        pos = {}
        for i, p in enumerate(players):
            y, emo = 218 + i * 46, self.emo.get(p["id"])
            pos[p["id"]] = (396, y)
            if p["id"] == me:
                self.put(self.pen.panel(760, 42, "hi", None), 735, y)
            ink = "onhi" if p["id"] == me else "ink"
            self.face(p["look"], emo[0] if emo and emo[1] > self.now else None, 396, y, .38)
            name = p["name"] + (" (away)" if p["away"] else "")
            self.fit(name, 426, y, 26, 142, ink)
            if isinstance(p["look"], str) and self.inside(360, y - 22, 205, 44):
                self.about = CAST[p["look"]]["about"], 560, y - 42
            x = first
            if goal:
                self.text(str(p["points"]), x, y, 32, ink if p["id"] == me else "redink" if p["points"] else "blue", align="centre")
                if p["gained"]:
                    self.text("+%d" % p["gained"], x + 15 + 4 * (p["points"] > 9), y - 11, 17, ink)
                x += step
            if not p["left"] and p["id"] != st["winner"]:
                self.text("just sat down", x, y, 22, ink)
                continue
            for k, n in enumerate((p["left"], *p["did"][:5], cheats(p), *p["did"][5:]) if cheated else (p["left"], p["wins"])):
                self.text(str(n), x + k * step, y, 30 if k >= 6 else 26, ink if k == 0 or p["id"] == me else "redink" if n and k >= 6 else ink if n else "blue", align="centre")
        pos[me] = (88, 632)
        self.deal_again()
        self.what_they_are_like()
        return pos

    def deal_again(self):
        """What is below the results: the next round, and what has been agreed for it."""
        st, me, match = self.st, self.st["you"], self.st["match"]
        if st["host"] == me:
            self.more_or_fewer(360, 606, 142, 21)
            self.settings_button(664, 606, 206, 21, "")
            n = len(st["players"])
            if self.button(("New match!" if match["over"] else "Next round!" if match["goal"] and match["round"] else "Deal again!") if n > 1 else "waiting for players", 882, 598, 226, 64, "pink", size=34 if n > 1 else 22, on=n > 1):
                self.send("start")
        else:
            hand, turn, points, cheat = self.agreed()
            self.text("Waiting for the host to deal.", 378, 598, 26)
            self.text(hand + " " + turn, 378, 628, 20)
            self.text(points + " " + cheat, 378, 652, 20)
            self.without(945, 628, 290)

    def match_won(self):
        """Somebody has won the match: the first three, and what people will be remembered for. -> where each face is"""
        st, match, pos = self.st, self.st["match"], {}
        players = sorted(st["players"], key=lambda p: (p["id"] != match["champion"], -p["points"]))
        self.put(self.pen.panel(792, 656, "card"), 735, 346)
        self.fit("%s won the match!" % self.name(match["champion"]), 745, 58, 48, 480, "redink", "centre")
        if self.button("round %d" % match["round"], 366, 36, 118, 42, size=22):
            self.honours = False
        for p, x, high, colour, zoom in zip(players, (735, 560, 910), (108, 86, 68), ("hi", "grey", "orange"), (1.15, .85, .85)):
            emo = self.emo.get(p["id"])
            pos[p["id"]] = (x, 366 - high - 38 * zoom)
            self.put(self.pen.panel(166, high, colour), x, 366 - high / 2)
            self.face(p["look"], emo[0] if emo and emo[1] > self.now else None, *pos[p["id"]], zoom)
            ink = "onhi" if colour == "hi" else "ink"
            self.fit(self.name(p["id"]), x, 366 - high + 24, 26, 146, ink, "centre")
            self.text("%d points" % p["points"], x, 366 - high + 47, 20, ink, align="centre")
        seats = self.seats
        for i, (title, pid, why) in enumerate([t for t in match["titles"] if t[1] in seats][:8]):
            x, y = 372 + i % 2 * 372, 410 + i // 2 * 48
            self.face(seats[pid]["look"], None, x + 20, y, .4)
            self.fit("%s: %s" % (title, self.name(pid).replace("You", "you")), x + 46, y - 9, 23, 310, "redink")
            self.fit(why, x + 46, y + 13, 19, 310)
        pos[st["you"]] = (88, 632)
        self.deal_again()
        return pos

    def fit(self, text, x, y, size, width, colour="ink", align="left"):
        """A text that becomes smaller if it is too long."""
        self.text(text, x, y, min(size, size * width / max(1, self.pen.width(text, size))), colour, align=align)

    def friends(self):
        """For the host: what the others type to get in."""
        if self.server:
            self.text("Friends join with:", 52, 146, 27, "redink")
            self.text("same Wi-Fi:", 52, 190, 23)
            self.text(net.shown(self.lan(), self.server.port), 52, 218, 28)
            self.text("(they see your table on their screen)", 52, 246, 17)
            self.text("internet:", 52, 290, 23)
            self.internet()

    def internet(self):
        r = self.router
        if r and r.state == "open":
            self.text(r.address, 52, 318, 26)
            if self.button("copied!" if self.now - self.copied < 1.5 else "copy", 52, 340, 130, 44, "green", size=24):
                self.screen.copy(r.address)
                self.copied = self.now
            return
        if r and r.state == "asking":
            self.text("opening your router" + "." * (1 + int(self.now * 2) % 3), 52, 318, 24)
            return
        shared = r and r.state == "shared"
        for i, t in enumerate(self.pen.wrap("Your provider shares one address between homes, so nobody can come in. Use Tailscale (see README)." if shared else
                                            "Your router did not open the door by itself. Open TCP port %d there." % self.server.port, 21, 258)):
            self.text(t, 52, 318 + i * 24, 21)
        if shared:
            return
        if self.public_ip is None:
            if self.button("find my address", 52, 400, 200, 44, size=24):
                self.public_ip = "asking..."
                threading.Thread(target=self.find_ip, daemon=True).start()
        else:
            self.text(self.public_ip, 52, 420, 26)

    def lan(self):
        if not hasattr(self, "_lan"):
            self._lan = net.address()
        return self._lan

    def find_ip(self):
        """Only when asked: a public service tells us which address the internet sees."""
        try:
            with urllib.request.urlopen("https://api.ipify.org", timeout=6) as r:
                ip = r.read(64).decode("ascii", "replace").strip()
            self.public_ip = net.shown(ip, self.server.port)
        except Exception:
            self.public_ip = "could not find it"

    def tell_others(self):
        """They see which card I'm touching on my turn. Never what the card is."""
        if not self.net or not self.st or self.now - self.sent_at < .06:
            return
        lifted = -1 if self.drag and self.drag[2] and self.drop_zone() == "off" else self.sel      # hiding is quiet
        if self.st["phase"] == "play" and self.st["cur"] == self.st["you"] and lifted != self.sent_hover:
            self.sent_hover, self.sent_at = lifted, self.now
            self.send("hover", i=lifted)
