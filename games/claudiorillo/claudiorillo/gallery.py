"""The modes where everybody looks at the same drawings: Whose is it? and Fake title."""
import random
from .chain import Page, kept
from .modes import BELIEVE, INVENT, SKETCH, TRUTH, naming
from .words import near, norm, some

PALE = [150, 160, 170]


def scribble():
    """A line that means nothing, for everybody to turn into something."""
    x, y = random.uniform(380, 520), random.uniform(300, 480)
    p = []
    for _ in range(5):
        p.append((x, y))
        x, y = min(950, max(250, x + random.uniform(-60, 260))), min(640, max(180, y + random.uniform(-230, 230)))
    pts = []
    for i in range(len(p) - 1):                  # a soft curve through the points
        a, b = p[i], p[i + 1]
        z, c = p[max(0, i - 1)], p[min(len(p) - 1, i + 2)]
        for k in range(24):
            t = k / 24
            pts.append([round(.5 * (2 * a[d] + (b[d] - z[d]) * t + (2 * z[d] - 5 * a[d] + 4 * b[d] - c[d]) * t * t + (3 * a[d] - z[d] - 3 * b[d] + c[d]) * t ** 3), 1) for d in (0, 1)])
    return [dict(t="stroke", tool="brush", s=14, a=255, c=[33, 36, 58], l=0, sym="none", seed=1, pts=pts)]


class Gallery:
    def _begin_gallery(self):
        o = self.online
        random.shuffle(o)
        self.done, self.works, self.stars = set(), [Page(q, "draw") for q in o], {}
        self.question, self.names, self.at = None, {}, 0
        start = self.cfg["start"] if self.mode == "whose" else "gift"
        if start == "question":
            self.question = some("preguntas", 1, self.told)[0]
        elif start == "scribble":
            n = self.sheet(scribble(), True)
            for w in self.works:
                w.base = n
        elif start == "gift":
            for w, g in zip(self.works, some("frases", len(o), self.told)):
                w.gift = g
        self.go("sketch", None if start == "free" else SKETCH)
        self.push_state()

    def _work(self, p):
        return next((w for w in self.works if w.by is p), None)

    def _hang(self):
        """The drawings go on the wall, in another order. An empty sheet does not count."""
        self.works = [w for w in self.works if kept(w.ops)]
        random.shuffle(self.works)
        for w in self.works:
            under = self.sheets[w.base]["ops"] if w.base else []
            w.sheet = self.sheet(under + [dict(t="sel", kind="none")] * bool(under) + kept(w.ops))
        self.done = set()
        if not self.works:
            self._next_round()
        elif self.mode == "whose":
            self.go("names", naming(len(self.works)))
            self.push_state()
        else:
            self._invent()

    def _view_sketch(self, p, v):
        w = self._work(p)
        L = 0 if p.lang == "es" else 1
        v.update(playing=w is not None, twist=self.twist, start=self.cfg["start"] if self.mode == "whose" else "gift", text=self.question[L] if self.question else "")
        if w:
            v["base"] = w.base
            if self.mode == "fake":
                v["text"] = w.gift[L]

    # ------------------------------------------------------------ Whose is it?
    def _on_name(self, p, m):
        """This drawing is by that person. Every name fits on one drawing only."""
        n, q = m.get("n"), self.by_id(m.get("i"))
        if self.phase == "names" and type(n) is int and 0 <= n < len(self.works) and q and q is not p and self.works[n].by is not p:
            mine = self.names.setdefault(p.id, {})
            again = mine.get(n) == q.id
            for k in [k for k, i in mine.items() if i == q.id]:
                del mine[k]
            if again:
                mine.pop(n, None)
            else:
                mine[n] = q.id
            self.push_state()

    def _star_drawing(self, p, m):
        n = m.get("i")
        if type(n) is int and 0 <= n < len(self.works) and self.works[n].by is not p:
            if self.stars.get(p.id) == n:
                del self.stars[p.id]
            else:
                self.stars[p.id] = n
            self.push_state()

    def _view_names(self, p, v):
        v.update(wall=[w.sheet for w in self.works], own=next((i for i, w in enumerate(self.works) if w.by is p), None), names={str(k): i for k, i in self.names.get(p.id, {}).items()},
                 people=[w.by.id for w in sorted(self.works, key=lambda w: w.by.id)], star=self.stars.get(p.id), text=self.question[p.lang != "es"] if self.question else "")

    def _unveil(self):
        self.play([dict(phase="unveil", b=i, step=0, secs=5.5) for i in range(len(self.works))])

    def _enter_gallery(self, beat):
        if beat["phase"] != "unveil":
            return
        i, w = beat["b"], self.works[beat["b"]]
        for q in self.players:
            if q is not w.by and q.id in self.names:
                ok = self.names[q.id].get(i) == w.by.id
                q.stat["name_n"] += 1
                q.stat["name_ok"] += ok
                q.score += 50 * ok
        n = sum(s == i for s in self.stars.values())
        w.by.score += 25 * n
        w.by.stat["stars"] += n

    def _view_unveil(self, p, v):
        i, w = self.beat["b"], self.works[self.beat["b"]]
        v.update(book=i + 1, books=len(self.works), sheet=w.sheet, by=w.by.id, right=[j for j, x in self.names.items() if x.get(i) == w.by.id], said={str(j): x[i] for j, x in self.names.items() if i in x},
                 stars=sum(s == i for s in self.stars.values()), text=self.question[p.lang != "es"] if self.question else "")

    # ------------------------------------------------------------ Fake title
    def _invent(self):
        self.done, self.fakes, self.close = set(), {}, set()
        self.go("invent", INVENT)
        self.push_state()

    def _too_close(self, t):
        return any(norm(t) == norm(g) or near(norm(t), norm(g)) for g in self.works[self.at].gift)

    def _draft_title(self, p, t):
        if p is not self.works[self.at].by:
            self.fakes[p.id] = t
            if p.id in self.close and not self._too_close(t):
                self.close.discard(p.id)
                self.push_state()

    def _title_ready(self, p):
        """May this person say "Done"? Whoever hits the real title by chance has to invent another one."""
        if p is self.works[self.at].by or not self.fakes.get(p.id):
            return False
        if self._too_close(self.fakes[p.id]):
            self.close.add(p.id)
            return False
        return True

    def _offer(self):
        """The real title among the invented ones. With few people the game adds some, so that there are at least four."""
        w = self.works[self.at]
        self.titles = [dict(by=-1, t=w.gift)] + [dict(by=i, t=(t, t)) for i, t in self.fakes.items() if t and not self._too_close(t)]
        self.titles += [dict(by=0, t=g) for g in some("frases", max(0, 4 - len(self.titles)), self.told)]
        random.shuffle(self.titles)
        self.done, self.belief = set(), {}
        self.go("believe", BELIEVE)
        self.push_state()

    def _on_believe(self, p, m):
        i = m.get("i")
        if self.phase == "believe" and p is not self.works[self.at].by and type(i) is int and 0 <= i < len(self.titles) and self.titles[i]["by"] != p.id:
            self.belief[p.id] = i
            self.done.add(p.id)
            self._maybe_done()
            self.push_state()

    def _truth(self):
        w, self.gain = self.works[self.at], {}
        found = [i for i, n in self.belief.items() if self.titles[n]["by"] == -1]
        for i, n in self.belief.items():
            q, liar = self.by_id(i), self.titles[n]["by"]
            if q:
                q.stat["real_n"] += 1
                q.stat["real_ok"] += liar == -1
            if liar == -1:
                self.gain[i] = self.gain.get(i, 0) + 50
            elif liar > 0:
                self.gain[liar] = self.gain.get(liar, 0) + 50
                if self.by_id(liar):
                    self.by_id(liar).stat["fool_n"] += 1
        if self.belief:
            self.gain[w.by.id] = round(100 * len(found) / len(self.belief))
        for i, g in self.gain.items():
            if self.by_id(i):
                self.by_id(i).score += g
        self.go("truth", TRUTH)
        self.push_state()

    def _view_fake(self, p, v):
        w = self.works[self.at]
        L = 0 if p.lang == "es" else 1
        v.update(book=self.at + 1, books=len(self.works), sheet=w.sheet, artist=w.by.id)
        if self.phase == "invent":
            v.update(draft=self.fakes.get(p.id, ""), close=p.id in self.close, text=w.gift[L] if p is w.by else "")
        else:
            v.update(titles=[t["t"][L] for t in self.titles], own=next((i for i, t in enumerate(self.titles) if t["by"] == p.id), None), mine=self.belief.get(p.id), voted=len(self.belief))
        if self.phase == "truth":
            v.update(liars=[t["by"] for t in self.titles], fell=[[i for i, x in self.belief.items() if x == n] for n in range(len(self.titles))], gain=self.gain)

    def _after_truth(self):
        self.at += 1
        if self.at < len(self.works):
            self._invent()
        else:
            self._next_round()
