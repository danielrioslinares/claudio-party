"""The rules of the game. Runs only on the server, which keeps the secrets, the clock and the points.

Here: the people, the settings, the rounds and the mode "Draw and guess". The other modes: chain.py, gallery.py and mole.py.
"""
import random, time
from common import profile
from . import __version__, engine
from .chain import Chain
from .gallery import Gallery
from .modes import CFG, CHAINS, CHOICES, FUN, LEAST, MODES, TWISTED
from .mole import Mole
from .words import almost, chosen, right, sets, three

TIMES = {"choose": 15, "turn_end": 7, "intro": 6}
MAX_OPS = 3000
ROUNDS = {"guess": 3, "medley": 4, "whose": 2}   # when the host picks a mode; 1 in the others
BEATS = ("reveal", "album", "parade", "best", "champion", "cinema", "story", "growth", "unveil")       # phases where the work is shown
ENGLISH = dict(guess="Draw and guess", broken="Broken sentence", photocopy="Photocopy", monster="Monster", fake="Fake title", whose="Whose is it?", mole="The mole",
               cartoon="Cartoon", tale="Tale", hands="Many hands", medley="Medley")


def speech(text):
    """The longest wait for a sentence, in seconds. It normally ends before: when every computer says that its voice has finished."""
    return 6 + len(text) / 10


class Sheet(dict):
    """The message with a finished drawing. raw: how it travels, worked out only once."""
    raw = None


class Player:
    def __init__(self, pid, token, nick, color, lang, send):
        self.id, self.token, self.nick, self.color, self.lang, self.send = pid, token, nick, color, lang, send
        self.on, self.left_at = True, 0
        self.card = None             # who they are in Claudio Party, see common/profile.py
        self.fresh()

    def fresh(self):
        self.score = self.before = 0
        self.stat = dict(guess_n=0, guess_ok=0, guess_t=0, guess_best=0, draw_n=0, draw_ok=0, auth_n=0, auth_ok=0, mean_n=0, mean_ok=0, stars=0, link_n=0, link_ok=0,
                         part_n=0, real_n=0, real_ok=0, fool_n=0, name_n=0, name_ok=0, mole_n=0, mole_ok=0, hide_n=0, hide_ok=0)


class Room(Chain, Gallery, Mole):
    def __init__(self, name="Claudiorillo", maxp=10, password="", host_token=None, board=None, clock=time.monotonic, **cfg):
        self.name, self.maxp, self.password, self.host_token, self.clock = name, maxp, password, host_token, clock
        self.cfg = dict(CFG, sets=list(sets())[:1])
        self._configure(cfg)
        self.board = board if board is not None else {}
        self.players, self.next_id = [], 1
        self.phase, self.deadline, self.mode, self.twist = "lobby", None, self.cfg["mode"], "none"
        self.order, self.turn, self.word, self.books, self.works = [], 0, None, [], []
        self.used, self.told = set(), set()          # words of this game, and sentences since the room is open
        self.done, self.heard, self.cue = set(), set(), 0
        self.beats, self.beat, self.picks = [], {}, {}
        self.sheets, self.unsent, self.next_sheet = {}, [], 1

    # ------------------------------------------------------------ people
    @property
    def online(self):
        return [p for p in self.players if p.on]

    @property
    def host(self):
        for p in self.online:
            if p.token == self.host_token:
                return p
        return self.online[0] if self.online and self.host_token is None else None

    def by_id(self, i):
        return next((p for p in self.players if p.id == i), None)

    def join(self, token, nick, color, lang, send, card=None):
        """Returns the player, or an error code."""
        p = next((p for p in self.players if p.token == token), None)
        if p:
            old = p.send
            p.on, p.send, p.nick, p.color, p.lang = True, send, nick, color, lang
            if old is not send:
                old(None)
        else:
            if len(self.players) >= self.maxp:
                return "full"
            names = {q.nick for q in self.players}
            base, n = nick, 2
            while nick in names:
                nick, n = f"{base} {n}", n + 1
            p = Player(self.next_id, token, nick, color, lang, send)
            self.next_id += 1
            self.players.append(p)
        p.card = profile.admit(card, [q.card for q in self.players if q is not p], p.nick)
        self.say(p.nick, "join")
        self.all({"k": "faces", "f": {q.id: q.card["face"] for q in self.players if q.card["face"]}})
        self._send_canvas(p)
        self.push_state()
        return p

    def leave(self, p, send=None):
        if send is not None and p.send is not send:
            return               # they already came back on another connection
        p.on, p.left_at = False, self.clock()
        if self.phase in ("lobby", "over"):
            self.players.remove(p)
        self.say(p.nick, "leave")
        self._maybe_done()
        self.push_state()

    # ------------------------------------------------------------ sending
    def all(self, m, but=None):
        for p in self.online:
            if p is not but:
                p.send(m)

    def say(self, text, g, who=None, to=None):
        m = {"k": "chat", "t": text, "g": g, "n": who.nick if who else "", "c": who.color if who else 0}
        for p in (to if to is not None else self.online):
            if p.on:
                p.send(m)

    def sheet(self, ops, under=False):
        """Keeps a finished drawing under a number. push_state() sends it. under: it will only lie under another one."""
        n = self.next_sheet
        self.next_sheet += 1
        self.sheets[n] = Sheet(k="sheet", i=n, ops=ops, under=under)
        self.unsent.append(n)
        return n

    def push_state(self):
        """Everybody gets the page as they should see it. New drawings go to everybody too, so that they are there when their moment comes:
        before the page those that it shows, and the others after it, because a slow line may need seconds for them."""
        new, self.unsent, rest = self.unsent, [], []
        for p in self.online:
            v = self.view(p)
            now = {v.get("see"), v.get("base"), v.get("sheet"), *v.get("parts", ())} if new else ()
            for n in new:
                if n in now:
                    p.send(self.sheets[n])
            p.send(v)
            rest += [(p, n) for n in new if n not in now]
        for p, n in sorted(rest, key=lambda r: r[1]):
            p.send(self.sheets[n])

    def view(self, p):
        host = self.host
        v = {"k": "state", "phase": self.phase, "cfg": self.cfg, "mode": self.mode, "you": p.id, "host": host.id if host else 0, "name": self.name,
             "left": None if self.deadline is None else max(0, self.deadline - self.clock()), "min": LEAST[self.cfg["mode"]], "max": self.maxp,
             "round": getattr(self, "round", 0), "rounds": self.cfg["rounds"],
             "players": [dict(id=q.id, nick=q.nick, color=q.color, score=q.score, on=q.on, done=self._is_done(q), elo=q.card and q.card["elo"], stars=q.stat["stars"]) for q in self.players]}
        ph = self.phase
        if ph in ("choose", "draw", "turn_end"):
            self._view_guess(p, v)
        elif ph == "intro":
            v["coming"] = self.mode
        elif ph == "page":
            self._view_page(p, v)
        elif ph == "sketch":
            self._view_sketch(p, v)
        elif ph == "names":
            self._view_names(p, v)
        elif ph in ("invent", "believe", "truth"):
            self._view_fake(p, v)
        elif ph in ("strokes", "accuse", "lastword", "unmask"):
            self._view_mole(p, v)
        elif ph in BEATS:
            v.update(step=self.beat["step"], cue=self.cue, say=self.beat.get("say"), locked=bool(self.beat.get("vote")))
            (self._view_unveil if ph == "unveil" else self._view_show)(p, v)
        elif ph == "over":
            v.update(winners=self.winners, duo=self.duo, easy=self.easy)
        if ph in ("lobby", "over"):
            v["board"] = sorted(self.board.values(), key=lambda b: (-b["wins"], -b["pts"]))[:10]
            v["sets"] = [dict(id=i, es=s["es"], en=s["en"], n=len(s["words"])) for i, s in sets().items()]
        return v

    def _send_canvas(self, p):
        """Give someone who (re)joins the drawings they should be seeing."""
        ph = self.phase
        if ph in ("lobby", "over"):
            return
        for s in list(self.sheets.values()):
            p.send(s)
        mine = None
        if ph in ("draw", "turn_end", "strokes", "accuse", "lastword", "unmask"):
            mine = self.ops
        elif ph == "page" and self._page(p)[1]:
            mine = self._page(p)[1].ops
        elif ph == "sketch" and self._work(p):
            mine = self._work(p).ops
        if mine is not None:
            p.send({"k": "ops", "ops": mine})
        if self.beat.get("say"):
            p.send(self._voices())

    def go(self, phase, secs):
        self.phase = phase
        self.deadline = None if secs is None else self.clock() + secs

    def soon(self, secs):
        """Not later than in so many seconds."""
        self.deadline = min(self.deadline or 1e12, self.clock() + secs)

    def hurry(self, secs):
        """The same, but whoever lost the connection a moment ago gets time to come back."""
        self.soon(max(secs, 5) if any(not q.on and self.clock() - q.left_at < 5 for q in self.players) else secs)

    # ------------------------------------------------------------ messages from players
    def on(self, p, m):
        k = m.get("k")
        f = getattr(self, "_on_" + k, None) if isinstance(k, str) and k.isalpha() else None
        if f:
            f(p, m)

    def _configure(self, m):
        new = m.get("mode")
        if new in MODES and new != self.cfg["mode"]:
            self.cfg.update(mode=new, rounds=ROUNDS.get(new, 1))
        for k, ok in CHOICES.items():
            if k != "mode" and k in m and type(m[k]) is type(ok[0]) and m[k] in ok:
                self.cfg[k] = m[k]
        some = m.get("sets")
        if isinstance(some, list):
            self.cfg["sets"] = [i for i in sets() if i in [x for x in some if isinstance(x, str)]] or self.cfg["sets"]

    def _on_cfg(self, p, m):
        if p is self.host and self.phase in ("lobby", "over"):
            self._configure(m)
            self.push_state()

    def _on_start(self, p, m):
        if p is self.host and self.phase in ("lobby", "over") and len(self.online) >= LEAST[self.cfg["mode"]]:
            self.players, self.began = self.online, time.time()
            for q in self.players:
                q.fresh()
            self.used, self.round, self.mode = set(), 0, self.cfg["mode"]
            n = len(self.players)
            self.duo = n == 2 and self.mode == "guess"                          # a pair against its own record
            self.easy = self.mode in FUN or (self.mode == "monster" and n == 2)        # nobody wins
            self._next_round()

    def _on_lobby(self, p, m):
        if p is self.host:
            self.players = self.online
            self.go("lobby", None)
            self.push_state()

    def _on_chat(self, p, m):
        t = m.get("t")
        if not isinstance(t, str) or not t.strip():
            return
        t = t.strip()[:80]
        if self.phase == "draw":
            if p is self.drawer:
                return
            if p in self.solved:
                self.say(t, "in", p, self.solved + [self.drawer])
                return
            if right(t, self.word):
                self._solve(p)
                return
            if almost(t, self.word):
                self.say(t, "near", p, [p])
                return
        elif self.phase == "choose" and p is self.drawer:
            return
        self.say(t, "say", p)

    def _artist_ops(self, p):
        """The drawing that this person is working on, if any."""
        if self.phase == "draw" and p is self.drawer:
            return self.ops
        if self.phase == "page":
            pg = self._page(p)[1]
            if pg and pg.kind == "draw" and (self.plan[self.k]["task"] != "draw" or pg.guess):       # first say who wrote it
                return pg.ops
        if self.phase == "sketch" and self._work(p):
            return self._work(p).ops
        return None

    def _on_op(self, p, m):
        o = m.get("o")
        if self._pen(p) and engine.valid(o, text_ok=False):
            self._mole_op(p, o)
            return
        ops = self._artist_ops(p)
        if ops is not None and len(ops) < (1 if self.twist == "line" else MAX_OPS) and engine.valid(o, text_ok=False):
            ops.append(o)
            if self.phase == "draw":
                self.all({"k": "op", "o": o}, p)

    def _on_undo(self, p, m):
        ops = self._artist_ops(p)
        if ops:
            ops.pop()
            if self.phase == "draw":
                self.all({"k": "undo"}, p)

    def _on_live(self, p, m):
        pen = self._pen(p)
        if pen or (self.phase == "draw" and p is self.drawer):
            h, pts = m.get("h"), m.get("p")
            if engine._pts(pts, 2000) and (h is None or engine.valid({**h, "pts": [[0, 0]]} if isinstance(h, dict) else None, False)):
                if pen and h:
                    h = dict(t="stroke", tool="brush", s=14, a=255, c=self.pens[p.id], l=0, sym="none", seed=0)
                self.all({"k": "live", "h": h, "p": pts}, p)

    def _on_done(self, p, m):
        ready = {"page": self._page_ready, "sketch": self._work, "names": self._work, "invent": self._title_ready}.get(self.phase)
        if not ready:
            return
        if not m.get("v", True):
            self.done.discard(p.id)
        elif ready(p):
            self.done.add(p.id)
        self._maybe_done()
        self.push_state()

    def _is_done(self, p):
        """Nothing more to wait for from this person."""
        ph = self.phase
        if ph == "page":
            return p.id in self.done or self._page(p)[1] is None
        if ph in ("sketch", "names"):
            return p.id in self.done or self._work(p) is None
        if ph in ("invent", "believe"):
            return p.id in self.done or p is self.works[self.at].by
        if ph == "accuse":
            return p.id in self.done or p not in self.crew
        return ph == "draw" and p in self.solved

    def _maybe_done(self):
        """Move on early when nobody is left to wait for."""
        ph = self.phase
        if ph == "draw":
            if all(q in self.solved for q in self.guessers if q.on):
                self.soon(.5)
            elif not self.drawer.on:
                self.soon(60)
        elif ph == "choose" and not self.drawer.on:
            self.hurry(0)
        elif ph in ("page", "sketch", "names", "invent", "believe", "accuse"):
            if self.online and all(self._is_done(q) for q in self.online):
                self.hurry(.8 if ph in ("believe", "accuse") else .3)
        elif ph == "strokes" and not (self.mole.on and self.crew[self.at % len(self.crew)].on):
            self.hurry(0)
        elif ph == "lastword" and not self.mole.on:
            self.hurry(0)
        elif ph in BEATS and self.online:
            if self.beat.get("say") and all(q.id in self.heard for q in self.online):
                self.soon(.15)
            elif self.beat.get("vote") and self._voted():
                self.soon(4 if ph == "reveal" else 2)

    def _on_heard(self, p, m):
        """The voice of this computer has finished. The next step comes when that is so for everybody."""
        if self.phase in BEATS and self.beat.get("say") and m.get("s") == self.cue:
            self.heard.add(p.id)
            self._maybe_done()

    def _on_next(self, p, m):
        """The host goes on. Nobody skips a vote."""
        if p is self.host and ((self.phase in BEATS and not self.beat.get("vote")) or self.phase in ("intro", "truth", "unmask") or (self.phase == "sketch" and self.deadline is None)):
            self.deadline = self.clock()

    # ------------------------------------------------------------ rounds
    def _next_round(self):
        if self.round:
            self._close_round()
        if self.round >= self.cfg["rounds"] or len(self.online) < LEAST[self.cfg["mode"]]:
            self._finish()
            return
        self.round += 1
        if self.cfg["mode"] == "medley":
            fit = [m for m in MODES if m != "medley" and m not in FUN and LEAST[m] <= len(self.online)]
            bag = [m for m in fit if m not in self.past] if self.round > 1 else fit
            if not bag:
                bag, self.past = [m for m in fit if m != self.mode] or fit, set()
            self.mode = random.choice(bag)
            self.past = (self.past if self.round > 1 else set()) | {self.mode}
            for q in self.players:
                q.before = q.score
            self.go("intro", TIMES["intro"])
            self.push_state()
        else:
            self._open_round()

    def _open_round(self):
        if len(self.online) < LEAST[self.mode]:  # somebody left while the rule was on screen: another mode, or the end
            self.round -= 1
            self._next_round()
            return
        self.sheets, self.unsent, self.beat, self.picks = {}, [], {}, {}
        self.all({"k": "clear"})
        t = self.cfg["twist"] if self.mode in TWISTED else "none"
        self.twist = random.choice(("blind", "line", "three", "mirror")) if t == "surprise" else t
        if self.mode == "guess":
            self.order = self.online
            random.shuffle(self.order)
            self.turn = -1
            self._next_turn()
        elif self.mode in CHAINS:
            self._begin_chain()
        elif self.mode == "mole":
            self._begin_mole()
        else:
            self._begin_gallery()

    def _close_round(self):
        if self.mode in FUN:
            self._star_result()
        if self.cfg["mode"] == "medley":         # every round counts the same: 100 points for its winner, the others their share
            top = max((q.score - q.before for q in self.players), default=0)
            for q in self.players:
                q.score = q.before + (round(100 * (q.score - q.before) / top) if top > 0 else 0)

    # ------------------------------------------------------------ showing the work
    def play(self, beats):
        """Shows the beats one after another, and then comes the next round."""
        self.beats, self.picks, self.beat = beats, {}, {}
        self.all(self._voices())
        self._next_beat(2.5)

    def _voices(self):
        """Every sentence that will be read, so each computer prepares the voice before it is needed."""
        return {"k": "voices", "items": [list(b["say"]) for b in [self.beat] + self.beats if b.get("say") and b["say"][0]]}

    def _next_beat(self, extra=0):
        if not self.beats:
            self.beat = {}
            self._next_round()
            return
        b = self.beat = self.beats.pop(0)
        self.cue += 1
        self.heard = set()
        self.go(b["phase"], speech(b["say"][0]) + extra if b.get("say") else b["secs"])
        (self._enter_gallery if b["phase"] == "unveil" else self._enter_chain)(b)
        self.push_state()

    # ------------------------------------------------------------ mode 1: draw and guess
    @property
    def drawer(self):
        return self.order[self.turn]

    def _note(self, word, L):
        """The hint for whoever draws. It is in Spanish, so in English only for words that have no translation."""
        return word[2] if L == 0 or word[0] == word[1] else ""

    def _view_guess(self, p, v):
        L, ph = 0 if p.lang == "es" else 1, self.phase
        laps = self.cfg["rounds"] if self.cfg["mode"] == "guess" else 1
        v.update(turn=self.turn + 1 + len(self.order) * (self.round - 1 if laps > 1 else 0), turns=len(self.order) * laps, drawer=self.drawer.id)
        if ph == "choose" and p is self.drawer:
            v.update(options=[w[L][0] for w in self.options], notes=[self._note(w, L) for w in self.options])
        if ph == "turn_end" or (ph == "draw" and p is self.drawer):
            v.update(word=self.word[L][0], note=self._note(self.word, L))
        if ph == "turn_end":
            v["gain"] = self.gain
        if ph == "draw":
            v.update(hint="".join(c if not c.isalnum() or i in self.shown[L] else "_" for i, c in enumerate(self.word[L][0])), twist=self.twist, playing=p is self.drawer)

    def _next_turn(self):
        while True:
            self.turn += 1
            if self.turn >= len(self.order) or len(self.online) < 2:
                self._next_round()
                return
            if self.drawer.on:
                break
        self.options, self.word = three(self.cfg["sets"], self.used), None
        if self.cfg["twist"] == "surprise":
            self.twist = random.choice(("blind", "line", "three", "mirror"))
        self.go("choose", TIMES["choose"])
        self.push_state()

    def _on_pick(self, p, m):
        if self.phase == "choose" and p is self.drawer and type(m.get("i")) is int and m["i"] in (0, 1, 2):
            self._begin_draw(m["i"])

    def _begin_draw(self, i):
        self.word = self.options[i]
        self.used.add(self.word[0][0])
        self.ops, self.solved, self.gain = [], [], {}
        self.shown = [set(), set()]
        self.hints = 0
        self.guessers = [q for q in self.online if q is not self.drawer]
        self.go("draw", self.cfg["draw"])
        self.t0 = self.clock()
        self.all({"k": "ops", "ops": []})
        self.push_state()

    def _solve(self, p):
        dt = self.clock() - self.t0
        pts = round(20 + 80 * max(0, 1 - dt / self.cfg["draw"]))
        self.solved.append(p)
        self.gain[p.id] = pts
        p.stat["guess_ok"] += 1
        p.stat["guess_t"] += dt
        p.stat["guess_best"] = min(p.stat["guess_best"] or 1e9, dt)
        self.say(p.nick, "ok", p)
        self._maybe_done()
        self.push_state()

    def _end_turn(self):
        n = max(1, len(self.guessers))
        d = self.drawer
        for q in self.guessers:
            q.stat["guess_n"] += 1
        d.stat["draw_n"] += 1
        d.stat["draw_ok"] += min(1, len(self.solved) / n)
        self.gain[d.id] = round(sum(self.gain.values()) / n)
        for i, g in self.gain.items():
            self.by_id(i).score += g
        self.go("turn_end", TIMES["turn_end"])
        self.push_state()

    def _hint(self):
        """Two letters appear while the time runs."""
        f = 1 - (self.deadline - self.clock()) / self.cfg["draw"]
        if self.hints < 2 and f > (.5, .75)[self.hints] and not (self.solved and len(self.solved) == len(self.guessers)):
            self.hints += 1
            for L in (0, 1):
                free = [i for i, c in enumerate(self.word[L][0]) if c.isalnum() and i not in self.shown[L]]
                if len(free) > 2:
                    self.shown[L].add(random.choice(free))
            self.push_state()

    # ------------------------------------------------------------ end and clock
    def _finish(self):
        alone = self.duo or self.easy
        top = max((p.score for p in self.players), default=0)
        self.winners = [] if alone or not top else [p.id for p in self.players if p.score == top]
        for p in self.players if not self.easy else ():
            b = self.board.setdefault(p.token, dict(nick=p.nick, games=0, wins=0, pts=0))
            b["nick"] = p.nick
            b["games"] += 1
            b["wins"] += p.id in self.winners
            b["pts"] += p.score
        self.go("over", None)
        for p in self.online:
            p.send({"k": "result", "mode": self.cfg["mode"], "won": None if alone else p.id in self.winners, "score": p.score, "easy": self.easy,
                    "players": len(self.players), "stat": p.stat})
        self.all(self._match())
        self.push_state()

    def _match(self):
        """The same for everybody, for their profiles. Without places if nobody can win."""
        some = lambda a, n: round(100 * a / n, 1) if n else None
        alone = self.duo or self.easy
        players = []
        for p in self.players:
            s, place = p.stat, None if alone else 1 + sum(q.score > p.score for q in self.players)
            stats = {"Words guessed (%)": some(s["guess_ok"], s["guess_n"]), "Seconds to guess": round(s["guess_t"] / s["guess_ok"], 1) if s["guess_ok"] else None,
                     "Own drawings understood (%)": some(s["draw_ok"], s["draw_n"]), "Authors recognised (%)": some(s["auth_ok"], s["auth_n"]),
                     "Votes for drawings and descriptions (%)": some(s["mean_ok"], s["mean_n"]), "Chains kept (%)": some(s["link_ok"], s["link_n"]),
                     "Votes for parts of a monster": s["part_n"] or None, "Real titles found (%)": some(s["real_ok"], s["real_n"]), "People fooled": s["fool_n"] or None,
                     "Drawings recognised (%)": some(s["name_ok"], s["name_n"]), "Moles found (%)": some(s["mole_ok"], s["mole_n"]),
                     "Escapes as the mole (%)": some(s["hide_ok"], s["hide_n"]), "Stars": s["stars"] if self.cfg["mode"] != "guess" else None}
            players.append(profile.player(p.card or profile.admit(None, [], p.nick), place, None if self.easy else p.score, **{k: v for k, v in stats.items() if v is not None}))
        about = {k: v for k, v in self.cfg.items() if k not in ("mode", "sets")}
        m = profile.match("claudiorillo", __version__, ENGLISH[self.cfg["mode"]], self.began, players, ranked=not alone, **about, words=", ".join(s["en"] for s in chosen(self.cfg["sets"])))
        m["online"] = len(self.online) > 1
        return {"k": "match", "match": m, "cards": [p.card for p in self.players if p.card]}

    def tick(self):
        if self.deadline is None:
            return
        if self.phase == "draw":
            self._hint()
        if self.clock() < self.deadline:
            return
        if self.phase == "choose":
            if self.drawer.on:
                self._begin_draw(random.randrange(3))
            else:
                self._next_turn()
            return
        if self.phase in BEATS:
            self._next_beat()
            return
        {"draw": self._end_turn, "turn_end": self._next_turn, "intro": self._open_round, "page": self._next_page, "sketch": self._hang, "names": self._unveil,
         "invent": self._offer, "believe": self._truth, "truth": self._after_truth, "strokes": self._next_stroke, "accuse": self._count, "lastword": self._unmask,
         "unmask": self._next_word}[self.phase]()
