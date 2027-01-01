"""Plays whole games without a person: the rules with a clock of their own, two computers over the network, and every page of the window.

    python test_claudiorillo.py            (all)
    python test_claudiorillo.py Rules      (only the rules)
"""
import base64
import os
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
from claudiorillo import app, net, room, ui
from common import profile

STROKE = {"t": "stroke", "tool": "brush", "c": [200, 30, 30], "s": 14, "a": 255, "pts": [[100, 100], [300, 250], [500, 120]]}


def wait(what, seconds=8):
    until = time.time() + seconds
    while time.time() < until:
        found = what()
        if found:
            return found
        time.sleep(0.02)
    raise AssertionError("nothing happened")


class Table:
    """A room with n players and a clock that only moves when told."""

    def __init__(self, n, **how):
        self.now = 100.0
        self.room = room.Room(host_token="token-0", clock=lambda: self.now, **how)
        self.got = [[] for _ in range(n)]
        self.people = [self.room.join(f"token-{i}", f"P{i}", i, ("es", "en")[i % 2], self.got[i].append) for i in range(n)]

    def view(self, i):
        return next(m for m in reversed(self.got[i]) if m and m["k"] == "state")

    def on(self, who, k, **m):
        self.room.on(self.people[who] if isinstance(who, int) else who, {"k": k, **m})

    def skip(self):
        self.now = max(self.now, self.room.deadline) + 0.01
        self.room.tick()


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
            for m in t.got[t.people.index(others[0])]:
                self.assertNotIn(r.word[0][0], str(m.get("hint")), "nobody sees the word")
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
        t.on(0, "start")
        self.assertEqual(r.phase, "write")
        for p in t.people[:2]:
            t.on(p, "draft", t=f"A cat of {p.nick}"), t.on(p, "done")
        t.skip()                                              # the third one wrote nothing: the game gives a sentence
        self.assertTrue(r.phase == "draw2" and all(s.text for s in r.stories))
        for p in t.people:
            t.on(p, "op", o=STROKE), t.on(p, "done")
            self.assertTrue(not r._story(p).ops and p.id not in r.done, "first say who wrote it")
            t.on(p, "author", i=r._story(p).describer.id), t.on(p, "op", o=STROKE), t.on(p, "author", i=r._story(p).author.id), t.on(p, "done")
            self.assertEqual(r._story(p).ops, [STROKE])
        t.skip()
        self.assertEqual(r.phase, "describe")
        for p in t.people:
            t.on(p, "draft", t="A dog"), t.on(p, "done")
        t.skip()
        for _ in r.stories[:]:
            self.assertEqual((r.phase, r.step), ("reveal", 0))
            for step in range(4):
                self.assertEqual(r.step, step)
                if step in (0, 3):                            # the voice: on as soon as everybody has heard it, not before
                    for p in t.people:
                        self.assertGreater(r.deadline - t.now, 1)
                        t.on(p, "heard", s=[r.round, r.si + 1, 3 - step]), t.on(p, "heard", s=None)
                        self.assertGreater(r.deadline - t.now, 1)
                        t.on(p, "heard", s=[r.round, r.si + 1, step])
                    self.assertLess(r.deadline - t.now, .2)
                t.skip()
            s = r.stories[r.si]
            self.assertAlmostEqual(r.deadline - t.now, 15, 1)
            t.on(0, "next"), r.tick()
            self.assertTrue(r.step == 4 and s.mark is None and r.deadline - t.now > 14, "the host cannot skip the vote")
            for p, v in zip(t.people, marks):
                t.on(p, "vote", v=v)
            t.on(s.artist, "vote", star=True)
            self.assertFalse(s.stars, "no star for the own drawing")
            t.skip()
            self.assertIsNotNone(s.mark)
            gain = s.gain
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
            t.on(p, "heard", s=[1, 1, 0])
        self.assertGreater(t.room.deadline - t.now, 1)
        t.room.leave(t.people[3])
        self.assertLess(t.room.deadline - t.now, .2)

    def test_nonsense(self):
        t = Table(2)
        for m in ({}, {"k": 3}, {"k": "cfg", "rounds": "x"}, {"k": "_x"}, {"k": "pick", "i": []}, {"k": "vote", "v": 3}, {"k": "done"}, {"k": "op", "o": None}):
            t.room.on(t.people[0], m)
        t.on(0, "start")
        t.room.leave(t.people[1])
        for _ in range(30):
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


class Window(unittest.TestCase):
    """The real window with its server, and two more players that only send messages."""

    def test_every_page(self):
        pictures = os.environ.get("CLAUDIORILLO_PICTURES")
        face = base64.b64encode(bytes(v for y in range(48) for x in range(48) for v in (250, 5 * y, 5 * x))).decode()
        ana = profile.make("Ana", face)
        profile.sign_in(ana)
        a = app.App((1280, 800))
        a.set["room"] = "Kitchen"
        app.i18n.LANG, a.sound.voice, a.sound.on, a.main = "en", False, False, True

        def frames(n=3, *events):
            for i in range(n):
                a.frame(list(events) if not i else [])

        def picture(name):
            frames()
            if pictures:
                pg.image.save(a.scr, os.path.join(pictures, name + ".png"))
        picture("home")
        for other in ("stats", "free"):
            if other == "stats":
                a.sum = a.stats.summary()
            else:
                a.free = app.Studio()
            a.screen = other
            picture(other)
            a.screen = "home"
        a.host()
        wait(lambda: frames(1) or a.screen == "room")
        picture("lobby")
        port, leo = a.server.port, profile.make("Leo")
        others = [net.Client("127.0.0.1", port, {"k": "hello", "v": net.VERSION, "token": f"token-{n}", "nick": n, "color": i + 1, "lang": "en", "pw": "", "card": leo.card("claudiorillo") if n == "Leo" else None})
                  for i, n in enumerate(("Leo", "Mia"))]
        r = a.server.room
        wait(lambda: frames(1) or len(a.st["players"]) == 3)
        self.assertTrue(a.talk, "with others in the room one can talk")
        a.talk.talking = lambda: {"me", a.st["players"][-1]["id"]}
        picture("lobby-talking")
        by = {"Leo": others[0], "Mia": others[1], "Ana": a.client}
        seen = set()

        def play(mode):
            a.client.send({"k": "cfg", "mode": mode, "rounds": 1, "draw": 60})
            wait(lambda: r.cfg["mode"] == mode)
            a.client.send({"k": "start"})
            wait(lambda: r.phase != "lobby" and r.phase != "over")
            until = time.time() + 60
            while r.phase != "over" and time.time() < until:
                ph, step = r.phase, getattr(r, "step", 0) if r.phase == "reveal" else 0
                if ph == "choose":
                    by[r.drawer.nick].send({"k": "pick", "i": 0})
                elif ph == "draw":
                    by[r.drawer.nick].send({"k": "op", "o": STROKE})
                    for q in r.guessers:
                        by[q.nick].send({"k": "chat", "t": r.word[1][0]})
                elif ph in ("write", "describe"):
                    for c in by.values():
                        c.send({"k": "draft", "t": "A cat on a roof"}), c.send({"k": "done"})
                elif ph == "draw2":
                    if "ask" not in seen:
                        wait(lambda: frames(1) or a.st["phase"] == "draw2")
                        picture("broken-draw2-ask")
                        seen.add("ask")
                        a.ui.clicked_field = False
                        a.frame([pg.event.Event(pg.MOUSEBUTTONDOWN, pos=(360, 488), button=1), pg.event.Event(pg.MOUSEBUTTONUP, pos=(360, 488), button=1)])
                        wait(lambda: frames(1) or a.st["guess"])
                        by["Ana"].send({"k": "op", "o": STROKE})
                        picture("broken-draw2")
                    for n, c in by.items():
                        if n != "Ana":
                            c.send({"k": "author", "i": 1})
                        c.send({"k": "op", "o": STROKE}), c.send({"k": "done"})
                elif step == 4:
                    for c in by.values():
                        c.send({"k": "vote", "v": 4})
                time.sleep(0.15)
                name = f"{mode}-{ph}{step or ''}" + ("-artist" if ph in ("choose", "draw") and r.drawer.nick == "Ana" else "")
                picture(name) if name not in seen else frames(1)
                seen.add(name)
                r.deadline = min(r.deadline or 0, r.clock()) if r.phase == ph else r.deadline
                time.sleep(0.12)
            self.assertEqual(r.phase, "over", seen)
            picture(mode + "-over")
        for mode in room.MODES:
            play(mode)
            wait(lambda: frames(1) or a.st["phase"] == "over")
        self.assertGreaterEqual(len({n.split("-")[1] for n in seen if "-" in n}), 9, seen)
        self.assertEqual(a.stats.summary()["games"], 2)
        self.assertEqual(list(a.faces.values()), [face])
        kept = ana.matches()
        self.assertEqual([m["mode"] for m in kept], ["Draw and guess", "Broken sentence"])
        self.assertTrue(all(m["ranked"] and m["online"] and {p["name"] for p in m["players"]} == {"Ana", "Leo", "Mia"} for m in kept))
        self.assertEqual(len(ana.ratings("claudiorillo")), 3, "ELO against Leo, because Mia has no profile")
        a.quit_room()
        a.screen = "home"
        frames()
        self.assertIsNone(a.client or a.server or a.talk)
        for c in others:
            c.close()
        a.finder.stop(), a.sound.close(), a.lock.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
