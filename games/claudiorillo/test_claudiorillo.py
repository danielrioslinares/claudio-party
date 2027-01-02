"""Plays whole games without a person: the rules with a clock of their own, two computers over the network, and every page of the window.

    python test_claudiorillo.py            (all)
    python test_claudiorillo.py Rules      (only the rules)
"""
import base64
import json
import os
import pathlib
import random
import sys
import tempfile
import time
import unittest

sys.dont_write_bytecode = True
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
HOME = tempfile.TemporaryDirectory()
os.environ["CLAUDIORILLO_DATA"] = HOME.name
os.environ["CLAUDIO_PROFILES"], os.environ["CLAUDIO_HISTORY"] = HOME.name + "/profiles", HOME.name + "/history"

import pygame as pg
from claudiorillo import app, chain, engine, gif, modes, net, room, sheets, studio, ui, words
from common import profile

STROKE = {"t": "stroke", "tool": "brush", "c": [200, 30, 30], "s": 14, "a": 255, "pts": [[100, 100], [300, 250], [500, 120]]}


# The game comes with one set of words. Three more, only for the tests, to choose and mix.
(pathlib.Path(HOME.name) / "palabras").mkdir()
for name in ("2-uno", "3-dos", "4-tres"):
    (pathlib.Path(HOME.name) / "palabras" / (name + ".txt")).write_text(f"Nombre: {name}\n[Cosas = Things]\n" + "\n".join("*" * (i % 3) + f" {name[2:]} {i}{i}{i}" for i in range(60)), "utf-8")
words.BESIDE = [pathlib.Path(HOME.name)]
words.sets.cache_clear()


def wait(what, seconds=8):
    until = time.time() + seconds
    while time.time() < until:
        found = what()
        if found:
            return found
        time.sleep(0.02)
    raise AssertionError("nothing happened")


def bot(s, send, rnd=random):
    """Does what a person would do with the page that the host describes in s, and only with that."""
    ph, me = s["phase"], s["you"]
    others = [p["id"] for p in s["players"] if p["id"] != me]
    line = dict(STROKE, pts=[[rnd.randint(50, 1150), rnd.randint(50, 750)] for _ in range(4)])
    if ph == "choose" and "options" in s:
        send("pick", i=rnd.randrange(3))
    elif ph == "draw":
        send("op", o=line) if s["playing"] else send("chat", t="hola")
    elif ph == "page" and s["playing"]:
        if s["task"] in ("write", "describe", "name", "begin", "go"):
            send("draft", t=f"text {me} {s['page']}")
        else:
            if s["task"] == "draw":
                send("author", i=rnd.choice(others))
            if s["task"] == "next" and rnd.random() < .5:
                send("copy")
            send("op", o=line)
        send("done")
    elif ph == "sketch" and s["playing"]:
        send("op", o=line), send("done")
    elif ph == "names":
        left = [i for i in s["people"] if i != me]
        rnd.shuffle(left)
        for n in range(len(s["wall"])):
            if n != s["own"] and left:
                send("name", n=n, i=left.pop())
                send("star", i=n)
        send("done")
    elif ph == "invent" and s["artist"] != me:
        send("draft", t=f"title {me} {s['book']}"), send("done")
    elif ph == "believe" and s["artist"] != me:
        send("believe", i=rnd.choice([i for i in range(len(s["titles"])) if i != s["own"]]))
    elif ph == "strokes" and s["now"] == me:
        send("op", o=line)
    elif ph == "accuse" and s["playing"]:
        send("accuse", i=rnd.choice([i for i in s["crew"] if i != me]))
    elif ph == "lastword" and s.get("mole"):
        send("word", t="casa")
    elif ph == "reveal" and s["step"] == 4:
        send("vote", v=rnd.randint(1, 5)), send("vote", star=True)
    elif ph == "album" and s["vote"]:
        send("blame", i=rnd.randrange(s["total"]))
    elif ph == "best" and s["vote"]:
        for part in range(3):
            send("best", part=part, i=rnd.choice([i for i, m in enumerate(s["monsters"]) if part not in m["own"]]))
    elif ph in ("cinema", "story", "growth"):
        send("star", i=0)
    if s.get("say"):
        send("heard", s=s["cue"])


class Table:
    """A room with n players and a clock that only moves when told."""

    def __init__(self, n, **how):
        self.now = 100.0
        self.room = room.Room(host_token="token-0", clock=lambda: self.now, **how)
        self.got = [[] for _ in range(n)]
        self.people = [self.room.join(f"token-{i}", f"P{i}", i, ("es", "en")[i % 2], self.got[i].append) for i in range(n)]

    def view(self, i):
        i = i if isinstance(i, int) else self.people.index(i)
        return next(m for m in reversed(self.got[i]) if m and m["k"] == "state")

    def on(self, who, k, **m):
        self.room.on(self.people[who] if isinstance(who, int) else who, {"k": k, **m})

    def skip(self):
        self.now = max(self.now, self.room.deadline) + 0.01
        self.room.tick()

    def sheets(self, i):
        """The finished drawings that this person has received."""
        out = {}
        for m in self.got[i]:
            if m and m["k"] == "clear":
                out = {}
            elif m and m["k"] == "sheet":
                out[m["i"]] = m["ops"]
        return out

    def play(self, act=lambda t: None, most=2000):
        """All play to the end. Returns the phases, in order, and the seconds that they took in total."""
        seen, begun = [], self.now
        self.on(0, "start")
        for _ in range(most):
            r = self.room
            if r.phase in ("lobby", "over"):
                return seen, self.now - begun
            if not seen or seen[-1] != r.phase:
                seen.append(r.phase)
            here = lambda: (r.phase, r.cue, r.turn, getattr(r, "k", 0), getattr(r, "at", 0), r.round)
            before = here()
            act(self)
            for i, p in enumerate(self.people):
                if p.on and before == here():
                    bot(self.view(i), lambda k, _p=p, **m: self.on(_p, k, **m))
                    json.dumps(self.view(i))
            self.now += 1
            if r.deadline is not None and before == here():
                self.skip()
        raise AssertionError(f"this game never ends: {r.phase}")


class Rules(unittest.TestCase):
    def test_draw_and_guess(self):
        t = Table(3, rounds=1)
        r = t.room
        t.on(1, "start")
        self.assertEqual(r.phase, "lobby", "only the host starts")
        t.on(0, "start")
        for turn in range(3):
            self.assertEqual(r.phase, "choose")
            artist, others = r.drawer, [p for p in t.people if p is not r.drawer]
            t.on(artist, "pick", i=1)
            self.assertEqual(r.phase, "draw")
            t.on(artist, "op", o=STROKE), t.on(others[0], "op", o=STROKE)
            self.assertEqual(r.ops, [STROKE], "only the artist draws")
            self.assertIn("word", t.view(artist))
            for p in others:
                self.assertFalse({"word", "note"} & set(t.view(p)), "nobody else sees the word or its hint")
            t.on(others[0], "chat", t="qqqqqqqq")
            t.on(others[0], "chat", t=r.word[0][0])
            t.now += 10
            t.on(others[1], "chat", t=r.word[1][0].upper())
            self.assertEqual(len(r.solved), 2, "either language counts")
            self.assertGreater(r.gain[others[0].id], r.gain[others[1].id], "the faster one gets more")
            t.skip()
            self.assertEqual(r.phase, "turn_end")
            t.skip()
        self.assertEqual(r.phase, "over")
        self.assertTrue(r.winners and len(r.board) == 3)

    def sentence(self, marks):
        t = Table(3, mode="broken", rounds=1)
        r = t.room
        page = lambda p: r._page(p)[1]
        t.on(0, "start")
        self.assertEqual((r.phase, r.plan[0]["task"]), ("page", "write"))
        for p in t.people[:2]:
            t.on(p, "draft", t=f"A cat of {p.nick}"), t.on(p, "done")
        t.skip()                                              # the third one wrote nothing: the game gives a sentence
        self.assertTrue(r.plan[r.k]["task"] == "draw" and all(b.pages[0].text for b in r.books))
        for p in t.people:
            t.on(p, "op", o=STROKE), t.on(p, "done")
            self.assertTrue(not page(p).ops and p.id not in r.done, "first say who wrote it")
            b = r._page(p)[0]
            t.on(p, "author", i=b.pages[2].by.id), t.on(p, "op", o=STROKE), t.on(p, "author", i=b.pages[0].by.id), t.on(p, "done")
            self.assertEqual(page(p).ops, [STROKE])
        t.skip()
        self.assertEqual(r.plan[r.k]["task"], "describe")
        for i, p in enumerate(t.people):
            self.assertEqual(t.sheets(i)[t.view(i)["see"]], [STROKE])
            self.assertNotIn("text", t.view(i), "whoever describes does not see the sentence")
            t.on(p, "draft", t="A dog"), t.on(p, "done")
        t.skip()
        for n in range(3):
            b = r.books[n]
            for step in range(4):
                self.assertEqual((r.phase, r.beat["b"], r.beat["step"]), ("reveal", n, step))
                if step in (0, 3):                            # the voice: on as soon as everybody has heard it, not before
                    for p in t.people:
                        self.assertGreater(r.deadline - t.now, 1)
                        t.on(p, "heard", s=r.cue - 1), t.on(p, "heard", s=None)
                        self.assertGreater(r.deadline - t.now, 1)
                        t.on(p, "heard", s=r.cue)
                    self.assertLess(r.deadline - t.now, .2)
                t.skip()
            self.assertAlmostEqual(r.deadline - t.now, 15, 1)
            t.on(0, "next"), r.tick()
            self.assertTrue(r.beat["step"] == 4 and b.mark is None and r.deadline - t.now > 14, "the host cannot skip the vote")
            for p, v in zip(t.people, marks):
                t.on(p, "vote", v=v)
            t.on(b.pages[1].by, "vote", star=True)
            self.assertFalse(b.stars, "no star for the own drawing")
            t.skip()
            self.assertIsNotNone(b.mark)
            gain = b.gain
            t.skip()
        self.assertEqual(r.phase, "over")
        return r, gain

    def test_sentence(self):
        for marks, points in (((1, 1, 1), 0), ((3, 3, 3), 50), ((5, 5, 5), 100), ((5, 4, 4), 83), ((True, 9, "5"), 0)):
            r, gain = self.sentence(marks)
            self.assertEqual(gain, points, marks)
            self.assertEqual([p.score for p in r.players], [50 + 2 * points] * 3, "the author guessed right, and two drawings or descriptions")

    def test_somebody_leaves_the_voice(self):
        t = Table(4, mode="broken", rounds=1)
        t.on(0, "start")
        for _ in range(3):
            t.skip()
        for p in t.people[:3]:
            t.on(p, "heard", s=t.room.cue)
        self.assertGreater(t.room.deadline - t.now, 1)
        t.room.leave(t.people[3])
        self.assertLess(t.room.deadline - t.now, .2)

    def test_every_mode(self):
        """Whole games with every number of people and the most different settings."""
        ways = dict(broken=[dict(links=5), dict(links=7, twist="blind")], cartoon=[dict(alone=True), dict(still=True, frames=6)], hands=[dict(gap=True)],
                    whose=[dict(start="scribble"), dict(start="free")], guess=[dict(twist="surprise", sets=["2-uno", "4-tres"])], mole=[dict(sets=["3-dos"])])
        for mode in modes.MODES:
            for n in range(modes.LEAST[mode], 11):
                for more in [{}] + ways.get(mode, []):
                    t = Table(n, mode=mode, rounds=1 + (mode in ("whose", "medley")), **more)
                    with self.subTest(mode=mode, n=n, **more):
                        seen, secs = t.play()
                        r = t.room
                        self.assertEqual(r.phase, "over", seen)
                        end = t.view(0)
                        self.assertEqual(end["easy"], mode in modes.FUN or (mode == "monster" and n == 2))
                        m = next(x for x in t.got[0] if x and x["k"] == "match")["match"]
                        self.assertEqual(len(profile.clean_match(json.loads(json.dumps(m)))["players"]), n)
                        for i in range(n):
                            self.assertTrue(json.dumps([x for x in t.got[i] if x]))
                            self.assertFalse(any(x is None for x in t.got[i]))
                        if not end["easy"] and mode != "mole":
                            self.assertTrue(any(p.score for p in r.players) or mode in ("whose", "guess"), "nobody got points")

    def test_what_each_one_sees(self):
        """Nobody gets what they should not know, and everybody has the drawings that the page needs."""
        def look(t):
            r = t.room
            for i, p in enumerate(t.people):
                v, have = t.view(i), t.sheets(i)
                for k in ("see", "base", "sheet", "cover"):
                    self.assertTrue(v.get(k) is None or v[k] in have, (r.phase, k))
                for k in ("parts", "frames", "stages", "wall"):
                    if isinstance(v.get(k), list):
                        self.assertTrue(all(x in have for x in v[k]), (r.phase, k))
                if r.phase == "page" and r.plan[r.k]["task"] in ("copy", "describe", "part"):
                    self.assertNotIn("text", v)
                if r.phase in ("invent", "believe") and p is not r.works[r.at].by and r.mode == "fake":
                    self.assertFalse(v.get("text") or v.get("liars"))
                if r.phase in ("strokes", "accuse", "lastword"):
                    self.assertEqual("word" in v, p is not r.mole)
                    if p is not r.mole:
                        self.assertFalse(v.get("mole") or v.get("who") and r.phase != "lastword")
                if r.phase == "strokes":
                    self.assertFalse(r.at == 0 and r.crew[0] is r.mole, "the mole never goes first")
                if r.phase == "names":
                    self.assertNotIn("by", v)
        for mode in modes.MODES:
            for n in (modes.LEAST[mode], 5):
                with self.subTest(mode=mode, n=n):
                    t = Table(n, mode=mode, rounds=1, gap=True, still=True)
                    t.play(look)
                    for got in t.got:                         # the page never comes before the drawing that one works with
                        have = set()
                        for m in got:
                            if m["k"] == "clear":
                                have = set()
                            elif m["k"] == "sheet":
                                self.assertNotIn(m["i"], have, "once is enough")
                                have.add(m["i"])
                            elif m["k"] == "state":
                                self.assertTrue({m.get("see"), m.get("base"), m.get("sheet"), *m.get("parts", ())} <= have | {None}, (m["phase"], m.get("task")))

    def test_coming_and_going(self):
        """People leave and come back at any moment, also the host."""
        for mode in modes.MODES:
            for seed in range(12):
                rnd = random.Random(seed)
                t = Table(5, mode=mode, rounds=1, gap=True, still=seed % 2 == 0)
                r = t.room

                def act(t):
                    for i, p in enumerate(t.people):
                        if p.on and rnd.random() < .12 and len(r.online) > (1 if seed % 3 else 3):
                            r.leave(p)
                        elif not p.on and rnd.random() < .4 and p in r.players:
                            r.join(p.token, p.nick, p.color, p.lang, t.got[i].append)
                with self.subTest(mode=mode, seed=seed):
                    t.play(act)
                    self.assertEqual(r.phase, "over")

    def test_a_short_break(self):
        """Two seconds without connection do not cost anybody their turn."""
        for mode, who in (("guess", lambda r: r.drawer), ("mole", lambda r: r.crew[0]), ("broken", lambda r: r.players[1])):
            t = Table(4 if mode != "guess" else 2, mode=mode)
            r = t.room
            t.on(0, "start")
            p = who(r)
            for q in t.people:
                if q is not p and r.phase == "page":
                    t.on(q, "draft", t="A cat"), t.on(q, "done")
            at = (r.phase, r.turn, getattr(r, "k", 0), getattr(r, "at", 0))
            r.leave(p)
            for _ in range(20):
                t.now += .1
                r.tick()
            r.join(p.token, p.nick, p.color, p.lang, t.got[t.people.index(p)].append)
            self.assertEqual((r.phase, r.turn, getattr(r, "k", 0), getattr(r, "at", 0)), at, mode)
            r.leave(p)
            t.now += 6
            r.tick()
            self.assertNotEqual((r.phase, r.turn, getattr(r, "k", 0), getattr(r, "at", 0)), at, "but nobody waits for ever")

    def test_nobody_does_anything(self):
        for mode in modes.MODES:
            with self.subTest(mode=mode):
                t = Table(4, mode=mode, rounds=2, start="free")
                t.on(0, "start")
                for _ in range(900):
                    if t.room.phase == "over":
                        break
                    t.on(0, "next") if t.room.deadline is None else t.skip()
                self.assertEqual(t.room.phase, "over")

    def test_photocopy(self):
        t = Table(4, mode="photocopy")
        r = t.room
        t.on(0, "start")
        self.assertEqual([s["task"] for s in r.plan], ["gift", "copy", "copy", "describe"])
        self.assertEqual(t.view(0)["text"], r._page(t.people[0])[0].gift[0])
        while r.phase != "album" or not r.beat.get("vote"):
            for i in range(4):
                bot(t.view(i), lambda k, _i=i, **m: t.on(_i, k, **m))
            t.skip()
        b = r.books[0]
        for i, v in enumerate((2, 2, 0, 3)):
            t.on(i, "blame", i=v)
        t.on(0, "next"), r.tick()
        self.assertTrue(r.beat.get("vote"))
        before = {p.id: p.score for p in r.players}
        t.skip()
        self.assertEqual(b.mark, {1: 50, 2: 25, 3: 38, 4: 50}, "two of four votes against link 2, one against link 3")
        for j, pts in b.mark.items():
            self.assertEqual(r.by_id(b.pages[j - 1].by.id).score - before[b.pages[j - 1].by.id], pts)

    def test_monster(self):
        t = Table(3, mode="monster")
        r = t.room
        t.on(0, "start")
        while r.phase != "best":
            if r.phase == "page":
                for i in range(3):
                    bot(t.view(i), lambda k, _i=i, **m: t.on(_i, k, **m))
            t.skip()
        for p in t.people:
            own = next(i for i, b in enumerate(r.books) if b.pages[0].by is p)
            t.on(p, "best", part=0, i=own)
            self.assertNotIn(0, r.picks.get(p.id, {}), "not the own one")
            t.on(p, "best", part=0, i=(own + 1) % 3), t.on(p, "best", part=1, i=7), t.on(p, "best", part=9, i=0)
        for p in t.people:
            t.on(p, "best", part=0, i=0)
        t.skip()
        self.assertEqual(r.phase, "champion")
        self.assertEqual(r.books[0].pages[0].by.score, 50 * sum(x[0] == 0 for x in r.picks.values()))
        self.assertEqual(r.champ[0]["b"], 0)

    def test_fake_title(self):
        t = Table(4, mode="fake")
        r = t.room
        t.on(0, "start")
        for i in range(4):
            bot(t.view(i), lambda k, _i=i, **m: t.on(_i, k, **m))
        t.skip()
        w = r.works[0]
        a, b, c = [p for p in t.people if p is not w.by]
        t.on(a, "draft", t=w.gift[0].upper()), t.on(a, "done")
        self.assertTrue(t.view(a)["close"] and a.id not in r.done, "the real title cannot be the invented one")
        t.on(a, "draft", t="Una cosa"), t.on(a, "done"), t.on(b, "draft", t="Otra cosa"), t.on(b, "done"), t.on(w.by, "draft", t="No")
        t.skip()
        self.assertEqual(len(r.titles), 4, "the game adds one for whoever wrote none")
        who = {x["by"]: i for i, x in enumerate(r.titles)}
        self.assertEqual(set(who), {-1, a.id, b.id, 0})
        t.on(a, "believe", i=who[a.id])
        self.assertNotIn(a.id, r.belief, "nobody believes the own title")
        t.on(a, "believe", i=who[-1]), t.on(b, "believe", i=who[a.id]), t.on(c, "believe", i=who[a.id])
        t.skip()
        self.assertEqual(r.gain, {a.id: 50 + 100, w.by.id: 33})

    def test_whose(self):
        t = Table(4, mode="whose", rounds=1)
        r = t.room
        t.on(0, "start")
        for i in range(3):
            bot(t.view(i), lambda k, _i=i, **m: t.on(_i, k, **m))
        t.skip()                                              # the fourth one drew nothing
        self.assertEqual(len(r.works), 3)
        by = {w.by.id: n for n, w in enumerate(r.works)}
        p, q, z = t.people[0], t.people[1], t.people[3]
        t.on(p, "name", n=by[p.id], i=q.id)
        self.assertFalse(r.names.get(p.id), "not the own one")
        t.on(p, "name", n=by[q.id], i=t.people[2].id), t.on(p, "name", n=by[t.people[2].id], i=t.people[2].id), t.on(p, "name", n=by[q.id], i=q.id)
        self.assertEqual(r.names[p.id], {by[q.id]: q.id, by[t.people[2].id]: t.people[2].id})
        t.on(z, "name", n=by[q.id], i=q.id)
        t.on(q, "star", i=by[q.id]), t.on(p, "star", i=by[q.id]), t.on(z, "star", i=by[q.id])
        while r.phase != "over":
            t.skip()
        self.assertEqual([x.score for x in t.people], [100, 50, 0, 50])

    def test_mole(self):
        for plan, caught, word, points in (("all", True, None, (0, 50)), ("all", True, "right", (50, 50)), ("one", False, None, (100, 50)), ("none", False, None, (100, 0))):
            t = Table(5, mode="mole")
            r = t.room
            t.on(0, "start")
            mole, order = r.mole, [p for p in r.crew]
            for n in range(10):
                self.assertIs(r.crew[r.at % 5], order[n % 5])
                t.on(order[(n + 1) % 5], "op", o=STROKE), t.on(order[n % 5], "op", o=dict(STROKE, tool="eraser", s=99))
            self.assertEqual((r.phase, len(r.ops)), ("accuse", 10))
            self.assertEqual({(o["tool"], o["s"]) for o in r.ops}, {("brush", 14)}, "only the own pen")
            good = [p for p in t.people if p is not mole]
            votes = dict(all=[mole] * 4, one=[mole, good[2], good[1], good[2]], none=[good[1], good[2], good[3], good[0]])[plan]
            for p, q in zip(good, votes):
                t.on(p, "accuse", i=p.id), t.on(p, "accuse", i=q.id)
            t.on(mole, "accuse", i=good[0].id)
            t.skip()
            self.assertEqual(r.phase, "lastword" if caught else "unmask")
            if caught:
                t.on(good[0], "word", t="x")
                t.on(mole, "word", t=r.word[0][0] if word else "zzz")
            self.assertEqual(r.phase, "unmask")
            self.assertEqual((mole.score, good[0].score), points)
            t.skip()
            self.assertIsNot(r.mole, mole, "another mole each time")

    def test_mole_with_three(self):
        again = set()
        for _ in range(40):
            t = Table(3, mode="mole", rounds=1)
            r, moles = t.room, {}

            def act(t):
                if r.phase == "accuse":
                    moles[r.moles] = r.mole.id
                    self.assertEqual(len(r.ops), 9, "three strokes each")
            t.play(act)
            self.assertEqual(len(moles), 3)
            again.add(len(set(moles.values())) < 3)
        self.assertEqual(again, {True, False}, "nobody can work out the last mole")
        for votes, caught in ((2, True), (1, False)):          # both others have to point at the mole
            t = Table(3, mode="mole")
            r = t.room
            t.on(0, "start")
            while r.phase != "accuse":
                t.skip()
            a, b = [p for p in t.people if p is not r.mole]
            t.on(a, "accuse", i=r.mole.id), t.on(b, "accuse", i=(r.mole if votes == 2 else a).id), t.on(r.mole, "accuse", i=a.id)
            t.skip()
            self.assertEqual(r.caught, caught)

    def test_medley(self):
        t = Table(4, mode="medley", rounds=5)
        r, tops = t.room, []

        def act(t):
            if r.phase == "intro":
                tops.append((r.mode, [p.score for p in r.players]))
        t.play(act)
        self.assertEqual(len({m for m, _ in tops}), 5, "five different modes")
        for (_, a), b in zip(tops, [s for _, s in tops[1:]] + [[p.score for p in r.players]]):
            self.assertIn(max(y - x for x, y in zip(a, b)), (0, 100), "every round counts the same")

    def test_words(self):
        every = words.sets()
        self.assertEqual(list(every)[:4], ["1-general", "2-uno", "3-dos", "4-tres"])
        for i, s in every.items():
            self.assertTrue(s["es"] and s["en"] and len(s["words"]) >= 60, i)
            for es, en, note, kind, level in s["words"]:
                self.assertTrue(all(es) and all(en) and all(len(x) <= 40 for x in es[:1] + en[:1]) and kind[0] and kind[1], es)
            self.assertTrue(all(sum(w[4] == k for w in s["words"]) >= 8 for k in (0, 1)), "the mole needs easy and medium ones")
        third = {w[0][0] for w in every["4-tres"]["words"]}
        t = Table(2, rounds=5, sets=["4-tres"])
        used = []
        t.play(lambda t: used.append(t.room.word[0][0]) if t.room.phase == "turn_end" else None)
        self.assertEqual(len(used), 10)
        self.assertTrue(set(used) <= third and len(set(used)) == 10, "only words of that set, and none twice")
        t.on(0, "cfg", sets=["nothing", 3]), t.on(0, "cfg", sets="4-tres")
        self.assertEqual(t.room.cfg["sets"], ["4-tres"])
        t.on(0, "cfg", sets=["3-dos", "2-uno"])
        self.assertEqual(t.room.cfg["sets"], ["2-uno", "3-dos"])
        with tempfile.TemporaryDirectory() as d:              # what somebody writes by hand, with the Notepad of an old Windows
            p = pathlib.Path(d) / "9-amigos.txt"
            p.write_bytes("Nombre: Amigos\r\n# nada\r\n\r\n[Gente]\r\n** El piñón / piñon = pine nut : se come\r\n  *Pepe\r\n/\r\n".encode("cp1252"))
            s = words.read(p)
            self.assertEqual((s["es"], s["en"]), ("Amigos", "Amigos"))
            self.assertEqual(s["words"], [(["El piñón", "piñon"], ["pine nut"], "se come", ("Gente", "Gente"), 2), (["Pepe"], ["Pepe"], "", ("Gente", "Gente"), 1)])
        self.assertTrue(words.right("los piononos", (["pionono", "piononos"], ["x"])))

    def test_nonsense(self):
        t = Table(4)
        junk = [None, 3, -1, 99, True, "x", [], {}, [1], 1.5, {"a": 1}]
        keys = [k[4:] for k in dir(t.room) if k.startswith("_on_")]
        rnd = random.Random(4)

        def act(t):
            for _ in range(25):
                t.room.on(rnd.choice(t.people), {"k": rnd.choice(keys + ["_x", "", 3, None]) if rnd.random() < .99 else rnd.choice(junk), **{k: rnd.choice(junk) for k in "itvomnhps"},
                                                 **{k: rnd.choice(junk) for k in ("part", "star", "mode", "sets", "rounds", "links")}})
        for mode in modes.MODES:
            with self.subTest(mode=mode):
                t.room.on(t.people[0], {"k": "lobby"})
                t.on(0, "cfg", mode=mode, rounds=1)
                keys = [k for k in keys if k != "lobby"]
                t.play(act)
        self.assertEqual(t.room.phase, "over")
        t.on(0, "start")
        for p in t.people[1:]:
            t.room.leave(p)
        for _ in range(200):
            if t.room.deadline is not None:
                t.skip()
        self.assertEqual(t.room.phase, "over", "a game without players ends")


class Network(unittest.TestCase):
    def hello(self, name, **more):
        return {"k": "hello", "v": net.VERSION, "token": "token-" + name, "nick": name, "color": 1, "lang": "en", "pw": "secret", **more}

    def test_two_computers(self):
        server = net.Server(room.Room("Kitchen", host_token="token-Ana", password="secret"), 0)
        self.assertIsNone(server.start())
        finder = net.Finder()
        found = wait(finder.rooms)
        self.assertEqual([(f["name"], f["port"], f["locked"]) for f in found], [("Kitchen", server.port, True)])
        ana, leo = (net.Client("127.0.0.1", server.port, self.hello(n)) for n in ("Ana", "Leo"))
        seen = {ana: {}, leo: {}}

        def state(c):
            while not c.inbox.empty():
                m = c.inbox.get()
                seen[c][m["k"]] = m
            return seen[c].get("state", {})
        wait(lambda: len(state(ana).get("players", ())) == 2)
        for wrong, answer in (({"v": 1}, "version"), ({"pw": "x"}, "password"), ({"color": 99}, "bad")):
            other = net.Client("127.0.0.1", server.port, self.hello("Eve-and-more", **wrong))
            wait(lambda: not other.inbox.empty())
            self.assertEqual(other.inbox.get(), {"k": "error", "e": answer})
        for bad in (None, 7, "", [], "x" * 9000):
            ana.send({"k": "voice", "v": bad})
        ana.send({"k": "voice", "v": "AAAAAAAA"})
        wait(lambda: state(leo) and "voice" in seen[leo])
        self.assertEqual(seen[leo]["voice"], {"k": "voice", "i": next(p["id"] for p in state(leo)["players"] if p["nick"] == "Ana"), "v": "AAAAAAAA"}, "voices go to the others")
        self.assertNotIn("voice", state(ana) and seen[ana], "but do not come back")
        ana.send({"k": "start"})
        wait(lambda: state(leo).get("phase") == "choose")
        leo.line.close()                                      # the connection breaks: Leo comes back by himself
        wait(lambda: seen[leo].pop("net", None) or state(leo) and False)
        wait(lambda: all(p["on"] for p in state(ana)["players"]) and state(leo).get("phase") == "choose")
        ana.close(), leo.close()
        server.stop(), finder.stop()
        nobody = net.Client("127.0.0.1", server.port, self.hello("Ana"))
        wait(lambda: not nobody.inbox.empty())
        self.assertEqual(nobody.inbox.get(), {"k": "error", "e": "unreachable"})


class Field(unittest.TestCase):
    """Writing in a text field: the cursor, whole words, the selection, the mouse."""

    def setUp(self):
        pg.init()
        self.ui = ui.UI(pg.display.set_mode((1280, 800)))
        self.ui.focus, self.v, self.most = "f", "", 90

    def frame(self, *events):
        self.ui.begin(list(events))
        self.v = self.ui.field("f", 100, 100, 300, self.v, self.most)
        self.ui.end()

    def key(self, k, mod=0):
        self.frame(pg.event.Event(pg.KEYDOWN, key=k, mod=mod, unicode=""))

    def type(self, s):
        self.frame(*(pg.event.Event(pg.TEXTINPUT, text=c) for c in s))

    def mouse(self, kind, x, y=119):
        pg.mouse.get_pos, old = (lambda: (x, y)), pg.mouse.get_pos
        try:
            self.frame(pg.event.Event(kind, pos=(x, y), button=1) if kind else pg.event.Event(pg.MOUSEMOTION, pos=(x, y)))
        finally:
            pg.mouse.get_pos = old

    def test_keys(self):
        C, S = pg.KMOD_LCTRL, pg.KMOD_LSHIFT
        self.type("un pulpo toca la batería")
        self.key(pg.K_BACKSPACE, C)
        self.assertEqual(self.v, "un pulpo toca la ")
        self.key(pg.K_BACKSPACE, C), self.type("el piano")
        self.assertEqual(self.v, "un pulpo toca el piano")
        self.key(pg.K_HOME), self.key(pg.K_RIGHT, C), self.type("gran ")
        self.assertEqual(self.v, "un gran pulpo toca el piano")
        self.key(pg.K_LEFT), self.key(pg.K_BACKSPACE), self.type("n")
        self.assertEqual(self.v, "un gran pulpo toca el piano")
        self.key(pg.K_RIGHT), self.key(pg.K_RIGHT, C | S), self.type("gato ")
        self.assertEqual(self.v, "un gran gato toca el piano")
        self.key(pg.K_DELETE, C)
        self.assertEqual(self.v, "un gran gato el piano")
        self.key(pg.K_BACKSPACE, C | pg.KMOD_RALT)            # AltGr is not Ctrl
        self.assertEqual(self.v, "un gran gatoel piano")
        self.key(pg.K_a, C), self.type("x")
        self.assertEqual(self.v, "x")
        self.most = 3
        self.key(pg.K_HOME), self.type("abcdef")
        self.assertEqual(self.v, "abx")
        self.v = ""                                           # cleared from outside
        self.key(pg.K_BACKSPACE), self.key(pg.K_DELETE, C), self.type("ok")
        self.assertEqual(self.v, "ok")

    def test_mouse(self):
        self.type("one two three")
        x = lambda k: 112 + round(self.ui.width(self.v[:k], 16)) if k else 112
        self.mouse(pg.MOUSEBUTTONDOWN, x(4)), self.mouse(pg.MOUSEBUTTONUP, x(4)), self.type("X")
        self.assertEqual(self.v, "one Xtwo three")
        self.mouse(pg.MOUSEBUTTONDOWN, x(3)), self.mouse(0, x(8)), self.mouse(pg.MOUSEBUTTONUP, x(8)), self.type("-")
        self.assertEqual(self.v, "one- three")
        for _ in range(2):
            time.sleep(.02)
            self.mouse(pg.MOUSEBUTTONDOWN, x(7)), self.mouse(pg.MOUSEBUTTONUP, x(7))
        self.type("2")
        self.assertEqual(self.v, "one- 2")
        self.type(" and a text that is much longer than the field is wide")
        self.assertGreater(self.ui.edit["off"], 50)
        self.key(pg.K_HOME)
        self.assertEqual(self.ui.edit["off"], 0)


class Hand(unittest.TestCase):
    """Drawing with the mouse: the twists, the work of others under the own one, and the shared canvas of The mole."""

    def setUp(self):
        pg.init()
        self.ui = ui.UI(pg.display.set_mode((1280, 800)))

    def studio(self, twist="none", ground=()):
        sent = []
        st = studio.Studio(False, sent.append, sent.pop, None, twist)
        st.reset([], ground)
        self.frames(st)
        return st, sent

    def frames(self, st, *events):
        for e in [*events, None]:
            self.ui.begin([e] if e else [])
            st.draw_all(self.ui)
            self.ui.end()
        while st.queue:
            st.feed(500)

    def drag(self, st, *pts, button=1):
        """pts: places on the canvas, from 0 to 1."""
        x, y, w, h = st.area
        p = [(x + a * w, y + b * h) for a, b in pts]
        self.frames(st, pg.event.Event(pg.MOUSEBUTTONDOWN, pos=p[0], button=button, clicks=1), *(pg.event.Event(pg.MOUSEMOTION, pos=q) for q in p), pg.event.Event(pg.MOUSEBUTTONUP, pos=p[-1], button=button))

    def shown(self, st):
        """Is there any ink on the screen, where the canvas is?"""
        return int((pg.surfarray.array3d(self.ui.scr.subsurface(self.ui.rect(*st.area)))[8:-8, 8:-8].min(2) < 100).sum())

    def test_mirror(self):
        st, sent = self.studio("mirror")
        self.drag(st, (.1, .2), (.3, .2), (.3, .6))
        xs = [p[0] for p in sent[0]["pts"]]
        self.assertTrue(abs(xs[0] - 1080) < 3 and abs(xs[-1] - 840) < 3, "to the left when the hand goes right")

    def test_one_line(self):
        st, sent = self.studio("line")
        st._set("rect") if st.can("rect") else None
        self.assertEqual((st.tool, st.can("fill"), st.can("pencil")), ("brush", False, True))
        self.drag(st, (.1, .1), (.5, .5)), self.drag(st, (.5, .1), (.1, .5))
        self.assertEqual(len(sent), 1, "one line and no more")
        st.undo(), self.drag(st, (.5, .1), (.1, .5))
        self.assertTrue(len(sent) == 1 and sent[0]["pts"][0][0] == 600, "but another one in its place")

    def test_blind(self):
        st, sent = self.studio("blind")
        self.drag(st, (.1, .1), (.5, .5))
        self.assertTrue(len(sent) == 1 and self.shown(st) == 0)
        x, y, w, h = st.area
        self.ui.begin([pg.event.Event(pg.MOUSEBUTTONDOWN, pos=(x + 50, y + 300), button=1, clicks=1), pg.event.Event(pg.MOUSEMOTION, pos=(x + 300, y + 300))])
        st.draw_all(self.ui)
        self.assertGreater(self.shown(st), 500, "only the stroke in hand can be seen")
        st.finish()
        self.assertEqual(len(sent), 2, "what the hand was drawing when time was over counts")
        st.hidden = False
        self.frames(st)
        self.assertGreater(self.shown(st), 3000)
        self.drag(st, (.1, .8), (.5, .8)), st.undo()
        self.assertEqual(len(sent), 2, "whoever has seen it is finished")

    def test_three_colours(self):
        st, sent = self.studio("three")
        self.assertTrue(len(st.palette) == 3 and st.c in st.palette and not st.can("pick"))
        self.drag(st, (.1, .1), (.5, .5))
        self.assertIn(tuple(sent[0]["c"]), st.palette)

    def test_everybody_sees_the_same(self):
        """The artist works on top of another drawing, with layers, undo and "clear all". The others rebuild it from what the host keeps."""
        rnd = random.Random(5)
        for case in range(6):
            under = [dict(STROKE, l=0), {"t": "ladd"}, dict(STROKE, l=1, c=[0, 90, 200], pts=[[700, 50], [200, 700]]), {"t": "sel", "kind": "rect", "pts": [[0, 0], [300, 300]], "l": 0}]
            st, sent = self.studio("none", under)
            self.assertEqual((st.l, len(st.doc.layers), st.doc.ops, st.doc.sel), (1, 2, [], None))
            before = pg.image.tobytes(st.doc.flat(), "RGB")
            st.undo()
            self.assertEqual(pg.image.tobytes(st.doc.flat(), "RGB"), before, "nobody can undo the work of others")
            for _ in range(40):
                k = rnd.random()
                at = [[rnd.randint(0, 1200), rnd.randint(0, 800)] for _ in range(3)]
                if k < .45:
                    st.do(**dict(STROKE, pts=at, l=st.l, c=[rnd.randrange(256) for _ in range(3)], tool=rnd.choice(("brush", "eraser", "spray", "pencil"))))
                elif k < .6:
                    st.undo()
                elif k < .7:
                    st.redo()
                elif k < .76:
                    st.do(t="ladd")
                elif k < .8:
                    st.do(t="ldel")
                elif k < .86:
                    st.do(t="fill", x=at[0][0], y=at[0][1], c=(9, 200, 90), tol=10, a=255)
                elif k < .92:
                    st.do(t="sel", kind="rect", pts=at[:2])
                elif k < .95:
                    st.do(t="move", dx=50, dy=-20)
                elif k < .97:
                    st.do(t="lvis")
                else:
                    st.do(t="wipe")
            for o in sent:
                self.assertTrue(engine.valid(json.loads(json.dumps(o)), False))
            s = sheets.Sheets()
            s.add(1, json.loads(json.dumps(under + [{"t": "sel", "kind": "none"}] + chain.kept(sent))))
            self.assertEqual(pg.image.tobytes(s.full(1), "RGB"), pg.image.tobytes(st.doc.flat(), "RGB"), case)
            while s.todo or s.busy:
                s.work(50)
            self.assertIn(1, s.pics)

    def test_a_piece_disappears(self):
        """Many hands: the piece goes away on every layer."""
        ops = [dict(STROKE, pts=[[0, 400], [1200, 400]], s=100), {"t": "ladd"}, dict(STROKE, l=1, pts=[[0, 200], [1200, 200]], s=100), {"t": "wipe"}, {"t": "ladd"}, dict(STROKE, l=1, pts=[[0, 300], [1200, 300]], s=100)]
        self.assertEqual(chain.layers(ops), [0, 1])
        t = Table(2, mode="hands", gap=True)
        t.on(0, "start")
        for k in range(3):
            for i in range(2):
                for o in ops:
                    t.on(i, "op", o=o)
            t.skip()
            v = t.view(0)
        x, y = v["gone"]
        d = engine.Doc()
        for o in t.sheets(0)[v["base"]]:
            d.push(o)
        im = pg.surfarray.array3d(d.flat()).min(2)
        self.assertEqual(im[x * 400 + 5:x * 400 + 395, y * 411 + 5:y * 411 + 405].min(), 255, "the piece is white")
        self.assertLess(im[((x + 1) % 3) * 400 + 200, 300], 100, "and the rest is still there")

    def test_shared_canvas(self):
        sent = []
        c = studio.Shared(sent.append, lambda h, p: None)
        for e in (pg.event.Event(pg.MOUSEBUTTONDOWN, pos=(100, 200), button=1, clicks=1), pg.event.Event(pg.MOUSEMOTION, pos=(400, 300)), pg.event.Event(pg.MOUSEBUTTONUP, pos=(400, 300), button=1),
                  pg.event.Event(pg.MOUSEBUTTONDOWN, pos=(600, 200), button=1, clicks=1), pg.event.Event(pg.MOUSEMOTION, pos=(700, 300)), pg.event.Event(pg.MOUSEBUTTONUP, pos=(700, 300), button=1)):
            self.ui.begin([e])
            c.turn(self.ui, 16, 86, 920, 630, (10, 20, 200))
            self.ui.end()
        self.assertTrue(len(sent) == 1 and sent[0]["c"] == [10, 20, 200] and c.live, "one stroke, which stays on screen")
        c.add(sent[0])
        self.assertTrue(len(c.doc.ops) == 1 and not c.live)


class Gif(unittest.TestCase):
    def test_gif(self):
        """Reads the file again with SDL, which knows GIF but shows only the first picture, and counts the pictures by hand."""
        pg.init()
        a = pg.Surface((300, 200))
        a.fill((255, 255, 255))
        pg.draw.circle(a, (240, 84, 79), (150, 100), 60)
        b = a.copy()
        pg.draw.rect(b, (20, 90, 200), (10, 10, 90, 50))
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a.gif")
            gif.write(path, [a, b, a], 350)
            raw = pathlib.Path(path).read_bytes()
            im = pg.image.load(path)
            self.assertTrue(raw.startswith(b"GIF89a") and raw.endswith(b";") and b"NETSCAPE2.0" in raw)
            self.assertEqual(raw.count(b"\x21\xf9\x04\x04\x23\x00"), 3)
            for at in ((0, 0), (150, 100), (299, 199)):
                self.assertEqual(tuple(im.get_at(at))[:3], tuple(a.get_at(at))[:3])


class Window(unittest.TestCase):
    """The real window with its server, and more players that only send messages."""

    def setUp(self):
        home = tempfile.mkdtemp(dir=HOME.name)   # every test begins with an empty computer
        os.environ.update(CLAUDIORILLO_DATA=home, CLAUDIO_PROFILES=home + "/profiles", CLAUDIO_HISTORY=home + "/history")
        self.face = base64.b64encode(bytes(v for y in range(48) for x in range(48) for v in (250, 5 * y, 5 * x))).decode()
        self.ana = profile.make("Ana", self.face)
        profile.sign_in(self.ana)
        self.a = a = app.App((1280, 800))
        a.set["room"] = "Kitchen"
        app.i18n.LANG, a.sound.voice, a.sound.on, a.main = "en", False, False, True
        self.others, self.seen = [], {}

    def tearDown(self):
        self.a.quit_room()
        for c in self.others:
            c.close()
        self.a.finder.stop(), self.a.sound.close(), self.a.lock.close()

    def frames(self, n=3, *events):
        for i in range(n):
            self.a.frame(list(events) if not i else [])
        return False

    def click(self, x, y):
        self.frames(1, pg.event.Event(pg.MOUSEBUTTONDOWN, pos=(x, y), button=1, clicks=1))
        self.frames(1, pg.event.Event(pg.MOUSEBUTTONUP, pos=(x, y), button=1))

    def picture(self, name):
        pictures = os.environ.get("CLAUDIORILLO_PICTURES")
        for lang in ("es", "en"):
            app.i18n.LANG = lang
            self.frames(2)
            if pictures:
                pg.image.save(self.a.scr, os.path.join(pictures, f"{name}-{lang}.png"))

    def company(self, *names):
        """The host opens the room and these people come in."""
        a = self.a
        a.host()
        wait(lambda: self.frames(1) or a.screen == "room")
        leo = profile.make("Leo")
        self.others = [net.Client("127.0.0.1", a.server.port, {"k": "hello", "v": net.VERSION, "token": f"token-{n}", "nick": n, "color": i % 8, "lang": ("en", "es")[i % 2], "pw": "",
                                                               "card": leo.card("claudiorillo") if n == "Leo" else None}) for i, n in enumerate(names, 1)]
        wait(lambda: self.frames(1) or len(a.st["players"]) == 1 + len(names))
        self.states, self.keys = {}, {}
        return a.server.room

    def act(self, rnd):
        """Every player answers the page that they have now, once."""
        for c in [self.a.client, *self.others]:
            while c is not self.a.client and not c.inbox.empty():
                m = c.inbox.get()
                if m["k"] == "state":
                    self.states[c] = m
            s = self.a.st if c is self.a.client else self.states.get(c)
            key = s and (s["phase"], s["round"], *(s.get(k) for k in ("turn", "page", "book", "step", "word_n", "now", "lap")))
            if s and self.keys.get(c) != key:
                self.keys[c] = key
                bot(s, lambda k, **m: c.send({"k": k, **m}), rnd)

    def play(self, r, mode, rnd, **cfg):
        self.a.client.send({"k": "cfg", "mode": mode, "rounds": 1, "draw": 60, **cfg})
        wait(lambda: self.frames(1) or self.a.st["cfg"]["mode"] == mode)
        self.a.client.send({"k": "start"})
        wait(lambda: self.frames(1) or self.a.st["phase"] not in ("lobby", "over"))
        until = time.time() + 90
        while self.a.st["phase"] != "over" and time.time() < until:
            s = self.a.st
            name = f"{mode}-{s['phase']}-{s.get('task', '')}{s.get('step', '')}{'-mole' if s.get('mole') else ''}{'-me' if s['you'] in (s.get('drawer'), s.get('now'), s.get('artist')) else ''}"
            if name not in self.seen:
                self.seen[name] = True
                self.picture(name)
            at = (r.phase, r.cue, r.turn, getattr(r, "k", 0), getattr(r, "at", 0))
            self.act(rnd)
            time.sleep(.06)
            self.frames(2)
            if name + "+" not in self.seen:
                self.seen[name + "+"] = True
                self.picture(name + "-after")
            if r.deadline and at == (r.phase, r.cue, r.turn, getattr(r, "k", 0), getattr(r, "at", 0)):
                r.deadline = min(r.deadline, r.clock())
            time.sleep(.06)
            self.frames(1)
        self.assertEqual(self.a.st["phase"], "over", mode)
        self.picture(mode + "-over")

    def test_every_page(self):
        a = self.a
        self.picture("home")
        a.sum = a.stats.summary()
        a.free = app.Studio()
        for other in ("stats", "free"):
            a.screen = other
            self.picture(other)
        a.screen = "home"
        r = self.company("Leo", "Mia", "Teo")
        self.assertTrue(a.talk, "with others in the room one can talk")
        a.talk.talking = lambda: {"me", a.st["players"][-1]["id"]}
        for panel in (None, "net", "board"):
            a.panel = panel
            self.picture(f"lobby-{panel}")
        rnd = random.Random(1)
        for mode in modes.MODES:
            self.play(r, mode, rnd, **(dict(still=True, frames=6) if mode == "cartoon" else dict(gap=True) if mode == "hands" else {}))
        self.play(r, "broken", rnd, links=5)
        self.assertEqual(a.stats.summary()["games"], len(modes.MODES) + 1)
        self.assertEqual(list(a.faces.values()), [self.face])
        kept = self.ana.matches()
        names = [room.ENGLISH[m] for m in modes.MODES] + ["Broken sentence"]
        self.assertEqual([m["mode"] for m in kept], names)
        self.assertEqual([m["ranked"] for m in kept], [m not in modes.FUN for m in modes.MODES] + [True])
        self.assertTrue(all(m["online"] and {p["name"] for p in m["players"]} == {"Ana", "Leo", "Mia", "Teo"} for m in kept))
        self.assertEqual(len(self.ana.ratings("claudiorillo")), 1 + len(modes.MODES) + 1 - len(modes.FUN), "ELO against Leo, because the others have no profile")
        a.sum = a.stats.summary()
        a.quit_room()
        for other in ("stats", "home"):
            a.screen = other
            self.picture(other + "-later")
        self.assertIsNone(a.client or a.server or a.talk)

    def test_the_room(self):
        """What the host clicks is what everybody gets, and the next room remembers it."""
        a, r = self.a, self.company("Leo", "Mia")
        cfg = lambda: self.frames(2) or r.cfg
        for x, y, key, value in ((820 + 100, 322 + 60, "mode", "guess"),                       # The mole
                                 (372 + 50, 88 + 50, "mode", "guess"),
                                 (250, 464, "sets", ["1-general", "2-uno"]), (100, 464, "sets", ["2-uno"]), (100, 464, "sets", ["1-general", "2-uno"]),
                                 (250, 498, "sets", ["1-general", "2-uno", "4-tres"])):
            self.click(x, y)
            time.sleep(.15)
            if (x, y) != (920, 382):
                self.assertEqual(cfg()[key], value, (x, y))
            else:
                self.assertEqual(cfg()["mode"], "mole")
        self.click(311, 403), time.sleep(.15)
        self.assertEqual(cfg()["draw"], 100)
        self.click(200, 733), time.sleep(.2)
        self.assertEqual(r.phase, "choose")
        a.quit_room()
        self.assertEqual((a.set["cfg"]["mode"], a.set["cfg"]["sets"], a.set["cfg"]["draw"]), ("guess", ["1-general", "2-uno", "4-tres"], 100))
        for c in self.others:
            c.close()
        a.screen, self.others = "home", []
        a.host()
        wait(lambda: self.frames(1) or a.screen == "room")
        self.assertEqual(a.st["cfg"]["sets"], ["1-general", "2-uno", "4-tres"])

    def test_back_in_the_middle(self):
        """The connection breaks while somebody draws on top of the work of others. What they had is still there."""
        a, r = self.a, self.company("Leo")
        a.client.send({"k": "cfg", "mode": "hands", "rounds": 1}), a.client.send({"k": "start"})
        wait(lambda: self.frames(1) or a.st["phase"] == "page")
        for k in range(2):
            wait(lambda: self.frames(1) or a.st["page"] == k + 1)
            a.studio.do(**dict(STROKE, pts=[[100 + 300 * k, 100], [200, 700]]))
            self.others[0].send({"k": "op", "o": STROKE})
            time.sleep(.15)
            if not k:
                r.deadline = r.clock()
        wait(lambda: self.frames(1) or not a.studio.queue)
        before = pg.image.tobytes(a.studio.doc.flat(), "RGB")
        a.client.line.close()
        wait(lambda: self.frames(1) or a.lost)
        wait(lambda: self.frames(1) or not a.lost)
        wait(lambda: self.frames(1) or not a.studio.queue)
        self.assertEqual(pg.image.tobytes(a.studio.doc.flat(), "RGB"), before)
        self.assertEqual((len(a.studio.doc.ops), len(r._page(r.players[0])[1].ops)), (1, 1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
