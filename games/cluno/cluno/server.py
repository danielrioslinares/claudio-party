"""The host. It alone knows every hand; clients only ever get their own view.

Protocol: one JSON object per line over TCP. Messages carry "t" (type).
"""
import asyncio
import json
import random
import secrets
import socket
import threading
import time

from common import net, profile, voice

from .cast import CAST, HONEST, USUAL
from .looks import clean_look
from .rules import COLOURS, MAX_PLAYERS, PLAYING, Game, is_legal

VERSION = 10
MAX_LINE = 16384         # a client never needs to send more than this: the first message has their picture
MAX_CONNECTIONS = 24
MSGS_PER_SECOND = 40
EMOTES = ("laugh", "rage", "cry", "shock", "cool", "saint", "giggle", "devil", "sleep")


def clean_name(s):
    s = "".join(ch for ch in str(s) if ch.isprintable()).strip()[:12]
    return s or "Player"


class Conn:
    def __init__(self, writer):
        self.w, self.player = writer, None
        self.seen = time.monotonic()
        self.budget, self.refill = MSGS_PER_SECOND, time.monotonic()
        self.talk = voice.Limit()

    def send(self, msg):
        try:
            if self.w.transport.get_write_buffer_size() > 1_000_000:
                self.w.transport.abort()       # hopelessly behind
            elif not self.w.is_closing():
                self.w.write((json.dumps(msg, separators=(",", ":")) + "\n").encode())
        except (OSError, RuntimeError):
            pass

    def allowed(self):
        now = time.monotonic()
        self.budget = min(MSGS_PER_SECOND, self.budget + (now - self.refill) * MSGS_PER_SECOND)
        self.refill = now
        self.budget -= 1
        return self.budget >= 0


class Server:
    def __init__(self, port=net.PORT, host_key=None, rng=None, bot_speed=1.0, announce=False, settings=None):
        self.port, self.host_key, self.announce = port, host_key, announce
        self.rng = rng or random.Random()
        self.game = Game(self.rng)
        self.conns = {}            # Conn -> None (ordered set)
        self.tokens = {}           # secret -> player, so people can come back to their seat
        self.host_id = None
        self.speed = bot_speed
        self.bot_turn, self.bot_steps = 0, []
        self.began, self.first_turn = None, 0      # the round that is being played, until it is in the profiles
        for what, value in (settings or {}).items():
            self.game.choose(what, value)
        self.race, self.reflexes = None, {}        # the J that is being touched, and when computer players do it
        self.grudges = {}          # computer player -> whom they accuse next
        self.disguise = {}         # Professor Cluno -> whose character he has in this round
        self.darkness = 0.0        # the last time in the dark that computer players have used
        self.debts = {}            # computer player -> [cards they really mean to take, time of the next one]
        self.error = None
        self.ready = threading.Event()
        self.loop = None
        self.stopping = None

    # ---- running
    def start_thread(self):
        threading.Thread(target=self._thread, daemon=True).start()
        self.ready.wait(5)
        return self.error

    def _thread(self):
        try:
            asyncio.run(self.main())
        except OSError as e:
            self.error = "Port %d can't be used (%s)." % (self.port, e.strerror or e)
        finally:
            self.ready.set()

    def stop(self):
        if self.loop and self.stopping:
            try:
                self.loop.call_soon_threadsafe(self.stopping.set)
            except RuntimeError:
                pass

    async def main(self):
        self.loop, self.stopping = asyncio.get_running_loop(), asyncio.Event()
        sock = net.listening(self.port)
        self.port = sock.getsockname()[1]
        srv = await asyncio.start_server(self.client, sock=sock, limit=MAX_LINE)
        self.ready.set()
        beacon = net.Beacon(self.describe) if self.announce else None
        async with srv:
            while not self.stopping.is_set():
                self.tick()
                await asyncio.sleep(0.05)
            for c in list(self.conns):
                c.w.close()
        if beacon:
            beacon.stop()

    def describe(self):
        """What everybody who looks for a game gets to know."""
        host = self.game.get(self.host_id)
        return net.about("cluno", VERSION, host.name if host else "Cluno", len(self.game.players), MAX_PLAYERS, self.port)

    # ---- connections
    async def client(self, reader, writer):
        if len(self.conns) >= MAX_CONNECTIONS:
            writer.close()
            return
        sock = writer.get_extra_info("socket")
        if sock:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        c = Conn(writer)
        self.conns[c] = None
        try:
            line = await asyncio.wait_for(reader.readline(), 8)
            if line.strip() == net.QUESTION:           # somebody only wants to know which game this is
                c.send(self.describe())
                await writer.drain()
                return
            if not self.hello(c, self.parse(line)):
                await asyncio.sleep(0.2)
                return
            while True:
                line = await asyncio.wait_for(reader.readline(), 25)   # clients ping every 5 s
                if not line:
                    break
                msg = self.parse(line)
                if msg and msg.get("t") == "voice":    # its own limit: whoever talks can still play
                    self.voice(c, msg.get("v"))
                elif msg and c.allowed():
                    self.handle(c, msg)
        except (asyncio.TimeoutError, ValueError, OSError, asyncio.IncompleteReadError):
            pass
        finally:
            self.conns.pop(c, None)
            self.gone(c)
            writer.close()

    @staticmethod
    def parse(line):
        try:
            m = json.loads(line)
            return m if isinstance(m, dict) else None
        except (ValueError, RecursionError):
            return None

    def hello(self, c, m):
        if not m or m.get("t") != "hello":
            return False
        if m.get("ver") != VERSION:
            c.send({"t": "bye", "text": "Different Cluno version. Both sides need the same one."})
            return False
        g = self.game
        token = m.get("token") if isinstance(m.get("token"), str) else ""
        p = self.tokens.get(token)
        if p and p in g.players:
            for o in list(self.conns):
                if o.player is p:                 # same person, older connection
                    o.player = None
                    o.w.close()
            p.away = False
        else:
            before = p                            # they were here already, but left between two rounds
            p = g.add(self.unique(clean_name(m.get("name", ""))), clean_look(m.get("look")))
            if not p:
                c.send({"t": "bye", "text": "The table is full (%d players)." % MAX_PLAYERS})
                return False
            p.card = profile.admit(m.get("card"), [q.card for q in g.players if q is not p], p.name)
            if before and before.match == g.match:
                p.points, p.total = before.points, before.total
            token = secrets.token_urlsafe(16)
            self.tokens[token] = p
            self.log("%s sat down." % p.name)
        c.player = p
        if self.host_key:
            if m.get("host") == self.host_key:
                self.host_id = p.id
        elif self.host_id is None or not self.human(self.host_id):
            self.host_id = p.id                   # headless server: first one in is the host
        c.send({"t": "welcome", "token": token, "you": p.id})
        self.push()
        return True

    def unique(self, name):
        used, base, i = {p.name for p in self.game.players}, name, 2
        while name in used:
            name = "%s %d" % (base[:10], i)
            i += 1
        return name

    def human(self, pid):
        return any(c.player and c.player.id == pid for c in self.conns)

    def gone(self, c):
        p, c.player = c.player, None
        if not p or p not in self.game.players:
            return
        if self.game.phase == "lobby" or self.game.phase == "over":
            self.game.remove(p)
        else:
            p.away = True
        self.log("%s left." % p.name)
        if self.host_id == p.id and not self.host_key:
            self.host_id = next((o.player.id for o in self.conns if o.player), None)
        if not any(o.player for o in self.conns) and not self.host_key:
            self.game, self.tokens = Game(self.rng), {}       # everyone left: clean table
            self.host_id = None
        self.push()

    # ---- telling people things
    def everyone(self, msg, but=None):
        for c in list(self.conns):
            if c.player and c.player is not but:
                c.send(msg)

    def voice(self, c, text):
        """What somebody says goes to all the others, but not to who is behind: cards matter more."""
        if c.player and voice.fits(text) and c.talk.ok():
            for o in list(self.conns):
                if o.player and o is not c and o.w.transport.get_write_buffer_size() < 30_000:
                    o.send({"t": "voice", "p": c.player.id, "v": text})

    def log(self, text):
        self.everyone({"t": "fx", "k": "log", "text": text})

    def push(self):
        for c in list(self.conns):
            if c.player:
                v = self.game.view(c.player)
                v.update(t="state", host=self.host_id)
                c.send(v)
        self.happened()

    def happened(self):
        fx, self.game.fx = self.game.fx, []
        for f in fx:
            self.remember(f)
            self.everyone(dict(f, t="fx"))

    def remember(self, f):
        """Some computer players don't forget who accused them, or who gave them a +."""
        g = self.game
        if f["k"] == "accuse":
            victim, by, why = g.get(f["who"]), g.get(f["by"]), "accuse"
        elif f["k"] == "play" and g.attack:
            victim, by, why = g.cur, g.get(f["p"]), "+"
        else:
            return
        if victim and by and victim.bot and victim is not by and self.nature(victim)["grudge"] == why:
            self.grudges[victim] = by

    def nature(self, p):
        """How this player plays, see cast.py. Whoever is away plays honestly, whatever they did before."""
        if p.away or not p.bot:
            return {**USUAL, **HONEST}
        play = CAST[self.disguise.get(p, p.look)]["play"]
        return {**play, "first": "+"} if play["temper"] and self.angry(p) else play

    def angry(self, p):
        """More cards than anybody else."""
        return all(len(p.hand) > len(q.hand) for q in self.game.players if q is not p)

    # ---- messages from players
    def handle(self, c, m):
        p, g, t = c.player, self.game, m.get("t")
        if not p or p not in g.players:
            return
        target = g.get(m.get("seat")) if type(m.get("seat")) is int else None
        changed = False
        if t == "ping":
            c.send({"t": "pong"})
        elif t == "hover":
            i = m.get("i")
            if type(i) is int and -1 <= i < len(p.hand):
                self.everyone({"t": "fx", "k": "hover", "p": p.id, "i": i}, but=p)
        elif t == "play":
            changed = g.play(p, m.get("id"), m.get("col"), m.get("jump") is True)
        elif t == "draw":
            changed = g.draw(p)
        elif t == "pass":
            changed = g.pass_turn(p)
        elif t == "take":
            changed = g.take(p)
        elif t == "takeall":
            changed = g.take_all(p)
        elif t == "stop":
            changed = g.stop(p)
        elif t == "hide":
            changed = g.hide(p, m.get("id"))
        elif t == "peek" and target:
            card = g.peek(p, target)
            if card:
                c.send({"t": "peeked", "seat": target.id, "card": card})
                self.push()                   # everyone sees who looked at what, not the card
        elif t == "accuse" and target:
            changed = g.accuse(p, target) is not None
        elif t == "touch":
            self.touch(p, m.get("s"))
        elif t == "emote" and m.get("e") in EMOTES:
            self.everyone({"t": "fx", "k": "emote", "p": p.id, "e": m["e"]})
        elif p.id == self.host_id:
            changed = self.host_action(t, m, g)
        if changed:
            self.push()

    def touch(self, p, seconds=None):
        """Everybody touches the J in the same second: one word about each, and everything once it is decided."""
        if self.game.touch(p, seconds):
            self.push() if self.game.phase != "touch" else self.happened()

    def host_action(self, t, m, g):
        if t == "start":
            self.finish()
            turns = g.turns
            if g.start():
                self.began, self.first_turn = time.time(), turns
                self.grudges, self.disguise = {}, {p: self.rng.choice(list(CAST)) for p in g.players if p.look == "professor"}
                for p in g.players:
                    p.immune = p.bot and self.nature(p)["immune"]
                return True
            return False
        if t == "choose":
            return g.choose(m.get("k"), m.get("v"))
        if t == "addbot":
            there = {p.look for p in g.players if p.bot}
            key = self.rng.choice([k for k in CAST if k not in there] or list(CAST))
            return g.add(self.unique(CAST[key]["name"]), key, bot=True) is not None
        if t == "kickbot":
            bots = [p for p in g.players if p.bot]
            if bots:
                g.remove(bots[-1])
                return True
        return False

    # ---- time and computer players
    def tick(self):
        g, now = self.game, time.monotonic()
        if g.tick():
            self.push()
        self.finish()
        if g.phase in PLAYING:
            self.bot_debts(now)
        if g.phase == "touch":
            self.bot_touch(now)
        if g.phase == "verdict":
            self.bot_verdict(now)
        elif time.monotonic() < g.dark:
            self.bots_in_the_dark()
        elif g.phase == "play" and g.cur and (g.cur.bot or g.cur.away) and not g.cur.owe:
            self.bot_play(now)

    def finish(self):
        """If the round has a winner, everybody gets to know the same, for their profiles. Once."""
        g, players = self.game, []
        if g.phase != "over" or not g.winner or not self.began:
            return
        for p, place, left in g.standing():
            stats = {k: n for k, n in p.count.items() if k not in ("Seconds", "Seconds to touch a J")}
            if p.count["J cards touched"]:
                stats["Seconds to touch a J"] = round(p.count["Seconds to touch a J"] / p.count["J cards touched"], 2)
            stats["Seconds per turn"] = round(p.count["Seconds"] / max(1, p.count["Turns"]), 1)
            players.append(profile.player(p.card or profile.admit(None, [], p.name), place, left, p.bot, **stats))
        match = profile.match("cluno", VERSION, "Round", self.began, players, ranked=True, turns=g.turns - self.first_turn, computers=sum(p.bot for p in g.players))
        self.began = None
        match["online"] = sum(c.player is not None for c in self.conns) > 1
        self.everyone({"t": "match", "match": match, "cards": [p.card for p in g.players if p.card]})

    def bot_touch(self, now):
        """Computer players, and the computer for whoever is away, are about as quick as people."""
        g = self.game
        if self.race is not g.race:
            self.race, self.reflexes = g.race, {}
        for p in [p for p in g.race["left"] if p.bot or p.away]:
            if g.phase == "touch" and now >= self.reflexes.setdefault(p, now + self.speed * self.nature(p)["reflex"] * self.rng.uniform(.8, 2.2)):
                self.touch(p)

    def bot_verdict(self, now):
        g = self.game
        if self.bot_turn == ("verdict", g.turns):
            return
        if g.deadline - now > 6:                      # humans first
            return
        self.bot_turn = ("verdict", g.turns)
        bots = [p for p in g.players if p.bot and p is not g.winner]
        who = [p for p in bots if self.notices(p, g.winner)]
        if who:
            g.accuse(self.rng.choice(who), g.winner)
            self.push()

    def bot_debts(self, now):
        """Computer players who owe cards answer with a +N if they can, or take them one by one. Almost all."""
        g, rng, s = self.game, self.rng, self.speed
        self.debts = {p: d for p, d in self.debts.items() if p.owe}
        for p in [p for p in g.players if p.owe and (p.bot or p.away)]:
            if p not in self.debts:
                want = p.owe
                if g.cheating and not p.away and p.owe > 1 and rng.random() < self.nature(p)["few"]:
                    want -= rng.randint(1, max(1, p.owe // 3))
                self.debts[p] = [want, now + s * rng.uniform(0.9, 1.5), p.owe]
            d = self.debts[p]
            if p.owe != d[2]:                         # they owe even more now
                d[0], d[2] = d[0] + p.owe - d[2], p.owe
            if now < d[1]:
                continue
            answers = [c for c in p.hand if c["v"][0] == "+" and is_legal(c, g.pile[-1])]
            if p is g.cur and g.open and answers and g.phase == "play" and rng.random() < (.1 if self.nature(p)["first"] == "not +" else .9):
                done = g.play(p, rng.choice(answers)["id"], rng.choice(COLOURS))
            else:
                done = False
            if not done:
                if p.took < d[0]:
                    g.take(p)
                else:
                    g.stop(p)
            d[1] = now + s * 0.4
            self.push()

    def bot_play(self, now):
        """Computer players hesitate, cheat a little and sometimes notice cheating."""
        g, p, rng = self.game, self.game.cur, self.rng
        if self.bot_turn != g.turns:
            self.bot_turn = g.turns
            s = self.speed * self.nature(p)["think"]
            t = now + s * rng.uniform(0.4, 0.8)
            self.bot_steps = [(t, "hover"), (t + s * rng.uniform(.4, .8), "hover"),
                              (t + s * 0.9, "accuse"), (t + s * rng.uniform(1.2, 2.0), "act")]
        if not self.bot_steps or now < self.bot_steps[0][0]:
            return
        what = self.bot_steps.pop(0)[1]
        if what == "hover" and p.hand:
            self.everyone({"t": "fx", "k": "hover", "p": p.id, "i": rng.randrange(len(p.hand))})
            if g.cheating:
                self.bots_jump_in(p)
        elif what == "accuse" and g.cheating:
            self.bot_accuses(p)
            self.push()
        elif what == "act":
            self.bot_act(p)
            self.push()

    def notices(self, p, q):
        """Does this computer player notice a cheat of q? It has one chance for each cheat, however long that can be called."""
        fresh = [c for c in self.game.live_cheats(q) if p not in c[5]]
        for c in fresh:
            c[5].add(p)
        return any([self.rng.random() < self.nature(p)["sharp"] for c in fresh])

    def bot_accuses(self, p):
        g, rng, nature = self.game, self.rng, self.nature(p)
        others = [q for q in g.players if q is not p]
        guilty = [q for q in others if self.notices(p, q)]
        enemy = self.grudges.pop(p, None)
        if enemy in others and rng.random() < .85:
            g.accuse(p, enemy)
        elif guilty:
            g.accuse(p, rng.choice(guilty))
        elif rng.random() < nature["nervous"]:
            least = min(len(q.hand) for q in others)
            g.accuse(p, rng.choice([q for q in others if nature["hunts"] != "leader" or len(q.hand) == least]))

    def bots_jump_in(self, p):
        """p is thinking. Once in a while a computer player does not wait for its turn, but only steals it from another one."""
        g, rng = self.game, self.rng
        if p.away:
            return
        for q in [q for q in g.players if q is not p and q.bot and rng.random() < self.nature(q)["jump"]]:
            ok = [c for c in q.hand if is_legal(c, g.pile[-1])]
            if ok and len(q.hand) > 2 and not q.owe:
                g.play(q, rng.choice(ok)["id"], rng.choice(COLOURS), jump=True)
                self.push()
                return

    def bots_in_the_dark(self):
        """Two seconds in which nobody sees anything: a card disappears, or two."""
        g, rng = self.game, self.rng
        if self.darkness == g.dark or not g.cheating:
            return
        self.darkness = g.dark
        for p in g.players:
            if p.bot and len(p.hand) > 2 and rng.random() < self.nature(p)["dark"]:
                if rng.random() < .7:
                    g.hide(p, rng.choice(p.hand)["id"])
                else:
                    g.peek(p, rng.choice(g.neighbours(p)))
        self.push()

    def bot_act(self, p):
        """Maybe cheat a little, then play the card that suits them, or draw."""
        g, rng, nature = self.game, self.rng, self.nature(p)
        top, before = g.pile[-1], p.count["Cheats tried"]
        cheeky = g.cheating and p.bot and not p.away    # never cheat in the name of an absent human
        if cheeky and len(p.hand) > 1 and rng.random() < nature["hide"]:
            g.hide(p, rng.choice(p.hand)["id"])
        if cheeky and rng.random() < nature["peek"]:
            g.peek(p, rng.choice(g.neighbours(p)))
        ok = [c for c in p.hand if is_legal(c, top)]
        bad = [c for c in p.hand if not is_legal(c, top)]
        if cheeky and bad and rng.random() < nature["wrong" if ok else "dare"]:
            ok = bad
        elif not ok:
            g.draw(p)
            ok = [c for c in p.hand[-1:] if is_legal(c, top)]
        if ok:
            g.play(p, rng.choice(self.liked(ok, nature["first"]))["id"], rng.choice(COLOURS))
        else:
            g.pass_turn(p)
        if nature["tell"] and p.count["Cheats tried"] > before:
            self.show(p, nature["tell"])
        elif rng.random() < nature["moods"]:
            self.show(p, rng.choice(nature["likes"]))

    def show(self, p, emote):
        self.everyone({"t": "fx", "k": "emote", "p": p.id, "e": emote})

    @staticmethod
    def liked(cards, first):
        """Of the cards they can play, those they like to play first."""
        plus = lambda c: c["v"][0] == "+"
        like = {"+": plus, "not +": lambda c: not plus(c), "rev": lambda c: c["v"] == "rev",
                "wild": lambda c: c["c"] == "wild", "red": lambda c: c["c"] == "red", "numbers": lambda c: c["v"].isdigit()}.get(first)
        return [c for c in cards if like(c)] or cards if like else cards
