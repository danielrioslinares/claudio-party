"""The modes where something goes from person to person: Broken sentence, Photocopy, Monster, Cartoon, Tale and Many hands.

Everybody works at the same time. Every person starts a book, and a book passes from hand to hand: page k of book i belongs to person i + k.
When all pages are full, the books are shown one after another: a list of beats, each with its picture, voice or vote.
"""
import random
from . import engine
from .modes import REPLAY, RESULT, VOTE, movie, plan
from .words import pairs, some


class Page:
    """What one person adds to a book."""

    def __init__(self, by, kind):
        self.by, self.kind, self.lang = by, kind, by.lang
        self.text, self.ops, self.guess = "", [], None
        self.base, self.sheet = None, None       # what was under the drawing, and the finished one (numbers of sheets)


class Book:
    def __init__(self, pages, gift=None):
        self.pages, self.gift = pages, gift      # gift: the sentence that the game gives, in both languages
        self.votes, self.stars, self.mark, self.gain = {}, {}, None, 0
        self.gone = random.sample([(x, y) for x in range(3) for y in range(2)], 6)          # Many hands: which piece disappears next


def kept(ops):
    """Nothing before the last "clear all" can be seen."""
    cut = max((i for i, o in enumerate(ops) if o["t"] == "wipe"), default=-1)
    return ops[cut + 1:]


def layers(ops):
    """The numbers of the layers that exist after these actions. Same rules as engine.Doc."""
    ids, new = [0], 1
    for o in ops:
        if o["t"] == "ladd" and len(ids) < engine.MAX_LAYERS:
            ids.append(new)
            new += 1
        elif o["t"] == "ldel" and o.get("l", 0) != 0 and o.get("l") in ids:
            ids.remove(o["l"])
        elif o["t"] == "wipe":
            ids, new = [0], 1
    return ids


class Chain:
    # ------------------------------------------------------------ the turns
    def _begin_chain(self):
        o = self.online
        random.shuffle(o)
        n = len(o)
        self.plan = plan(self.mode, self.cfg, n)
        gifts = some("frases", n, self.told) if self.mode in ("photocopy", "hands") else []
        alone = self.mode == "cartoon" and self.cfg["alone"]
        self.books = [Book([Page(o[i if alone else (i + k) % n], s["kind"]) for k, s in enumerate(self.plan)], gifts[i] if i < len(gifts) else None) for i in range(n)]
        random.shuffle(self.books)
        self.k = -1
        self._next_page()

    def _page(self, p):
        """(book, page) that this person has to fill now."""
        return next(((b, b.pages[self.k]) for b in self.books if b.pages[self.k].by is p), (None, None)) if self.phase == "page" else (None, None)

    def _next_page(self):
        if self.k >= 0:
            self._close_pages()
        self.k += 1
        self.done = set()
        if self.k == len(self.plan):
            self._show()
            return
        s = self.plan[self.k]
        self.go("page", s["secs"] + s["look"])
        self._open_pages()
        self.push_state()

    def _close_pages(self):
        s = self.plan[self.k]
        if s["kind"] == "text":
            if self.k == 0:                      # the first one is needed: the game helps whoever wrote nothing
                spare = random.sample(pairs("frases"), len(self.books))
                for b, g in zip(self.books, spare):
                    b.pages[0].text = b.pages[0].text or g[b.pages[0].lang != "es"]
            return
        finished = []
        for b in self.books:
            pg = b.pages[self.k]
            under = self.sheets[pg.base]["ops"] if pg.base else []
            finished.append((pg, under + [dict(t="sel", kind="none")] * bool(under) + kept(pg.ops)))
        for pg, ops in finished:
            pg.sheet = self.sheet(ops)

    def _open_pages(self):
        """What lies under the new drawings: the background of a cartoon, or the work of those before."""
        s = self.plan[self.k]
        for b in self.books:
            pg = b.pages[self.k]
            if s["task"] == "add" and self.k:
                ops = self.sheets[b.pages[self.k - 1].sheet]["ops"]
                if self.cfg["gap"] and self.k > 1:                      # a piece of the picture disappears
                    x, y = b.gone[self.k % 6]
                    ops = ops + [dict(t="sel", kind="rect", pts=[[x * 400, y * 411], [x * 400 + 400, y * 411 + 411]])]
                    ops += [dict(t="del", l=i) for i in layers(ops)] + [dict(t="sel", kind="none")]
                    pg.base = self.sheet(ops, True)
                else:
                    pg.base = b.pages[self.k - 1].sheet
            elif self.cfg["still"] and s["task"] in ("frame", "next"):
                if self.k == 1:
                    b.ground = self.sheet(self.sheets[b.pages[0].sheet]["ops"] + [dict(t="sel", kind="none"), dict(t="ladd")], True)
                pg.base = b.ground

    # ------------------------------------------------------------ messages
    def _on_draft(self, p, m):
        """Text as it is typed, so nothing is lost when time runs out."""
        pg, t = self._page(p)[1], m.get("t")
        if isinstance(t, str) and pg and pg.kind == "text":
            pg.text = " ".join(t.split())[:90]
        elif isinstance(t, str) and self.phase == "invent":
            self._draft_title(p, " ".join(t.split())[:60])

    def _on_author(self, p, m):
        pg, q = self._page(p)[1], self.by_id(m.get("i"))
        if pg and self.plan[self.k]["task"] == "draw" and q and q is not p:
            pg.guess = q.id
            self.push_state()

    def _on_copy(self, p, m):
        """Cartoon: start from a copy of the last frame."""
        b, pg = self._page(p)
        if pg and self.plan[self.k]["task"] == "next" and self.twist != "line":
            pg.ops = list(kept(b.pages[self.k - 1].ops))
            p.send({"k": "copied", "ops": pg.ops})

    def _page_ready(self, p):
        """May this person say "Done"?"""
        pg = self._page(p)[1]
        return bool(pg) and (bool(pg.text) if pg.kind == "text" else self.plan[self.k]["task"] != "draw" or bool(pg.guess))

    def _view_page(self, p, v):
        s = self.plan[self.k]
        b, pg = self._page(p)
        v.update(page=self.k + 1, pages=len(self.plan), task=s["task"], secs=s["secs"], playing=pg is not None, twist=self.twist)
        if not pg:
            return
        last = b.pages[self.k - 1] if self.k else None
        L = 0 if p.lang == "es" else 1
        if pg.kind == "text":
            v["draft"] = pg.text
        if s["task"] in ("describe", "copy", "next"):
            v["see"] = last.sheet
        if s["task"] == "draw":
            v.update(text=last.text or "?", guess=pg.guess)
        if b.gift and s["task"] in ("gift", "add"):
            v["text"] = b.gift[L]
        if s["task"] == "part":
            v.update(part=self.k, see=last.sheet if last else None)
        if s["task"] == "name":
            v["parts"] = [q.sheet for q in b.pages[:3]]
        if s["task"] == "go":
            v["text"] = next((q.text for q in b.pages[self.k - 1::-1] if q.text), "")
        if s["task"] == "cover":
            v["story"] = [q.text for q in b.pages[:-1] if q.text]
        if s["task"] in ("frame", "next"):
            v.update(frame=self.k + 1 - self.cfg["still"], frames=self.cfg["frames"])
        v["base"] = pg.base
        if s["task"] == "add" and self.cfg["gap"] and self.k > 1:
            v["gone"] = b.gone[self.k % 6]

    # ------------------------------------------------------------ showing the books
    def _show(self):
        """Everything that will be seen, in order."""
        beats, long = [], len(self.plan) > 3
        for i, b in enumerate(self.books):
            P = b.pages
            say = [x for x in [(q.text, q.lang) for q in P if q.kind == "text"] if x[0]]
            if self.mode == "broken" and not long:
                beats += [dict(phase="reveal", b=i, step=0, say=(P[0].text, P[0].lang)), dict(phase="reveal", b=i, step=1, secs=5), dict(phase="reveal", b=i, step=2, secs=5),
                          dict(phase="reveal", b=i, step=3, say=(P[2].text, P[2].lang)), dict(phase="reveal", b=i, step=4, secs=VOTE, vote=True), dict(phase="reveal", b=i, step=5, secs=4)]
            elif self.mode in ("broken", "photocopy"):
                cells = ([(b.gift[P[0].lang != "es"], P[0].lang)] if b.gift else []) + [(q.text, q.lang) if q.kind == "text" else None for q in P]
                beats += [dict(phase="album", b=i, step=j, **(dict(say=c) if c else dict(secs=3))) for j, c in enumerate(cells)]
                beats += [dict(phase="album", b=i, step=len(cells), secs=VOTE, vote=True), dict(phase="album", b=i, step=len(cells) + 1, secs=RESULT)]
            elif self.mode == "monster":
                beats += [dict(phase="parade", b=i, step=j, secs=1.3) for j in range(3)] + [dict(phase="parade", b=i, step=3, say=(P[3].text, P[3].lang))]
            elif self.mode == "cartoon":
                beats += [dict(phase="cinema", b=i, step=0, secs=movie(self.cfg["frames"]))]
            elif self.mode == "tale":
                beats += [dict(phase="story", b=i, step=0, secs=2.5)] + [dict(phase="story", b=i, step=j + 1, say=x) for j, x in enumerate(say)] + [dict(phase="story", b=i, step=len(say) + 1, secs=7)]
            else:
                beats += [dict(phase="growth", b=i, step=j, secs=1.8) for j in range(len(P))] + [dict(phase="growth", b=i, step=len(P), secs=6)]
        if self.mode == "monster":
            two = len(self.books) < 3            # with two people there is nobody to vote for
            beats += [dict(phase="best", b=0, step=0, secs=10 if two else 30, vote=not two)] + ([] if two else [dict(phase="champion", b=0, step=0, secs=14)])
        self.play(beats)

    def _enter_chain(self, beat):
        """What happens when a beat of a chain begins."""
        b = self.books[beat["b"]]
        if beat["phase"] == "reveal" and beat["step"] == 2:
            self._author_points(b, 1)
        elif beat["phase"] == "reveal" and beat["step"] == 5:
            self._score_meaning(b)
        elif beat["phase"] == "album" and beat["step"] == len(self._cells(b)) + 1:
            self._score_chain(b)
        elif beat["phase"] == "champion":
            self._crown()

    def _author_points(self, b, k):
        pg = b.pages[k]
        if pg.guess:
            ok = pg.guess == b.pages[k - 1].by.id
            pg.by.stat["auth_n"] += 1
            pg.by.stat["auth_ok"] += ok
            pg.by.score += 50 * ok

    def _score_meaning(self, b):
        """Broken sentence with three people. The average mark, 1 to 5, gives 0 to 100 points: 1 is 0, 3 is 50 and 5 is 100."""
        artist, teller = b.pages[1].by, b.pages[2].by
        b.mark = sum(b.votes.values()) / len(b.votes) if b.votes else 0
        share = (b.mark - 1) / 4 if b.votes else 0
        b.gain = round(100 * share)
        for q in (artist, teller):
            q.score += b.gain
            if b.votes:
                q.stat["mean_n"] += 1
                q.stat["mean_ok"] += share
        artist.score += 25 * len(b.stars)
        artist.stat["stars"] += len(b.stars)

    def _cells(self, b):
        """The pictures and sentences of an album, in order: None is the sentence of the game."""
        return ([None] if b.gift else []) + b.pages

    def _links(self, b):
        """Those who could have broken the chain: everybody but the author of the first sentence. {number of the cell: page}"""
        return {j: c for j, c in enumerate(self._cells(b)) if j}

    def _score_chain(self, b):
        """Longer chains: up to 50 for every link, less for each vote against it."""
        b.mark = {}
        for j, pg in self._links(b).items():
            keep = 1 - sum(v == j for v in b.votes.values()) / max(1, len(b.votes))
            b.mark[j] = round(50 * keep)
            pg.by.score += b.mark[j]
            pg.by.stat["link_n"] += 1
            pg.by.stat["link_ok"] += keep
        if not b.gift:
            for k in range(1, len(b.pages), 2):
                self._author_points(b, k)

    def _crown(self):
        """The best head, body and legs. Every vote gives 50 points to whoever drew that part."""
        self.champ = []
        for part in range(3):
            got = [sum(v.get(part) == i for v in self.picks.values()) for i in range(len(self.books))]
            for b, n in zip(self.books, got):
                who = b.pages[part].by
                who.score += 50 * n
                who.stat["part_n"] += n
            best = random.choice([i for i, n in enumerate(got) if n == max(got)])
            self.champ.append(dict(b=best, by=self.books[best].pages[part].by.id, votes=got[best]))

    # ------------------------------------------------------------ votes
    def _voters(self, b):
        """Broken sentence: with three people all vote, with more those who had nothing to do with it."""
        if len(self.books) == 3:
            return self.online
        return [q for q in self.online if q is not b.pages[1].by and q is not b.pages[2].by]

    def _on_vote(self, p, m):
        if not (self.phase == "reveal" and self.beat["step"] == 4):
            return
        b = self.books[self.beat["b"]]
        if m.get("star") is not None and p is not b.pages[1].by:
            b.stars.pop(p.id, None)
            if m["star"]:
                b.stars[p.id] = 1
        if type(m.get("v")) is int and 1 <= m["v"] <= 5 and p in self._voters(b):
            b.votes[p.id] = m["v"]
        self._maybe_done()
        self.push_state()

    def _on_blame(self, p, m):
        """Who broke the chain? 0: nobody."""
        b = self.books[self.beat["b"]] if self.phase == "album" else None
        if b and self.beat.get("vote") and type(m.get("i")) is int and (m["i"] == 0 or m["i"] in self._links(b)):
            b.votes[p.id] = m["i"]
            self._maybe_done()
            self.push_state()

    def _on_best(self, p, m):
        part, i = m.get("part"), m.get("i")
        if self.phase == "best" and self.beat.get("vote") and type(part) is int and type(i) is int and 0 <= part < 3 and 0 <= i < len(self.books) and self.books[i].pages[part].by is not p:
            self.picks.setdefault(p.id, {})[part] = i
            self._maybe_done()
            self.push_state()

    def _on_star(self, p, m):
        """Cartoon, Tale and Many hands: one star a book. i: which part of it gets the star (0 the cover or all of it, then the sentences)."""
        if self.phase in ("cinema", "story", "growth"):
            b, i = self.books[self.beat["b"]], m.get("i")
            if type(i) is int and 0 <= i <= len(b.pages) and not (self.phase == "story" and i and self._told(b)[i - 1:i] == []):
                if b.stars.get(p.id) == i:
                    del b.stars[p.id]
                else:
                    b.stars[p.id] = i
                self.push_state()
        elif self.phase == "names":
            self._star_drawing(p, m)

    def _told(self, b):
        return [q for q in b.pages if q.kind == "text" and q.text]

    def _star_result(self):
        """Who gets the stars, at the end of the round."""
        for b in self.books:
            for i in b.stars.values():
                if self.mode == "tale":
                    makers = [b.pages[-1].by if i == 0 else self._told(b)[i - 1].by]
                else:
                    makers = {q.by.id: q.by for q in b.pages}.values()
                for q in makers:
                    q.stat["stars"] += 1

    def _voted(self):
        """Has everybody voted who can?"""
        if self.phase == "reveal":
            b = self.books[self.beat["b"]]
            return all(q.id in b.votes for q in self._voters(b))
        if self.phase == "album":
            return all(q.id in self.books[self.beat["b"]].votes for q in self.online)
        return self.phase == "best" and all(len(self.picks.get(q.id, ())) == 3 for q in self.online if any(b.pages[0].by is q for b in self.books))

    def _view_show(self, p, v):
        ph, i, step = self.phase, self.beat["b"], self.beat["step"]
        b, n = self.books[i], len(self.books)
        v.update(book=i + 1, books=n)
        if ph == "reveal":
            P = b.pages
            v.update(text=P[0].text, sheet=P[1].sheet, replay=REPLAY)
            if step >= 1:
                v["artist"] = P[1].by.id
            if step >= 2:
                v.update(author=P[0].by.id, guess=P[1].guess)
            if step >= 3:
                v.update(desc=P[2].text, describer=P[2].by.id)
            if step >= 4:
                vs = self._voters(b)
                v.update(voters=[q.id for q in vs], voted=len(b.votes), myvote=b.votes.get(p.id), mystar=p.id in b.stars, stars=len(b.stars), closed=step == 5, mark=b.mark or 0, gain=b.gain)
        elif ph == "album":
            cells = self._cells(b)
            v["cells"] = [None if j > step else dict(gift=b.gift[p.lang != "es"]) if c is None else dict(by=c.by.id, text=c.text, sheet=c.sheet, secs=self.plan[j - bool(b.gift)]["secs"], guess=c.guess)
                          for j, c in enumerate(cells)]
            v.update(total=len(cells), vote=bool(self.beat.get("vote")), voted=len(b.votes), myvote=b.votes.get(p.id))
            if step > len(cells):
                v.update(points=b.mark, votes=list(b.votes.values()), first=b.pages[0].by.id)
        elif ph == "parade":
            v.update(parts=[q.sheet for q in b.pages[:min(3, step + 1)]], by=[q.by.id for q in b.pages[:3]], title=b.pages[3].text, namer=b.pages[3].by.id)
        elif ph in ("best", "champion"):
            v.update(monsters=[dict(parts=[q.sheet for q in c.pages[:3]], title=c.pages[3].text, own=[k for k in range(3) if c.pages[k].by is p]) for c in self.books],
                     vote=bool(self.beat.get("vote")), picks={str(k): x for k, x in self.picks.get(p.id, {}).items()}, voted=sum(len(x) == 3 for x in self.picks.values()))
            if ph == "champion":
                v["champ"] = self.champ
        elif ph == "cinema":
            frames = b.pages[1:] if self.cfg["still"] else b.pages
            v.update(frames=[q.sheet for q in frames], by=[q.by.id for q in frames], scene=b.pages[0].by.id if self.cfg["still"] else None, mystar=p.id in b.stars, stars=len(b.stars))
        elif ph == "story":
            T = self._told(b)
            v.update(cover=b.pages[-1].sheet, artist=b.pages[-1].by.id, total=len(T), told=[dict(text=q.text, by=q.by.id) for q in T[:step]], mystar=b.stars.get(p.id), got=list(b.stars.values()))
        elif ph == "growth":
            v.update(stages=[q.sheet for q in b.pages], by=[q.by.id for q in b.pages], text=b.gift[p.lang != "es"], mystar=p.id in b.stars, stars=len(b.stars))
