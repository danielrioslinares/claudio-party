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
from claudiorillo import app, net, room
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
            t.on(p, "op", o=STROKE), t.on(p, "author", i=r._story(p).author.id), t.on(p, "done")
        t.skip()
        self.assertEqual(r.phase, "describe")
        for p in t.people:
            t.on(p, "draft", t="A dog"), t.on(p, "done")
        t.skip()
        for _ in r.stories[:]:
            self.assertEqual((r.phase, r.step), ("reveal", 0))
            while r.step < 4:
                t.skip()
            s = r.stories[r.si]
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
        self.assertEqual(seen[leo]["voice"], {"k": "voice", "i": state(leo)["players"][0]["id"], "v": "AAAAAAAA"}, "voices go to the others")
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
                    for c in by.values():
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
        self.assertGreaterEqual(len({n.split("-")[1] for n in seen}), 9, seen)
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
