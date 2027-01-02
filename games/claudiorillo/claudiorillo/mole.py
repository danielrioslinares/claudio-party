"""The mole: everybody draws the same word on one canvas, one stroke each, but one of them does not know the word."""
import random
from .modes import MOLES, STROKE, laps
from .words import almost, one, right

PENS = [(240, 84, 79), (250, 195, 40), (47, 158, 98), (52, 120, 220), (150, 95, 210), (255, 130, 50), (70, 190, 190), (240, 120, 175),      # like the eight faces
        (122, 78, 40), (20, 30, 60), (140, 190, 60)]


class Mole:
    def _begin_mole(self):
        self.moles, self.had = 0, {q.id: 0 for q in self.online}
        self._next_word()

    def _next_word(self):
        o = self.online
        if self.moles >= MOLES or len(o) < 3:
            self._next_round()
            return
        self.moles += 1
        random.shuffle(o)
        if len(o) < 4:                           # with three people and a new mole each time, everybody would know the last one
            self.had = {}
        least = min(self.had.get(q.id, 0) for q in o)
        self.mole = next(q for q in o if self.had.get(q.id, 0) == least)
        self.had[self.mole.id] = least + 1
        if o[0] is self.mole:                    # never goes first
            o.append(o.pop(0))
        self.crew, self.at = o, -1
        self.pens, free = {}, list(PENS)
        for q in sorted(o, key=lambda q: q.id):                # the colour of their face, or a free one if somebody has it already
            c = PENS[q.color] if PENS[q.color] in free else free[-1]
            free.remove(c)
            self.pens[q.id] = list(c)
        self.word = one(self.cfg["sets"], self.used)
        self.used.add(self.word[0][0])
        self.ops, self.accused, self.last, self.caught, self.gain = [], {}, "", False, {}
        self.all({"k": "ops", "ops": []})
        self._next_stroke()

    def _next_stroke(self):
        while True:
            self.at += 1
            if self.at >= len(self.crew) * laps(len(self.crew)) or not self.mole.on:
                self.done = set()
                self.go("accuse", 20)
                break
            if self.crew[self.at % len(self.crew)].on:
                self.go("strokes", STROKE)
                break
        self.push_state()

    def _pen(self, p):
        """May this person draw now?"""
        return self.phase == "strokes" and self.crew[self.at % len(self.crew)] is p

    def _mole_op(self, p, o):
        """One stroke, always with the pen of this person, whatever the message says."""
        if o["t"] == "stroke":
            o = dict(t="stroke", tool="brush", s=14, a=255, c=self.pens[p.id], l=0, sym="none", seed=0, pts=o["pts"][:3000])
            self.ops.append(o)
            self.all({"k": "op", "o": o})
            self._next_stroke()

    def _on_accuse(self, p, m):
        q = self.by_id(m.get("i"))
        if self.phase == "accuse" and q in self.crew and p in self.crew and q is not p:
            self.accused[p.id] = q.id
            self.done.add(p.id)
            self._maybe_done()
            self.push_state()

    def _count(self):
        """The votes are in. The mole is caught if nobody has as many as the mole."""
        votes = [sum(x == q.id for x in self.accused.values()) for q in self.crew]
        mine = votes[self.crew.index(self.mole)]
        self.caught = mine > 0 and votes.count(max(votes)) == 1 and mine == max(votes)
        if self.caught and self.mole.on:
            self.go("lastword", 15)
            self.push_state()
        else:
            self._unmask()

    def _on_word(self, p, m):
        t = m.get("t")
        if self.phase == "lastword" and p is self.mole and isinstance(t, str) and t.strip():
            self.last = t.strip()[:40]
            self._unmask()

    def _unmask(self):
        hit = bool(self.last) and (right(self.last, self.word) or almost(self.last, self.word))
        self.hit = hit
        for i, x in self.accused.items():
            q = self.by_id(i)
            if q and q is not self.mole:
                q.stat["mole_n"] += 1
                if x == self.mole.id:
                    q.stat["mole_ok"] += 1
                    self.gain[i] = 50
        self.gain[self.mole.id] = 50 if self.caught and hit else 0 if self.caught else 100
        self.mole.stat["hide_n"] += 1
        self.mole.stat["hide_ok"] += not self.caught or hit
        for i, g in self.gain.items():
            if self.by_id(i):
                self.by_id(i).score += g
        self.go("unmask", 9)
        self.push_state()

    def _view_mole(self, p, v):
        L = 0 if p.lang == "es" else 1
        ph = self.phase
        v.update(word_n=self.moles, words=MOLES, crew=[q.id for q in self.crew], pens={str(i): c for i, c in self.pens.items()}, playing=p in self.crew)
        if p is self.mole and ph != "unmask":
            v.update(mole=True, kind=self.word[3][L])
        else:
            v["word"] = self.word[L][0]
        if ph == "strokes":
            v.update(now=self.crew[self.at % len(self.crew)].id, lap=self.at // len(self.crew) + 1, laps=laps(len(self.crew)), secs=STROKE)
        elif ph == "accuse":
            v.update(mine=self.accused.get(p.id), voted=len(self.accused))
        else:
            v.update(who=self.mole.id, votes={str(i): x for i, x in self.accused.items()}, caught=self.caught)
        if ph == "unmask":
            v.update(last=self.last, hit=self.hit, gain=self.gain, note=self._note(self.word, L))
