"""The rules of the game. Runs only on the server, which keeps the secrets, the clock and the points."""
import random, time
from common import profile
from . import __version__, engine
from .words import SENTENCES, near, norm, three

MODES = ("guess", "broken")
TIMES = {"choose": 15, "draw": 80, "turn_end": 7, "write": 60, "draw2": 120, "describe": 45}
STEPS = [0, 5, 5, 0, 15]        # seconds: sentence, drawing, author, description, vote (0 = until everybody has heard the voice)
REPLAY = 2                      # seconds a drawing takes to appear, however many strokes it has


def speech(text):
    """The longest wait for a sentence, in seconds. It normally ends before: when every computer says that its voice has finished."""
    return 6 + len(text) / 10


MIN_PLAYERS = {"guess": 2, "broken": 3}
MAX_OPS = 3000


class Player:
    def __init__(self, pid, token, nick, color, lang, send):
        self.id, self.token, self.nick, self.color, self.lang, self.send = pid, token, nick, color, lang, send
        self.on, self.left_at = True, 0
        self.score = 0
        self.card = None             # who they are in Claudio Party, see common/profile.py
        self.fresh()

    def fresh(self):
        self.score = 0
        self.stat = dict(guess_n=0, guess_ok=0, guess_t=0, guess_best=0, draw_n=0, draw_ok=0, auth_n=0, auth_ok=0, mean_n=0, mean_ok=0, stars=0)


class Story:
    def __init__(self, author, artist, describer):
        self.author, self.artist, self.describer = author, artist, describer
        self.text, self.lang, self.ops, self.guess, self.desc = "", author.lang, [], None, ""
        self.votes, self.stars, self.mark, self.gain = {}, set(), None, 0


class Room:
    def __init__(self, name="Claudiorillo", mode="guess", rounds=3, maxp=10, password="", host_token=None, draw=80, board=None, clock=time.monotonic):
        self.name, self.maxp, self.password, self.host_token, self.clock = name, maxp, password, host_token, clock
        self.cfg = dict(mode=mode if mode in MODES else "guess", rounds=rounds, draw=draw)
        self.board = board if board is not None else {}
        self.players, self.next_id = [], 1
        self.phase, self.deadline = "lobby", None
        self.order, self.turn, self.word, self.stories = [], 0, None, []
        self.heard = set()           # who has heard the sentence that is being read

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

    def push_state(self):
        for p in self.online:
            p.send(self.view(p))

    def view(self, p):
        host = self.host
        v = {"k": "state", "phase": self.phase, "cfg": self.cfg, "you": p.id, "host": host.id if host else 0, "name": self.name,
             "left": None if self.deadline is None else max(0, self.deadline - self.clock()),
             "min": MIN_PLAYERS[self.cfg["mode"]], "max": self.maxp,
             "players": [dict(id=q.id, nick=q.nick, color=q.color, score=q.score, on=q.on, done=self._is_done(q), elo=q.card and q.card["elo"]) for q in self.players]}
        ph = self.phase
        if ph in ("choose", "draw", "turn_end"):
            v.update(turn=self.turn + 1, turns=len(self.order), drawer=self.drawer.id)
            L = 0 if p.lang == "es" else 1
            if ph == "choose" and p is self.drawer:
                v["options"] = [w[L][0] for w in self.options]
            if ph == "turn_end" or (ph == "draw" and p is self.drawer):
                v["word"] = self.word[L][0]
            if ph == "turn_end":
                v["gain"] = self.gain
            if ph == "draw":
                v["hint"] = "".join(c if c == " " or i in self.shown[L] else "_" for i, c in enumerate(self.word[L][0]))
        elif ph in ("write", "draw2", "describe"):
            v.update(round=self.round, rounds=self.cfg["rounds"])
            s = self._story(p)
            v["playing"] = s is not None
            if s and ph == "draw2":
                v["text"] = s.text
                v["guess"] = s.guess
            if s and ph == "write":
                v["draft"] = s.text
            if s and ph == "describe":
                v["draft"] = s.desc
        elif ph == "reveal":
            s = self.stories[self.si]
            v.update(round=self.round, rounds=self.cfg["rounds"], story=self.si + 1, stories=len(self.stories), step=self.step, text=s.text, lang=s.lang)
            if self.step >= 1:
                v["artist"] = s.artist.id
            if self.step >= 2:
                v.update(author=s.author.id, guess=s.guess)
            if self.step >= 3:
                v.update(desc=s.desc, describer=s.describer.id, dlang=s.describer.lang)
            if self.step >= 4:
                vs = self._voters(s)
                v.update(voters=[q.id for q in vs], voted=len(s.votes), myvote=s.votes.get(p.id), mystar=p.id in s.stars, stars=len(s.stars), closed=s.mark is not None, mark=s.mark or 0, gain=s.gain)
        elif ph == "over":
            v.update(winners=self.winners, duo=self.duo)
        if ph in ("lobby", "over"):
            v["board"] = sorted(self.board.values(), key=lambda b: (-b["wins"], -b["pts"]))[:10]
        return v

    def _send_canvas(self, p):
        """Give someone who (re)joins the drawing they should be seeing."""
        ph = self.phase
        if ph in ("draw", "turn_end"):
            p.send({"k": "ops", "ops": self.ops})
        elif ph in ("draw2", "describe"):
            s = self._story(p)
            if s:
                p.send({"k": "ops", "ops": s.ops, "final": ph == "describe"})
        elif ph == "reveal":
            p.send(self._voices())
            p.send({"k": "ops", "ops": self.stories[self.si].ops, "final": True, "replay": 0 if self.step else REPLAY})

    def go(self, phase, secs):
        self.phase = phase
        self.deadline = None if secs is None else self.clock() + secs

    # ------------------------------------------------------------ messages from players
    def on(self, p, m):
        k = m.get("k")
        f = getattr(self, "_on_" + k, None) if isinstance(k, str) and k.isalpha() else None
        if f:
            f(p, m)

    def _on_cfg(self, p, m):
        if p is self.host and self.phase in ("lobby", "over"):
            if m.get("mode") in MODES:
                self.cfg["mode"] = m["mode"]
            if m.get("rounds") in (1, 2, 3, 4, 5):
                self.cfg["rounds"] = m["rounds"]
            if m.get("draw") in (60, 80, 100, 120, 180):
                self.cfg["draw"] = m["draw"]
            self.push_state()

    def _on_start(self, p, m):
        if p is self.host and self.phase in ("lobby", "over") and len(self.online) >= MIN_PLAYERS[self.cfg["mode"]]:
            self.players, self.began = self.online, time.time()
            for q in self.players:
                q.fresh()
            if self.cfg["mode"] == "guess":
                self.used = set()
                self.order = []
                for _ in range(self.cfg["rounds"]):
                    r = list(self.players)
                    random.shuffle(r)
                    self.order += r
                self.turn = -1
                self.duo = len(self.players) == 2
                self._next_turn()
            else:
                self.round, self.duo = 0, False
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
            g = norm(t)
            good = [norm(x) for lang in self.word for x in lang]
            if g in good:
                self._solve(p)
                return
            if any(near(g, x) for x in good):
                self.say(t, "near", p, [p])
                return
        elif self.phase == "choose" and p is self.drawer:
            return
        self.say(t, "say", p)

    def _artist_ops(self, p):
        if self.phase == "draw" and p is self.drawer:
            return self.ops
        if self.phase == "draw2" and self._story(p) and self._story(p).guess:       # first say who wrote it
            return self._story(p).ops
        return None

    def _on_op(self, p, m):
        ops = self._artist_ops(p)
        if ops is not None and len(ops) < MAX_OPS and engine.valid(m.get("o"), text_ok=False):
            ops.append(m["o"])
            if self.phase == "draw":
                self.all({"k": "op", "o": m["o"]}, p)

    def _on_undo(self, p, m):
        ops = self._artist_ops(p)
        if ops:
            ops.pop()
            if self.phase == "draw":
                self.all({"k": "undo"}, p)

    def _on_live(self, p, m):
        if self.phase == "draw" and p is self.drawer:
            h, pts = m.get("h"), m.get("p")
            if engine._pts(pts, 2000) and (h is None or engine.valid({**h, "pts": [[0, 0]]} if isinstance(h, dict) else None, False)):
                self.all({"k": "live", "h": h, "p": pts}, p)

    # ------------------------------------------------------------ mode 1: draw and guess
    @property
    def drawer(self):
        return self.order[self.turn]

    def _next_turn(self):
        while True:
            self.turn += 1
            if self.turn >= len(self.order) or len(self.online) < 2:
                self._finish()
                return
            if self.drawer.on:
                break
        self.options, self.word = three(self.used), None
        self.go("choose", TIMES["choose"])
        self.push_state()

    def _on_pick(self, p, m):
        if self.phase == "choose" and p is self.drawer and m.get("i") in (0, 1, 2):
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

    # ------------------------------------------------------------ mode 2: broken sentence
    def _story(self, p):
        role = {"write": "author", "draw2": "artist", "describe": "describer"}.get(self.phase)
        return next((s for s in self.stories if role and getattr(s, role) is p), None)

    def _next_round(self):
        if self.round >= self.cfg["rounds"] or len(self.online) < 3:
            self._finish()
            return
        self.round += 1
        o = self.online
        random.shuffle(o)
        n = len(o)
        self.stories = [Story(o[i], o[(i + 1) % n], o[(i + 2) % n]) for i in range(n)]
        random.shuffle(self.stories)
        self.done = set()
        self.go("write", TIMES["write"])
        self.push_state()

    def _on_draft(self, p, m):
        """Text as it is typed, so nothing is lost when time runs out."""
        s, t = self._story(p), m.get("t")
        if s and isinstance(t, str) and self.phase in ("write", "describe"):
            t = " ".join(t.split())[:90]
            if self.phase == "write":
                s.text = t
            else:
                s.desc = t

    def _on_author(self, p, m):
        s, q = self._story(p), self.by_id(m.get("i"))
        if s and self.phase == "draw2" and q and q is not p:
            s.guess = q.id
            self.push_state()

    def _on_done(self, p, m):
        s = self._story(p)
        if not s:
            return
        if m.get("v", True):
            if (self.phase == "write" and not s.text) or (self.phase == "describe" and not s.desc) or (self.phase == "draw2" and not s.guess):
                return
            self.done.add(p.id)
        else:
            self.done.discard(p.id)
        self._maybe_done()
        self.push_state()

    def _is_done(self, p):
        if self.phase in ("write", "draw2", "describe"):
            return p.id in self.done or self._story(p) is None
        if self.phase == "draw":
            return p in self.solved
        return False

    def _maybe_done(self):
        """Move on early when nobody is left to wait for."""
        now = self.clock()
        if self.phase == "draw":
            if all(q in self.solved for q in self.guessers if q.on):
                self.deadline = min(self.deadline, now + .5)
            elif not self.drawer.on:
                self.deadline = min(self.deadline, now + 60)
        elif self.phase in ("write", "draw2", "describe"):
            if self.online and all(self._is_done(q) for q in self.online):
                self.deadline = min(self.deadline, now + .3)
        elif self.phase == "reveal" and self.online:
            s = self.stories[self.si]
            if self.step in (0, 3):
                if all(q.id in self.heard for q in self.online):
                    self.deadline = min(self.deadline, now + .15)
            elif self.step == 4 and s.mark is None and all(q.id in s.votes for q in self._voters(s)):
                self.deadline = min(self.deadline, now + 4)

    def _on_heard(self, p, m):
        """The voice of this computer has finished. The next step comes when that is so for everybody."""
        if self.phase == "reveal" and self.step in (0, 3) and m.get("s") == [self.round, self.si + 1, self.step]:
            self.heard.add(p.id)
            self._maybe_done()

    def _advance(self):
        self.done = set()
        if self.phase == "write":
            pool = {k: random.sample(v, len(v)) for k, v in SENTENCES.items()}
            for i, s in enumerate(self.stories):
                s.lang = s.author.lang
                s.text = s.text or pool[s.lang][i % len(pool[s.lang])]
            self.go("draw2", max(TIMES["draw2"], self.cfg["draw"]))
            self.all({"k": "ops", "ops": []})
        elif self.phase == "draw2":
            self.go("describe", TIMES["describe"])
            for q in self.online:
                self._send_canvas(q)
        else:
            self.si = 0
            self.all(self._voices())
            self._open_story(2.5)
        self.push_state()

    def _voices(self):
        """Every sentence of the round, so each computer prepares the voice before it is needed."""
        return {"k": "voices", "items": [x for s in self.stories for x in ([s.text, s.lang], [s.desc, s.describer.lang]) if x[0]]}

    def _open_story(self, extra=0):
        """Read the sentence. The drawing travels now, so it is ready when its moment comes."""
        s = self.stories[self.si]
        self.step, self.heard = 0, set()
        self.go("reveal", speech(s.text) + extra)
        self.all({"k": "ops", "ops": s.ops, "final": True, "replay": REPLAY})

    def _voters(self, s):
        if len(self.stories) == 3:
            return self.online
        return [q for q in self.online if q is not s.artist and q is not s.describer]

    def _on_vote(self, p, m):
        if self.phase != "reveal" or self.step != 4:
            return
        s = self.stories[self.si]
        if s.mark is not None:
            return
        if m.get("star") is not None and p is not s.artist:
            (s.stars.add if m["star"] else s.stars.discard)(p.id)
        if type(m.get("v")) is int and 1 <= m["v"] <= 5 and p in self._voters(s):
            s.votes[p.id] = m["v"]
            self._maybe_done()
        self.push_state()

    def _on_next(self, p, m):
        if p is self.host and self.phase == "reveal" and not (self.step == 4 and self.stories[self.si].mark is None):    # nobody skips the vote
            self.deadline = self.clock()

    def _next_step(self):
        s = self.stories[self.si]
        if self.step == 4 and s.mark is None:
            self._score(s)
            self.go("reveal", 4)
            self.push_state()
            return
        self.step += 1
        self.heard = set()
        if self.step > 4:
            self.si += 1
            if self.si >= len(self.stories):
                self._next_round()
            else:
                self._open_story()
                self.push_state()
            return
        self.go("reveal", STEPS[self.step] or speech(s.desc))
        if self.step == 2 and s.guess == s.author.id:
            s.artist.score += 50
        self.push_state()

    def _score(self, s):
        """The average mark, 1 to 5, gives 0 to 100 points: 1 is 0, 3 is 50 and 5 is 100."""
        s.mark = sum(s.votes.values()) / len(s.votes) if s.votes else 0
        share = (s.mark - 1) / 4 if s.votes else 0
        s.gain = round(100 * share)
        s.artist.score += s.gain
        s.describer.score += s.gain
        s.artist.score += 25 * len(s.stars)
        s.artist.stat["stars"] += len(s.stars)
        if s.guess:
            s.artist.stat["auth_n"] += 1
            s.artist.stat["auth_ok"] += s.guess == s.author.id
        if s.votes:
            for q in (s.artist, s.describer):
                q.stat["mean_n"] += 1
                q.stat["mean_ok"] += share

    # ------------------------------------------------------------ end and clock
    def _finish(self):
        top = max((p.score for p in self.players), default=0)
        self.winners = [] if self.duo or not top else [p.id for p in self.players if p.score == top]
        for p in self.players:
            b = self.board.setdefault(p.token, dict(nick=p.nick, games=0, wins=0, pts=0))
            b["nick"] = p.nick
            b["games"] += 1
            b["wins"] += p.id in self.winners
            b["pts"] += p.score
        self.go("over", None)
        for p in self.online:
            p.send({"k": "result", "mode": self.cfg["mode"], "won": None if self.duo else p.id in self.winners, "score": p.score,
                    "players": len(self.players), "stat": p.stat})
        self.all(self._match())
        self.push_state()

    def _match(self):
        """The same for everybody, for their profiles. Two people who draw for each other play together: no places then."""
        some = lambda a, n: round(100 * a / n, 1) if n else None
        players = []
        for p in self.players:
            s, place = p.stat, None if self.duo else 1 + sum(q.score > p.score for q in self.players)
            stats = {"Words guessed (%)": some(s["guess_ok"], s["guess_n"]), "Seconds to guess": round(s["guess_t"] / s["guess_ok"], 1) if s["guess_ok"] else None,
                     "Own drawings understood (%)": some(s["draw_ok"], s["draw_n"]), "Authors recognised (%)": some(s["auth_ok"], s["auth_n"]),
                     "Votes for drawings and descriptions (%)": some(s["mean_ok"], s["mean_n"]), "Stars": s["stars"] if self.cfg["mode"] == "broken" else None}
            players.append(profile.player(p.card or profile.admit(None, [], p.nick), place, p.score, **{k: v for k, v in stats.items() if v is not None}))
        m = profile.match("claudiorillo", __version__, {"guess": "Draw and guess", "broken": "Broken sentence"}[self.cfg["mode"]], self.began, players,
                          ranked=not self.duo, rounds=self.cfg["rounds"], draw=self.cfg["draw"])
        m["online"] = len(self.online) > 1
        return {"k": "match", "match": m, "cards": [p.card for p in self.players if p.card]}

    def tick(self):
        if self.deadline is None:
            return
        now = self.clock()
        if self.phase == "draw":
            f = 1 - (self.deadline - now) / self.cfg["draw"]
            if self.hints < 2 and f > (.5, .75)[self.hints] and not (self.solved and len(self.solved) == len(self.guessers)):
                self.hints += 1
                for L in (0, 1):
                    w = self.word[L][0]
                    free = [i for i, c in enumerate(w) if c != " " and i not in self.shown[L]]
                    if len(free) > 2:
                        self.shown[L].add(random.choice(free))
                self.push_state()
        if now < self.deadline:
            return
        if self.phase == "choose":
            if self.drawer.on:
                self._begin_draw(random.randrange(3))
            else:
                self._next_turn()
        elif self.phase == "draw":
            self._end_turn()
        elif self.phase == "turn_end":
            self._next_turn()
        elif self.phase in ("write", "draw2", "describe"):
            self._advance()
        elif self.phase == "reveal":
            self._next_step()
