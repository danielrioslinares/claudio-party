"""Cluno rules. No network, no drawing: just the game, so it can be tested alone."""
import collections
import random
import time

COLOURS = ("red", "blue", "gold", "green")
MAX_PLAYERS = 32
START_HAND = 7
CAUGHT = 4            # cards for a cheater who is caught, plus one for every card they dodged
WRONG = 2             # cards for a wrong accusation
SLOW = 2              # cards for whoever is the last to touch a J
TOUCH_TIME = 10.0     # to touch it. Everybody who has not by then counts as last
LAG = 0.5             # the slowest connection that is made up for when comparing who touched it first
VERDICT_TIME = 10.0   # last chance to accuse whoever played their last card
TURN_TIME = 60.0
TAKE_TIME = 20.0      # to take the cards you owe; then the game hands over the rest
MIN_RISK = 8.0        # a cheat can be called for at least this long, even if your turn comes before
LATE = 5.0            # accusing somebody who was caught this recently costs nothing

# Chances of each kind of card that is not just a number. The host can ban any of them; the rest are numbers.
CHANCES = {"rev": .05, "skip": .05, "+1": .011, "+2": .022, "+3": .011, "+4": .0055, "+5": .0055, "wild": .055, "wild+4": .015, "j": .02}
PLAYING = ("play", "touch", "verdict")
# What a player is told about everybody's cheating when the round is over, in this order
CHEATS = ("Times peeked", "Cards hidden", "Wrong cards played", "Times they took too few", "Cheats caught")


def random_card(rng=random, banned=()):
    """There is no deck. Every card is invented on the spot."""
    luck, kind = rng.random(), "number"
    for name, chance in CHANCES.items():
        if name not in banned:
            luck -= chance
            if luck < 0:
                kind = name
                break
    if kind[:4] == "wild":
        return {"c": "wild", "v": kind[4:] or "?"}
    card = {"c": rng.choice(COLOURS), "v": str(rng.randint(0, 9)) if kind in ("number", "j") else kind}
    if kind == "j":
        card["j"] = True           # a normal number, but everybody has to touch it
    return card


def is_legal(card, top):
    """Legal = same colour, or same number/symbol, or a wild card.
    `top` carries "col": the colour in force (chosen by the player for a wild)."""
    return card["c"] == "wild" or card["c"] == top["col"] or card["v"] == top["v"]


class Player:
    def __init__(self, pid, name, look=None, bot=False):
        self.id, self.name, self.look, self.bot = pid, name, look, bot
        self.away = False          # human who lost connection; the computer plays for them
        self.wins = 0
        self.card = None           # who they are in Claudio Party, see common/profile.py
        self.reset()

    def reset(self):
        self.hand = []
        self.cheats = []           # what they could be caught for: [text, when, cards dodged, turn came?]
        self.owe = self.took = 0   # cards they must take, and how many they have taken of those
        self.due = 0.0             # when the game hands over the rest
        self.called = False        # the others know that this is their last card
        self.caught_at = -1e9
        self.count = collections.Counter()         # what they did in this round, for their statistics


class Game:
    def __init__(self, rng=None, clock=time.monotonic):
        self.rng, self.clock = rng or random, clock
        self.players = []          # seating order, clockwise
        self.phase = "lobby"       # lobby, play, touch (a J was played), verdict, over
        self.banned = []           # kinds of cards that do not appear, see CHANCES
        self.race = None           # after a J: who has touched it, and how fast
        self.pile = []
        self.dir = 1
        self.cur = None            # player object whose turn it is
        self.last = None           # player who had the turn before
        self.attack = 0            # how many of the cards `cur` owes come from +N cards (0: normal turn)
        self.open = False          # can `cur` still answer them with another +N?
        self.drawn = False
        self.deadline = 0.0
        self.winner = None
        self.pending = None
        self.turns = 0
        self.turned = 0.0          # when the turn began
        self.fx = []               # public things that happened, for animation
        self._ids = 0

    # ---- people
    def get(self, pid):
        return next((p for p in self.players if p.id == pid), None)

    def add(self, name, look=None, bot=False):
        if len(self.players) >= MAX_PLAYERS:
            return None
        self._ids += 1
        p = Player(self._ids, name, look, bot)
        self.players.append(p)
        if self.phase in PLAYING:
            self.give(p, START_HAND, show=False)
        return p

    def remove(self, p):
        if p not in self.players:
            return
        if self.phase == "verdict" and p is self.winner:
            self.phase, self.winner = "over", None
        if p is self.cur and len(self.players) > 1:
            if self.phase == "touch":          # without whoever played the J, the game just goes on
                self.phase, self.race = "play", None
            self.advance()
        self.players.remove(p)
        if self.race:
            self.race["left"] = [q for q in self.race["left"] if q is not p]
            if len(self.race["left"]) < 2:
                self.deadline = min(self.deadline, self.clock() + LAG)
        if self.last is p:
            self.last = None
        if len(self.players) < 2 and self.phase in PLAYING:
            self.phase, self.winner, self.cur, self.race = "over", None, None, None

    def around(self, p, steps):
        i = self.players.index(p)
        return self.players[(i + steps) % len(self.players)]

    def neighbours(self, p):
        return [q for q in (self.around(p, 1), self.around(p, -1)) if q is not p]

    # ---- helpers
    def emit(self, k, **kw):
        self.fx.append(dict(kw, k=k))

    def new_card(self):
        c = random_card(self.rng, self.banned)
        self._ids += 1
        c["id"] = self._ids
        return c

    def give(self, p, n, show=True):
        if n <= 0:
            return
        p.hand += [self.new_card() for _ in range(n)]
        p.count["Cards drawn"] += n if show else 0
        p.called = False
        if show:
            self.emit("draw", p=p.id, n=n)

    def announce(self, p):
        """CLUNO! Everybody gets to know that this is their last card, without anybody pressing anything. Not at once
        if they got there by hiding a card: that would give it away. Then it is said when their turn comes."""
        if len(p.hand) != 1:
            p.called = False
        elif not p.called:
            p.called = True
            self.emit("say", p=p.id, text="CLUNO!")

    def charge(self, p, n):
        """p must take n more cards, one by one, at their own risk."""
        p.owe += n
        p.due = self.clock() + TAKE_TIME
        p.count["Cards they had to take"] += n

    def cheat(self, p, text, kind, dodged=0):
        """kind: one of CHEATS"""
        p.cheats.append([text, self.clock(), dodged, False])
        p.count["Cheats tried"] += 1
        p.count[kind] += 1
        p.count["Cards made to disappear"] += dodged

    def live_cheats(self, p):
        """Those that can still be called."""
        p.cheats = [c for c in p.cheats if not c[3] or self.clock() - c[1] < MIN_RISK]
        return p.cheats

    def ban(self, kinds):
        """The host decides, before a round, which cards do not appear."""
        if self.phase in PLAYING or not isinstance(kinds, (list, tuple)):
            return False
        self.banned = [k for k in CHANCES if k in kinds]
        return True

    # ---- flow
    def start(self):
        if len(self.players) < 2 or self.phase in PLAYING:
            return False
        self.players = [p for p in self.players if not p.away]
        if len(self.players) < 2:
            return False
        for p in self.players:
            p.reset()
            self.give(p, START_HAND, show=False)
        while True:
            c = self.new_card()
            if c["v"].isdigit() and "j" not in c:
                break
        c["col"] = c["c"]
        self.pile, self.dir, self.winner, self.pending, self.race = [c], 1, None, None, None
        self.phase, self.last, self.cur = "play", None, None
        self.begin(self.rng.choice(self.players))
        return True

    def begin(self, p):
        """p's turn starts. What p did before is forgiven: they got away with it.
        (Unless it is too recent, or nobody else had a turn in between.)"""
        if self.last is not p:
            for c in p.cheats:
                c[3] = True
        self.turn_over()
        self.cur, self.attack, self.open, self.drawn = p, 0, False, False
        self.deadline = self.clock() + TURN_TIME
        self.turns += 1
        self.announce(p)

    def turn_over(self):
        if self.cur:
            self.cur.count["Turns"] += 1
            self.cur.count["Seconds"] += self.clock() - self.turned
        self.turned = self.clock()

    def advance(self, skip=False):
        self.last = self.cur
        self.begin(self.around(self.cur, self.dir * (2 if skip else 1)))

    def effects(self, card, stack=0):
        """stack: cards that the player was attacked with and has just passed on."""
        v = card["v"]
        if v == "rev":
            self.dir = -self.dir
            self.advance(skip=len(self.players) == 2)
        elif v == "skip":
            self.advance(skip=True)
        elif v[0] == "+":
            self.turn_over()
            self.last, self.cur = self.cur, self.around(self.cur, self.dir)
            self.attack, self.open, self.drawn = stack + int(v), True, False
            self.charge(self.cur, self.attack)
            self.turns += 1
            self.announce(self.cur)
        else:
            self.advance()

    def settled(self, p):
        """p has finished taking cards, honestly or not. After an attack that also ends the turn."""
        p.owe = p.took = 0
        if not p.hand:
            self.give(p, 1)                    # nobody wins like this
        if p is self.cur and self.phase == "play":
            if self.attack:
                self.begin(self.around(p, self.dir))
            else:
                self.deadline = max(self.deadline, self.clock() + 15)

    # ---- what a player can do. Each returns True if it was allowed.
    def play(self, p, card_id, colour=None):
        if self.phase != "play" or p is not self.cur:
            return False
        card = next((c for c in p.hand if c["id"] == card_id), None)
        if not card or (card["c"] == "wild" and colour not in COLOURS):
            return False
        rest = p.owe - self.attack             # what they owe for other reasons
        if self.attack:
            if not self.open or card["v"][0] != "+" or (rest and len(p.hand) == 1):
                return False
        elif rest:
            return False                       # first take what you owe
        stack, p.owe, self.attack = self.attack, rest, 0
        if not is_legal(card, self.pile[-1]):
            self.cheat(p, "played an illegal card", "Wrong cards played")
        p.hand.remove(card)
        p.count["Cards played"] += 1
        p.count["Wild cards played"] += card["c"] == "wild"
        p.count["+ cards played"] += card["v"][0] == "+"
        p.count["Attacks passed on"] += stack > 0
        card["col"] = colour if card["c"] == "wild" else card["c"]
        self.pile = self.pile[-5:] + [card]
        self.emit("play", p=p.id)
        self.announce(p)
        if "j" in card:
            p.count["J cards played"] += 1
            self.phase, self.race = "touch", {"card": card, "from": self.clock(), "left": list(self.players), "took": {}}
            self.deadline = self.clock() + TOUCH_TIME
        else:
            self.played(p, card, stack)
        return True

    def played(self, p, card, stack=0):
        """The card is on the pile, and if it was a J, everybody has touched it."""
        if not p.hand and not p.owe:
            # Everybody gets a moment to object, cheat or no cheat.
            self.phase, self.winner, self.pending = "verdict", p, (card, stack)
            self.deadline = self.clock() + VERDICT_TIME
        else:
            self.effects(card, stack)

    def touch(self, p, seconds=None):
        """p touches the J. seconds: how long that took, as their own PC saw it. Without it, whoever has the slowest
        connection would always be the last. It is believed within reason."""
        if self.phase != "touch" or p not in self.race["left"]:
            return False
        now, race = self.clock(), self.race
        took = now - race["from"]
        if isinstance(seconds, (int, float)) and not isinstance(seconds, bool) and seconds >= 0:
            took = min(took, max(took - LAG, seconds))
        race["left"].remove(p)
        race["took"][p] = took
        p.count["J cards touched"] += 1
        p.count["Seconds to touch a J"] += took
        self.emit("touch", p=p.id)
        if not race["left"]:
            self.touched()
        elif len(race["left"]) == 1:           # decided, unless their click is still on its way
            self.deadline = min(self.deadline, now + LAG)
        return True

    def touched(self):
        """The last one takes SLOW cards, and the game goes on."""
        race, self.race, self.phase = self.race, None, "play"
        took = {p: s for p, s in race["took"].items() if p in self.players}
        last = race["left"] or [max(took, key=took.get)]
        for p in last:
            self.charge(p, SLOW)
            p.count["Last to touch a J"] += 1
        self.emit("slow", who=[p.id for p in last], n=SLOW, s=round(took[last[0]], 2) if last[0] in took else None)
        self.played(self.cur, race["card"])

    def draw(self, p):
        if self.phase != "play" or p is not self.cur or self.drawn or p.owe:
            return False
        self.give(p, 1)
        self.drawn = True
        return True

    def pass_turn(self, p):
        if self.phase != "play" or p is not self.cur or not self.drawn or p.owe:
            return False
        self.advance()
        return True

    def take(self, p):
        """One of the cards you owe."""
        return self.take_some(p, 1)

    def take_all(self, p):
        """All that are left of them."""
        return self.take_some(p, p.owe - p.took)

    def take_some(self, p, n):
        if self.phase not in PLAYING or not p.owe:
            return False
        if p is self.cur:
            self.open = False
        self.give(p, n)
        p.took += n
        if p.took >= p.owe:
            self.settled(p)
        return True

    def stop(self, p):
        """Say you have taken them all when you have not."""
        if self.phase not in PLAYING or not p.owe:
            return False
        self.cheat(p, "took %d of %d cards" % (p.took, p.owe), "Times they took too few", p.owe - p.took)
        self.settled(p)
        return True

    def hide(self, p, card_id):
        """Make a card disappear. Whenever you want, but never your last card."""
        if self.phase != "play" or len(p.hand) < 2:
            return False
        card = next((c for c in p.hand if c["id"] == card_id), None)
        if not card:
            return False
        p.hand.remove(card)
        self.cheat(p, "hid", "Cards hidden", 1)
        return True

    def peek(self, p, target, i):
        """Look at one card of the player on your left or right."""
        if self.phase != "play" or target not in self.neighbours(p):
            return None
        if type(i) is not int or not 0 <= i < len(target.hand):
            return None
        self.cheat(p, "peeked at %s" % target.name, "Times peeked")
        self.emit("peek", p=p.id, at=target.id)            # at whom, never at which card
        return target.hand[i]

    def can_accuse(self, p):
        """Always, except that the last chance is only about the winner."""
        return self.phase in ("play", "touch") or self.phase == "verdict" and p is not self.winner

    def accuse(self, p, target):
        """-> True if caught, False if innocent, "late" if somebody was faster, None if not allowed."""
        if target is p or target not in self.players or not self.can_accuse(p):
            return None
        if self.phase == "verdict" and target is not self.winner:
            return None
        cheats = self.live_cheats(target)
        p.count["Accusations"] += 1
        if not cheats:
            if self.clock() - target.caught_at < LATE:
                self.emit("late", by=p.id, who=target.id)
                return "late"
            self.emit("accuse", by=p.id, who=target.id, ok=False, what="", n=WRONG)
            self.charge(p, WRONG)
            return False
        hidden = sum(c[0] == "hid" for c in cheats)
        what = sorted({c[0] for c in cheats if c[0] != "hid"})
        if hidden:
            what.append("hid %s" % ("a card" if hidden == 1 else "%d cards" % hidden))
        n = CAUGHT + sum(c[2] for c in cheats)
        p.count["Right accusations"] += 1
        target.count["Cheats caught"] += len(cheats)
        target.cheats, target.caught_at = [], self.clock()
        self.emit("accuse", by=p.id, who=target.id, ok=True, what=" and ".join(what), n=n)
        self.charge(target, n)
        if self.phase == "verdict":
            (card, stack), self.pending, self.winner, self.phase = self.pending, None, None, "play"
            self.effects(card, stack)
        return True

    def tick(self):
        """Clock-driven changes. Returns True if something changed."""
        if self.phase not in PLAYING:
            return False
        now = self.clock()
        changed = False
        for p in list(self.players):
            if p.owe and now >= p.due:
                self.give(p, p.owe - p.took)
                self.settled(p)
                changed = True
        if now < self.deadline or self.attack:
            return changed
        if self.phase == "touch":
            self.touched()
        elif self.phase == "verdict":
            self.phase = "over"
            self.winner.wins += 1
            self.cur = None
            self.emit("win", p=self.winner.id)
        elif not self.cur.owe:
            if not self.drawn:
                self.give(self.cur, 1)
            self.advance()
        return True

    def standing(self):
        """After a round: [(player, place, cards left)]. The winner is first, then whoever has the fewest cards."""
        left = {p: 0 if p is self.winner else len(p.hand) + max(0, p.owe - p.took) for p in self.players}
        return [(p, 1 if p is self.winner else 1 + sum(q is self.winner or n < left[p] for q, n in left.items() if q is not p), left[p]) for p in self.players]

    # ---- what one player is allowed to know
    def view(self, me):
        """Never put here anything `me` should not see: other hands and cheats stay on the host."""
        end = self.cur.due if self.attack and self.cur else self.deadline
        over = {p.id: {"did": [p.count[k] for k in CHEATS], "left": left} for p, _, left in self.standing()} if self.phase == "over" else {}
        return {
            "phase": self.phase, "you": me.id, "dir": self.dir,
            "cur": self.cur.id if self.cur else None,
            "pile": self.pile[-3:], "hand": me.hand,
            "winner": self.winner.id if self.winner else None,
            "drawn": self.drawn and me is self.cur,
            "attack": self.attack, "open": self.open, "took": me.took,
            "accuse": self.can_accuse(me), "banned": self.banned,
            "touched": [p.id for p in self.race["took"]] if self.race else [],
            "left": max(0.0, end - self.clock()),
            "players": [{"id": p.id, "name": p.name, "look": p.look, "n": len(p.hand), "owe": p.owe,
                         "bot": p.bot, "away": p.away, "wins": p.wins, **over.get(p.id, {})} for p in self.players],
        }
