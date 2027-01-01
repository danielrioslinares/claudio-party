"""One song that is played on several PCs.

Every PC builds the same game from the same chance, with all players in it, but judges only its own. The others are guests
in its Play: 20 times a second their PC tells where the ship is, which blocks were caught, and what the stack looks like.
So nobody waits for the network to catch a block, and what is seen of the others is a moment old, no more.

Only what concerns everybody needs an agreement: thunder, the clock, the arrows and the waves (every PC says who took the
block), the health of the boss, and the bomb, which is always with one PC that decides about it.

Players have a number that is the same on every PC (`everybody`), and a place in the lists of Play, own players first.
"""
import collections
import time

import numpy as np

from . import chart
from .crew import Seat
from .stack import STONE, WHITE, Block
from .vector import QUIET
from .wire import clock

OFTEN, SELDOM = 1 / 20, 1.0                      # seconds between two messages about the ships, and about the bars in the map
LATER = 1.2                                      # how much later a part at another speed begins, so that all PCs can agree on it
PATIENCE = 45.0                                  # seconds to wait at most for the results of PCs that are still there
STATES = {"caught": "c", "missed": "m", "gone": "g", "holding": "h"}
LONG = {v: k for k, v in STATES.items()}
ALLOWED = {"drums", "bass", "vocals", "piano", "other", WHITE, STONE, "grey"}


class Shared:
    def __init__(self, session, start):
        """start: what Host.start made."""
        self.session, self.start, self.game = session, start, None
        everybody = start["players"]
        self.pcs = {n for n, _ in everybody}
        self.order = [g for g, (n, _) in enumerate(everybody) if n == session.me] + [g for g, (n, _) in enumerate(everybody) if n != session.me]
        self.place = {g: k for k, g in enumerate(self.order)}
        self.owner = [everybody[g][0] for g in self.order]                        # the PC of each place
        self.own = sum(n == session.me for n in self.owner)
        self.waiting, self.loaded, self.told, self.set, self.at = True, False, False, False, None  # until the host says when it begins
        self.resume, self.by = None, ""
        self.left = set()                                                         # places whose PC is gone
        self.votes, self.mine, self.done = collections.defaultdict(dict), {}, set()
        self.sent = [{} for _ in range(self.own)]
        self.told_at, self.bars_at, self.aims = -9.0, -9.0, {}
        self.words = 0.0
        self.ended, self.results, self.final, self.early = None, None, None, None
        session.play = self

    # ------------------------------------------------------------------ putting it together
    def seats(self, own):
        """Everybody, in the common order. own: the players at this PC."""
        own, found = iter(own), []
        for g, (n, about) in enumerate(self.start["players"]):
            if n == self.session.me:
                seat = next(own)
                seat.level, seat.bundle = about["level"], tuple(about["bundle"])          # in the same order as everywhere
            else:
                seat = Seat(about["keyboard"], None)
                seat.name, seat.character, seat.level, seat.bundle, seat.x = about["name"], about["character"], about["level"], tuple(about["bundle"]), 0.5
            seat.number = g
            found.append(seat)
        return found

    def sort(self, seats, parts):
        """From the common order to the own players first."""
        teams = {id(b.team): b.team for p in parts for b in p.boxes if b.team}
        for team in teams.values():
            team[:] = [team[g] for g in self.order]
        for g, seat in enumerate(seats):
            if self.place[g] >= self.own:
                seat.keyboard = False                        # the ship simply is where the other PC says
        return [seats[g] for g in self.order], [parts[g] for g in self.order]

    def begin(self, at):
        self.at = at

    @property
    def due(self):
        """How many seconds ago it should have begun, on the host's clock, or None as long as nobody knows."""
        return None if self.at is None else self.session.now() - self.at

    # ------------------------------------------------------------------ what goes out
    def tell(self, message):
        self.session.game(message)

    def tick(self, now, seconds):
        """Once in every picture."""
        game = self.game
        for k, x in self.aims.items():
            seat = game.seats[k]
            before = seat.x
            seat.x += (x - seat.x) * min(1.0, 22 * seconds)
            seat.lean = (seat.lean + (seat.x - before) * 9) * max(0.0, 1 - 14 * seconds)
        for k in range(self.own, len(game.seats)):
            boxes, first = game.parts[k].boxes, game.first[k]
            for i in range(first, min(len(boxes), first + 12)):                    # nothing was heard about it: it is long past
                if boxes[i].state in ("coming", "holding") and boxes[i].time + boxes[i].hold < now - 1.5:
                    self.settle(k, i, "g", 0.16)
            while game.first[k] < len(boxes) and boxes[game.first[k]].state in ("caught", "missed", "gone"):
                game.first[k] += 1
        if clock() - self.told_at >= OFTEN:
            self.told_at = clock()
            bars = clock() - self.bars_at >= SELDOM
            self.bars_at = clock() if bars else self.bars_at
            self.tell({"k": "s", "p": [self.about(k, bars) for k in range(self.own)]})

    def about(self, k, bars=False):
        """What has changed for one of the own players."""
        game, sent = self.game, self.sent[k]
        tally, wall, found = game.tallies[k], game.wall, {"g": self.order[k], "x": round(float(game.seats[k].x), 4)}
        boxes, first = game.parts[k].boxes, sent.get("first", 0)
        states, alpha, news = sent.setdefault("states", {}), game.looks[k]["alpha"], []
        for i in range(first, min(len(boxes), max(game.first[k], first) + 14)):
            state = STATES.get(boxes[i].state)
            on = state == "h" and bool(boxes[i].path is None or boxes[i].on)
            if state and states.get(i) != (state, on):
                states[i] = state, on
                news.append([i, state, 1 if on else round(float(alpha[i]), 2)])
        while first < len(boxes) and states.get(first, ("", 0))[0] in ("c", "m", "g"):
            del states[first]
            first += 1
        sent["first"] = first
        if news:
            found["d"] = news
        now = {"s": int(tally.score), "r": wall.run[k], "u": round(float(tally.until), 2), "l": round(float(wall.until[k]), 2), "c": [int(v) for v in tally.colour],
               "b": [[[b.track, b.units, int(b.half)] for b in pile] for pile in wall.piles(k)]}
        for name, value in now.items():
            if sent.get(name) != value:
                sent[name] = found[name] = value
        if bars:
            found["m"] = [int(v) for v in tally.parts]
        words = [w for w in game.words if w[1] == k and w[0] > sent.get("words", -9.0)]
        if words:
            sent["words"] = max(w[0] for w in words)
            found["w"] = [[w[2], [int(v) for v in w[3]], round(float(w[4]), 2), round(float(w[5]), 2)] for w in words[-4:]]
        memes = [m for m in game.memes if m[1] == k and m[0] > sent.get("memes", -9.0)]
        if memes:
            sent["memes"] = max(m[0] for m in memes)
            found["f"] = int(memes[-1][2])
        return found

    # ------------------------------------------------------------------ what comes in
    def receive(self, pc, m):
        """Something from another PC. What does not make sense is left out."""
        try:
            {"s": self._ships, "v": self._vote, "h": self._hit, "p": self._bomb, "b": self._bomb_block}[m["k"]](pc, m)
        except (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError):
            pass

    def _of(self, pc, g):
        """The place of a player that this PC may talk about."""
        k = self.place[g]
        if self.owner[k] != pc or k < self.own:
            raise ValueError("not its player")
        return k

    def _ships(self, pc, m):
        game = self.game
        for p in m["p"]:
            k = self._of(pc, p["g"])
            tally, wall, now = game.tallies[k], game.wall, game.now
            self.aims[k] = min(1.0, max(0.0, float(p["x"])))
            for i, state, much in p.get("d", ()):
                self.settle(k, int(i), state, float(much))
            if "s" in p:
                tally.score = float(p["s"])
            if "r" in p:
                wall.run[k] = max(0, int(p["r"]))
            if "u" in p:
                tally.until = float(p["u"])
            if "l" in p:
                wall.until[k] = float(p["l"])
            if "c" in p:
                tally.colour = np.array([min(255, max(0, int(v))) for v in p["c"][:3]], np.float32)
            if "b" in p:
                self._stack(k, p["b"])
            if "m" in p and len(p["m"]) == len(tally.parts):
                tally.parts[:] = [max(0, int(v)) for v in p["m"]]
            for text, rgb, lane, row in p.get("w", ())[:4]:
                game.words.append((now, k, str(text)[:24], tuple(min(255, max(0, int(v))) for v in rgb[:3]), float(lane), float(row)))
            if "f" in p:
                game.memes.append((now, k, int(p["f"])))

    def settle(self, k, i, state, much):
        """A block of another player was caught, missed, or is being held."""
        game = self.game
        if not 0 <= i < len(game.parts[k].boxes):
            return
        box, look = game.parts[k].boxes[i], game.looks[k]
        before, box.state = box.state, LONG[state]
        box.on = look["holding"][i] = state == "h" and much > 0
        if state != "h":
            look["alpha"][i] = min(1.0, max(0.0, much))
        if (state == "h" and before == "coming") or state == "c" and before != "holding":
            game.popped[k] = game.now
            game.bursts.append((game.now, k, box.x, box.w, look["rgb"][i]))
        if box.path and state == "h" and before == "coming":
            box.held = 1e-9

    def _stack(self, k, piles):
        wall = self.game.wall
        for n, pile in enumerate(piles[:wall.columns[k]]):
            lane, row, made = wall.first[k] + n, 0, []
            old = wall.lanes[lane]
            for at, (track, units, half) in enumerate(pile[:12]):
                if track not in ALLOWED:
                    raise ValueError(track)
                same = old[at] if at < len(old) and (old[at].track, old[at].units) == (track, int(units)) else None
                made.append(same or Block(track, min(3, max(1, int(units))), row, float(row if at < len(old) else 8), bool(half)))
                made[-1].row = row
                row += made[-1].units
            wall.lanes[lane] = made

    # ------------------------------------------------------------------ agreements
    def present(self):
        """The PCs that still play."""
        return {n for k, n in enumerate(self.owner) if k not in self.left}

    def vote(self, box, takers):
        """A block for everybody has passed on this PC. takers: the own players who took it."""
        key = f"{box.track} {box.time:.2f}"
        self.mine[key] = box, takers
        self.votes[key][self.session.me] = len(takers), self.own
        self.tell({"k": "v", "key": key, "n": len(takers), "of": self.own})
        self.decide(key)

    def _vote(self, pc, m):
        key = str(m["key"])[:40]
        self.votes[key][pc] = int(m["n"]), int(m["of"])
        self.decide(key)

    def decide(self, key):
        if key not in self.mine or key in self.done:         # it has not come by here yet
            return
        (box, takers), game, now = self.mine[key], self.game, self.game.now
        votes = self.votes[key]
        complete = self.present() <= set(votes)
        everybody, anybody = complete and all(n >= of for n, of in votes.values()), any(n for n, _ in votes.values())
        if box.track in (chart.FAST, chart.ECHO):
            if anybody:
                self.done.add(key)
                plan = next((p for p in game.plans if p.block == box.time), None)
                if plan and now < plan.start + 1.0:
                    game.bend(plan, now)
        elif box.track == chart.SLOW:
            if everybody:
                self.done.add(key)
                if now < game.plans[0].start + 1.0:
                    game.bend(game.plans[0], now)
            elif complete:
                self.done.add(key)
                if anybody:
                    for k in range(len(game.seats)):
                        game.say(k, "All or nothing", colour=QUIET)
        elif anybody if game.versus else everybody:          # thunder
            self.done.add(key)
            game.strike(takers, box.gift, now)

    def _hit(self, pc, m):
        """Another PC cleared a group: that hurts the boss too."""
        boss = self.game.boss
        if boss and boss.hit(min(200, max(0, int(m["n"]))), self.game.now):
            self.game.beaten(self.game.now)

    # ------------------------------------------------------------------ the bomb
    def pass_bomb(self, k, why):
        potato = self.game.potato
        self.tell({"k": "p", "to": self.order[k], "until": potato.until, "whole": potato.whole, "why": why})

    def _bomb(self, pc, m):
        potato, why = self.game.potato, m["why"]
        potato.arrives(self.place[m["to"]], float(m["until"]), max(1.0, float(m["whole"])), why if why in ("light", "toss", "boom") else "light")

    def show_bomb(self, i):
        self.tell({"k": "b", "g": self.order[self.game.potato.player], "i": i})

    def _bomb_block(self, pc, m):
        k = self._of(pc, m["g"])
        self.game.potato.is_block(k, int(m["i"]))

    # ------------------------------------------------------------------ pauses and people who leave
    def pause(self, on, by=""):
        self.by, self.resume = by, None
        if self.game.band and not self.waiting and not self.game.paused:
            self.game.hold(True)

    def go_on(self, at):
        self.resume = at

    def gone(self, pc):
        """The players of a PC are not there any more. The others play on."""
        for k, n in enumerate(self.owner):
            if n == pc and k not in self.left:
                self.left.add(k)
                seat = self.game.seats[k] if self.game else None
                if seat:
                    self.game.tell(f"{seat.called(k)} left the game")
        if self.game:
            for key in list(self.mine):
                self.decide(key)
            if self.game.potato and self.game.potato.player in self.left and self.leads():
                self.game.potato.light(self.game.now, self.game.potato.somebody())

    def leads(self):
        """Whether this PC looks after what nobody else does."""
        return self.session.me == min(self.present())

    def lost(self):
        """The host is gone: the players here go on alone."""
        for pc in self.pcs - {self.session.me}:
            self.gone(pc)
        self.tell = lambda message: None
        if self.game and self.game.paused:
            self.resume = self.session.now()

    # ------------------------------------------------------------------ the end
    def end(self, record):
        """The song is over here. record: what the history would keep of the players at this PC."""
        self.ended, self.results = clock(), record
        session = self.session
        if session.host:
            session.pcs[0].result = record["players"]
        else:
            session.send({"t": "result", "players": record["players"]})
            if self.early:
                self.record(*self.early)

    def gather(self):
        """The host puts all results together and sends them to everybody. Whoever waits too long keeps what is there."""
        if self.ended is None or self.final:
            return
        session, late = self.session, clock() - self.ended
        if session.host:
            missing = [n for n in self.present() if session.pcs.get(n) is None or session.pcs[n].result is None]
            if missing and late < PATIENCE:
                return
            players, pcs = [], []
            for n in sorted(self.present() - set(missing)):
                players += session.pcs[n].result
                pcs += [n] * len(session.pcs[n].result)
            when = self.results["when"]
            session.tell({"t": "record", "players": players, "pcs": pcs, "when": when})
            self.record(players, pcs, when)
        elif late > PATIENCE + 4 or session.closed:
            self.record(self.results["players"], [session.me] * len(self.results["players"]), self.results["when"])

    def record(self, players, pcs, when):
        """Everybody keeps the same line in the history, with one id, so that copies of it are not counted twice."""
        if self.final or self.results is None:
            if self.results is None:                         # the host was faster: it waits until this song is over here too
                self.early = players, pcs, when
            return
        me = self.session.me
        if me not in pcs:                                    # too late for the others, but the players here are never left out
            both = sorted([*zip(pcs, players), *((me, p) for p in self.results["players"])], key=lambda one: one[0])
            pcs, players = [n for n, _ in both], [p for _, p in both]
        cut = len(players) < len(self.start["players"])
        self.final = {**self.results, "when": when, "id": self.start["id"], "online": len(self.pcs), "cut": cut,
                      "players": [{**p, "pc": n} for p, n in zip(players, pcs)]}
