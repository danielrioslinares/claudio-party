"""Run with:  python -m unittest"""
import ast
import json
import os
import random
import socket
import tempfile
import time
import unittest

HOME = tempfile.TemporaryDirectory()
os.environ["CLAUDIO_PROFILES"], os.environ["CLAUDIO_HISTORY"] = HOME.name + "/profiles", HOME.name + "/history"

from cluno import draw
from common import net, profile
from cluno.geometry import fill_triangles, stroke_triangles
from cluno.looks import PARTS, clean_look
from cluno.net import Client
from cluno.rules import CHANCES, COLOURS, Game, is_legal, random_card
from cluno.server import EMOTES, VERSION, Server


def card(i, c, v):
    return {"id": i, "c": c, "v": v}


def table(n=4):
    now = [0.0]
    g = Game(random.Random(1), clock=lambda: now[0])
    ps = [g.add("P%d" % i) for i in range(n)]
    g.start()
    g.cur, g.dir = ps[0], 1
    g.pile = [dict(card(900, "blue", "7"), col="blue")]
    for k, p in enumerate(ps):
        p.hand = [card(1000 + k * 10 + j, "red", "3") for j in range(4)]
    return g, ps, now


def hit(g, p, v="+4", c="blue"):
    """p plays a +N"""
    p.hand[0] = card(5000 + g.turns, c, v)
    return g.play(p, p.hand[0]["id"])


class Rules(unittest.TestCase):
    def test_legal(self):
        top = dict(card(1, "blue", "7"), col="blue")
        self.assertTrue(is_legal(card(2, "blue", "1"), top))
        self.assertTrue(is_legal(card(2, "red", "7"), top))
        self.assertTrue(is_legal(card(2, "wild", "?"), top))
        self.assertFalse(is_legal(card(2, "red", "3"), top))
        self.assertTrue(is_legal(card(2, "green", "1"), dict(card(1, "wild", "?"), col="green")))

    def test_illegal_card_caught_and_stays(self):
        g, p, _ = table()
        self.assertTrue(g.play(p[0], p[0].hand[0]["id"]))
        self.assertIs(g.accuse(p[3], p[0]), True)               # anybody, at any time
        self.assertEqual((len(p[0].hand), p[0].owe), (3, 4))
        self.assertEqual(g.pile[-1]["v"], "3")
        for _ in range(4):
            self.assertTrue(g.take(p[0]))
        self.assertFalse(g.take(p[0]))
        self.assertEqual((len(p[0].hand), p[0].owe, p[0].cheats), (7, 0, []))
        self.assertIs(g.cur, p[1])                               # the others were not held up

    def test_wrong_and_late_accusations(self):
        g, p, now = table()
        self.assertIs(g.accuse(p[2], p[1]), False)
        self.assertEqual(p[2].owe, 2)
        g.hide(p[1], p[1].hand[0]["id"])
        self.assertIs(g.accuse(p[0], p[1]), True)
        now[0] += 1
        self.assertEqual(g.accuse(p[3], p[1]), "late")           # second to notice: no punishment
        self.assertEqual(p[3].owe, 0)
        now[0] += 5
        self.assertIs(g.accuse(p[3], p[1]), False)

    def test_got_away_when_turn_returns(self):
        g, p, now = table()
        g.play(p[0], p[0].hand[0]["id"])
        now[0] += 9
        for q in p[1:]:
            self.assertTrue(g.live_cheats(p[0]))
            g.draw(q), g.pass_turn(q)
        self.assertIs(g.cur, p[0])
        self.assertEqual(g.live_cheats(p[0]), [])

    def test_hiding_just_before_your_turn_is_still_risky(self):
        g, p, now = table()
        g.hide(p[1], p[1].hand[0]["id"])
        g.draw(p[0]), g.pass_turn(p[0])
        self.assertIs(g.cur, p[1])
        now[0] += 7
        self.assertTrue(g.live_cheats(p[1]))
        now[0] += 2
        self.assertFalse(g.live_cheats(p[1]))

    def test_illegal_skip_with_two_players_can_be_caught(self):
        g, p, now = table(2)
        p[0].hand[0] = card(5, "red", "skip")
        g.play(p[0], 5)
        now[0] += 30
        self.assertIs(g.cur, p[0])
        self.assertTrue(g.accuse(p[1], p[0]))

    def test_peek_only_neighbours(self):
        g, p, _ = table(5)
        self.assertIsNotNone(g.peek(p[0], p[1], 0))
        self.assertIn({"k": "peek", "p": p[0].id, "at": p[1].id}, g.fx)
        self.assertIsNotNone(g.peek(p[0], p[4], 3))
        self.assertIsNone(g.peek(p[0], p[2], 0))
        self.assertIsNone(g.peek(p[0], p[1], 4))
        self.assertTrue(g.accuse(p[1], p[0]))

    def test_hide(self):
        g, p, _ = table()
        for _ in range(3):
            self.assertTrue(g.hide(p[2], p[2].hand[0]["id"]))    # not even my turn
        self.assertFalse(g.hide(p[2], p[2].hand[0]["id"]))       # never the last one
        self.assertEqual([f for f in g.fx if f["k"] != "draw"], [])       # nothing gives it away
        self.assertTrue(g.accuse(p[0], p[2]))
        self.assertEqual(p[2].owe, 4 + 3)                        # what you hid comes back

    def test_take_a_plus(self):
        g, p, _ = table()
        hit(g, p[0], "+5")
        self.assertIs(g.cur, p[1])
        self.assertFalse(g.play(p[1], p[1].hand[0]["id"]))       # only a + can answer
        self.assertFalse(g.draw(p[1]) or g.pass_turn(p[1]))
        for _ in range(5):
            self.assertTrue(g.take(p[1]))
        self.assertEqual((len(p[1].hand), p[1].cheats), (9, []))
        self.assertIs(g.cur, p[2])
        p[2].hand[0] = card(6, "blue", "rev")
        g.play(p[2], 6)
        self.assertIs(g.cur, p[1])

    def test_plus_on_plus(self):
        g, p, _ = table()
        hit(g, p[0], "+4")
        self.assertTrue(hit(g, p[1], "+2"))                      # same colour
        self.assertTrue(hit(g, p[2], "+2", "green"))             # same number
        self.assertEqual((g.cur, g.attack, p[3].owe), (p[3], 8, 8))
        self.assertEqual((p[1].owe, p[2].owe, p[2].cheats), (0, 0, []))
        g.take(p[3])
        self.assertFalse(hit(g, p[3], "+2"))                     # too late to answer
        for _ in range(7):
            g.take(p[3])
        self.assertIs(g.cur, p[0])
        self.assertEqual(g.attack, 0)

    def test_answer_with_wrong_plus_is_cheating(self):
        g, p, _ = table()
        hit(g, p[0], "+4")
        self.assertTrue(hit(g, p[1], "+2", "red"))
        self.assertTrue(g.accuse(p[2], p[1]))
        self.assertEqual((p[1].owe, p[2].owe), (4, 6))

    def test_last_card_answers(self):
        g, p, _ = table()
        hit(g, p[0], "+4")
        p[1].hand = p[1].hand[:1]
        self.assertTrue(hit(g, p[1], "+2", "red"))
        self.assertEqual(g.phase, "verdict")
        self.assertTrue(g.accuse(p[3], p[1]))
        self.assertEqual((g.phase, p[1].owe, p[2].owe), ("play", 4, 6))
        self.assertTrue(g.stop(p[1]))
        self.assertEqual(len(p[1].hand), 1)                      # nobody wins by not taking them

    def test_take_too_few(self):
        g, p, _ = table()
        hit(g, p[0], "+4")
        for _ in range(3):
            g.take(p[1])
        self.assertEqual(g.view(p[1])["took"], 3)
        self.assertEqual(g.view(p[2])["took"], 0)                # the others have to count
        self.assertTrue(g.stop(p[1]))
        self.assertIs(g.cur, p[2])
        self.assertTrue(g.accuse(p[2], p[1]))
        self.assertEqual(p[1].owe, 4 + 1)

    def test_punishments_can_be_dodged_too(self):
        g, p, _ = table()
        g.accuse(p[2], p[1])
        self.assertTrue(g.stop(p[2]))                            # took none
        self.assertEqual((len(p[2].hand), p[2].owe), (4, 0))
        self.assertTrue(g.accuse(p[1], p[2]))
        self.assertEqual(p[2].owe, 4 + 2)

    def test_no_playing_while_you_owe(self):
        g, p, now = table()
        g.accuse(p[0], p[1])
        self.assertFalse(g.play(p[0], p[0].hand[0]["id"]))
        g.take(p[0]), g.take(p[0])
        self.assertIs(g.cur, p[0])
        self.assertTrue(g.play(p[0], p[0].hand[0]["id"]))

    def test_take_time_runs_out(self):
        g, p, now = table()
        hit(g, p[0], "+4")
        g.take(p[1])
        now[0] += 21
        self.assertTrue(g.tick())
        self.assertEqual((len(p[1].hand), p[1].cheats), (8, []))
        self.assertIs(g.cur, p[2])

    def test_leaving_during_an_attack(self):
        for who in (0, 1):
            g, p, _ = table()
            hit(g, p[0], "+4")
            g.remove(p[who])
            if who == 0:
                g.stop(p[1])
            self.assertIs(g.cur, p[2])
            self.assertEqual(g.attack, 0)

    def test_last_card_verdict(self):
        g, p, now = table()
        p[0].hand = [card(5, "red", "3")]
        g.play(p[0], 5)
        self.assertEqual(g.phase, "verdict")
        self.assertIsNone(g.accuse(p[3], p[1]))
        self.assertTrue(g.accuse(p[3], p[0]))
        self.assertEqual((g.phase, p[0].owe), ("play", 4))
        self.assertEqual(g.accuse(p[2], p[0]), "late")
        while p[0].owe:
            g.take(p[0])
        g.cur = p[0]
        g.pile[-1] = dict(card(8, "blue", "1"), col="blue")
        p[0].hand, p[0].cheats, p[0].caught_at = [card(6, "blue", "3")], [], -99
        g.play(p[0], 6)
        self.assertFalse(g.accuse(p[2], p[0]))
        now[0] += 11
        g.tick()
        self.assertEqual((g.phase, p[0].wins), ("over", 1))

    def test_cluno_is_automatic(self):
        said = lambda g: [f["p"] for f in g.fx if f["k"] == "say"]
        g, p, now = table()
        p[0].hand = p[0].hand[:2]
        g.play(p[0], p[0].hand[0]["id"])
        self.assertEqual(said(g), [p[0].id])
        p[2].hand = p[2].hand[:2]
        g.hide(p[2], p[2].hand[0]["id"])
        self.assertEqual(said(g), [p[0].id])                     # at once would give the hiding away
        g.draw(p[1]), g.pass_turn(p[1])
        self.assertIs(g.cur, p[2])
        self.assertEqual(said(g), [p[0].id, p[2].id])
        g.draw(p[2]), g.pass_turn(p[2])
        g.draw(p[3]), g.pass_turn(p[3])
        g.draw(p[0]), g.pass_turn(p[0])
        self.assertEqual(len(said(g)), 2)                        # two cards again, and nobody says it twice

    def test_take_all_at_once(self):
        g, p, _ = table()
        hit(g, p[0], "+5")
        g.take(p[1])
        g.fx.clear()
        self.assertTrue(g.take_all(p[1]))
        self.assertEqual((len(p[1].hand), p[1].owe, p[1].cheats, g.cur), (9, 0, [], p[2]))
        self.assertEqual(g.fx, [{"k": "draw", "p": p[1].id, "n": 4}])
        self.assertFalse(g.take_all(p[1]))

    def j(self, n=4, left=4):
        g, p, now = table(n)
        p[0].hand = [dict(card(70, "blue", "5"), j=True)] + p[0].hand[:left - 1]
        self.assertTrue(g.play(p[0], 70))
        self.assertEqual((g.phase, g.view(p[1])["touched"]), ("touch", []))
        return g, p, now

    def test_last_to_touch_the_j(self):
        g, p, now = self.j()
        for action in (lambda: g.play(p[1], 1010), lambda: g.draw(p[0]), lambda: g.pass_turn(p[0]), lambda: g.hide(p[2], 1020)):
            self.assertFalse(action())                           # everything waits
        for k, q in enumerate((p[2], p[0], p[3])):
            now[0] += 1
            self.assertTrue(g.touch(q))
            self.assertFalse(g.touch(q))
            self.assertEqual(len(g.view(p[1])["touched"]), k + 1)
        now[0] += .4
        self.assertFalse(g.tick())
        now[0] += .2
        self.assertTrue(g.tick())                                # the last one needs not even bother
        self.assertEqual([q.owe for q in p], [0, 2, 0, 0])
        self.assertEqual((g.phase, g.cur, g.race), ("play", p[1], None))
        self.assertFalse(g.play(p[1], p[1].hand[0]["id"]))       # first the two cards
        self.assertTrue(g.take_all(p[1]))
        self.assertTrue(g.play(p[1], p[1].hand[0]["id"]))

    def test_slow_connections_are_made_up_for(self):
        g, p, now = self.j(2)
        now[0] += 1
        g.touch(p[0], 1.0)
        now[0] += .2                                             # arrives later, but was faster
        g.touch(p[1], .9)
        self.assertEqual([q.owe for q in p], [2, 0])
        for lie in (0, -5, None, True, "x", [], float("nan")):   # within reason
            g, p, now = self.j(2)
            now[0] += 1
            g.touch(p[0], 1.0)
            now[0] += .45
            g.touch(p[1], lie)
            self.assertEqual(p[1].owe, 0 if lie == 0 and lie is not True else 2, lie)
        g, p, now = self.j(3)
        now[0] += 1
        g.touch(p[0], 1.0)
        now[0] += 2
        g.touch(p[1], 0), g.touch(p[2], .1)
        self.assertEqual((p[0].owe, sum(q.owe for q in p)), (0, 2))

    def test_nobody_touches_the_j(self):
        g, p, now = self.j()
        g.touch(p[0])
        now[0] += 11
        g.tick()
        self.assertEqual([q.owe for q in p], [0, 2, 2, 2])

    def test_j_as_the_last_card(self):
        g, p, now = self.j(left=1)
        for q in p:
            now[0] += 1
            g.touch(q)
        self.assertEqual((g.phase, g.winner, p[3].owe), ("verdict", p[0], 2))
        g, p, now = self.j(left=1)
        for q in p[::-1]:
            now[0] += 1
            g.touch(q)
        self.assertEqual((g.phase, g.winner, p[0].owe, g.cur), ("play", None, 2, p[1]))     # too slow: no victory

    def test_leaving_while_the_j_is_touched(self):
        g, p, now = self.j()
        g.touch(p[1])
        g.remove(p[0])
        self.assertEqual((g.phase, g.cur, g.race), ("play", p[1], None))
        g, p, now = self.j()
        g.touch(p[0]), g.touch(p[1])
        g.remove(p[2])
        now[0] += .6
        g.tick()
        self.assertEqual((g.phase, p[3].owe), ("play", 2))
        g, p, now = self.j(2)
        g.remove(p[1])
        self.assertEqual((g.phase, g.race), ("over", None))

    def test_chances(self):
        r, n = random.Random(4), 60000
        many = [random_card(r) for _ in range(n)]
        js = [c for c in many if "j" in c]
        self.assertAlmostEqual(len(js) / n, .02, delta=.003)
        self.assertEqual(({c["c"] for c in js}, {c["v"] for c in js}), (set(COLOURS), set("0123456789")))
        self.assertAlmostEqual(sum(c["v"] == "rev" for c in many) / n, .05, delta=.004)
        self.assertAlmostEqual(sum(c["c"] == "wild" for c in many) / n, .07, delta=.004)
        self.assertTrue(is_legal(js[0], dict(card(1, js[0]["c"], "rev"), col=js[0]["c"])))

    def test_banned_cards(self):
        r = random.Random(4)
        kind = lambda c: "j" if "j" in c else "wild" + c["v"].strip("?") if c["c"] == "wild" else c["v"]
        self.assertEqual({kind(random_card(r)) for _ in range(20000)} - set("0123456789"), set(CHANCES))
        self.assertTrue(all(random_card(r, list(CHANCES))["v"].isdigit() for _ in range(3000)))
        g, p, _ = table()
        self.assertFalse(g.ban(["j"]))                           # not in the middle of a round
        g.phase = "over"
        for rubbish in (None, 5, "j", {"j": 1}):
            self.assertFalse(g.ban(rubbish))
        self.assertTrue(g.ban(["j", "+2", "x", [], {}, None]))
        self.assertEqual(g.view(p[1])["banned"], ["+2", "j"])
        g.start()
        self.assertFalse({"+2", "j"} & {kind(g.new_card()) for _ in range(5000)})

    def test_cheating_is_revealed_at_the_end(self):
        g, p, now = table()
        g.peek(p[1], p[2], 0), g.peek(p[1], p[0], 1), g.hide(p[1], p[1].hand[0]["id"])
        g.play(p[0], p[0].hand[0]["id"])
        g.accuse(p[2], p[0]), g.stop(p[0])
        for phase in ("play", "verdict"):
            self.assertNotIn("did", g.view(p[3])["players"][0])
            p[1].hand = [card(5, "red", "3")]
            g.play(p[1], 5)
        now[0] += 11
        g.tick()
        self.assertEqual(g.phase, "over")
        self.assertEqual([q["did"] for q in g.view(p[3])["players"]], [[0, 0, 1, 1, 1], [2, 1, 0, 0, 0], [0] * 5, [0] * 5])
        self.assertEqual(g.view(p[3])["players"][1]["left"], 0)

    def test_view_leaks_nothing(self):
        g, p, _ = table()
        g.play(p[0], p[0].hand[0]["id"])
        g.hide(p[2], p[2].hand[0]["id"])
        s = json.dumps(g.view(p[1])) + json.dumps(g.fx)
        for c in p[2].hand + p[0].hand:
            self.assertNotIn(str(c["id"]), s)
        for word in ("illegal", "cheat", "hid"):
            self.assertNotIn(word, s)

    def test_random_play(self):
        """Thousands of random moves by up to 32 players never break the game."""
        races = 0
        for seed in range(40):
            r, now = random.Random(seed), [0.0]
            g = Game(r, clock=lambda: now[0])
            for i in range(r.randint(2, 32)):
                g.add("P%d" % i)
            g.start()
            for _ in range(2000):
                now[0] += r.random() * 3
                p, q, k = r.choice(g.players), r.choice(g.players), r.random()
                if g.phase == "over":
                    g.start()
                elif g.phase == "touch" and k < .8:
                    races += 1
                    g.touch(r.choice(g.race["left"] or [p]), r.random() * 3)
                elif k < .4 and g.cur and g.cur.hand:
                    g.play(g.cur, r.choice(g.cur.hand)["id"], "red")
                elif k < .5 and g.cur:
                    g.draw(g.cur)
                elif k < .6 and g.cur:
                    g.pass_turn(g.cur)
                elif k < .7:
                    g.take(r.choice((g.cur or p, p)))
                elif k < .73:
                    g.stop(r.choice((g.cur or p, p)))
                elif k < .77 and p.hand:
                    g.hide(p, p.hand[0]["id"])
                elif k < .8:
                    g.peek(p, q, 0)
                elif k < .9:
                    g.accuse(p, q)
                elif k < .91:
                    g.take_all(r.choice((g.cur or p, p)))
                elif k < .92:
                    g.ban(r.sample(sorted(CHANCES), 3))
                elif k < .94 and len(g.players) > 2:
                    g.remove(p)
                elif k < .95:
                    g.add("New")
                g.tick()
                if g.phase == "play":
                    self.assertIn(g.cur, g.players)
                    self.assertTrue(all(x.hand or x.owe for x in g.players))
                    self.assertTrue(g.cur.owe >= g.attack >= 0)
                    self.assertTrue(all(x.took < x.owe or not x.owe for x in g.players))
                self.assertEqual(g.phase == "touch", g.race is not None)
                self.assertTrue(not g.race or set(g.race["left"]) <= set(g.players))
        self.assertGreater(races, 500)


class Network(unittest.TestCase):
    def setUp(self):
        self.s = Server(0, host_key="k", bot_speed=0.02)
        self.assertIsNone(self.s.start_thread())

    def tearDown(self):
        self.s.stop()

    def join(self, name, **kw):
        c = Client("127.0.0.1", self.s.port, dict({"t": "hello", "ver": VERSION, "name": name, "look": [1] * 9}, **kw))
        c.st, c.all = {}, []
        return c

    def until(self, cond, clients, secs=5):
        end = time.time() + secs
        while time.time() < end:
            for c in clients:
                for m in c.poll():
                    c.all.append(m)
                    if m["t"] == "state":
                        c.st = m
                    if m["t"] == "welcome":
                        c.token = m["token"]
            if cond():
                return
            time.sleep(0.01)
        self.fail("timed out")

    def test_join_play_leave_return(self):
        a = self.join("Ana", host="k")
        self.until(lambda: a.st, [a])
        b = self.join("Ana")
        self.until(lambda: len(a.st["players"]) == 2 and b.st, [a, b])
        self.assertEqual({p["name"] for p in a.st["players"]}, {"Ana", "Ana 2"})
        b.send({"t": "start"})                           # not the host
        for _ in range(4):
            a.send({"t": "addbot"})
        self.until(lambda: len(b.st["players"]) == 6, [a, b])
        self.assertEqual(b.st["phase"], "lobby")
        a.send({"t": "start"})
        self.until(lambda: b.st["phase"] == "play", [a, b])
        b.send({"t": "emote", "e": "laugh"})
        self.until(lambda: any(m.get("k") == "emote" and m["e"] == "laugh" for m in a.all), [a, b])
        b.close()
        me = b.st["you"]
        self.until(lambda: any(p["id"] == me and p["away"] for p in a.st["players"]), [a])
        b2 = self.join("Whoever", token=b.token)
        self.until(lambda: b2.st and b2.st["you"] == me, [a, b2])

    def test_settings_and_j(self):
        """The host bans cards, somebody plays a J, and everybody hears who touches it."""
        a = self.join("Ana", host="k")
        self.until(lambda: a.st, [a])
        b = self.join("Leo")
        self.until(lambda: b.st and len(a.st["players"]) == 2, [a, b])
        b.send({"t": "ban", "cards": ["j"]})                   # not the host
        a.send({"t": "ban", "cards": ["rev", "skip"]})
        self.until(lambda: b.st["banned"] == ["rev", "skip"], [a, b])
        a.send({"t": "addbot"}), a.send({"t": "start"})
        self.until(lambda: b.st["phase"] == "play", [a, b])

        def play():
            g = self.s.game
            p = next(q for q in g.players if not q.bot)
            g.begin(p)
            p.hand[0] = dict(card(77777, g.pile[-1]["col"], "4"), j=True)
            g.play(p, 77777)
            self.s.push()
        self.s.loop.call_soon_threadsafe(play)
        self.until(lambda: a.st["phase"] == b.st["phase"] == "touch", [a, b])
        for c, more in ((a, {"s": .01}), (b, {"s": "x"})):
            c.send({"t": "touch", **more})
        self.until(lambda: a.st["phase"] == b.st["phase"] == "play", [a, b])
        for c in (a, b):
            self.assertEqual({m["p"] for m in c.all if m.get("k") == "touch"}, {p["id"] for p in c.st["players"]})
            self.assertEqual([len(m["who"]) for m in c.all if m.get("k") == "slow"], [1])

    def test_full_table_of_32(self):
        cs = [self.join("H", host="k")]
        self.until(lambda: cs[0].st, cs)
        cs += [self.join("P%d" % i) for i in range(31)]
        self.until(lambda: len(cs[0].st["players"]) == 32 and all(c.st for c in cs), cs, 10)
        extra = self.join("Late")
        self.until(lambda: any(m["t"] == "bye" for m in extra.all), [extra])
        cs[0].send({"t": "start"})
        self.until(lambda: all(c.st["phase"] == "play" for c in cs), cs, 10)
        self.assertEqual(len({c["id"] for x in cs for c in x.st["hand"]}), 32 * 7)

    def test_rubbish_input(self):
        a = self.join("Ana", host="k")
        self.until(lambda: a.st, [a])
        for junk in (b"\n", b"[]\n", b"{" * 3000 + b"\n", b"x" * 100000, b"\xff\xfe\n"):
            s = socket.create_connection(("127.0.0.1", self.s.port))
            try:
                s.sendall(junk)
            except OSError:
                pass
            s.close()
        a.send({"t": "addbot"})
        self.until(lambda: len(a.st["players"]) == 2, [a])
        a.send({"t": "start"})
        self.until(lambda: a.st["phase"] == "play", [a])
        for m in ({"t": "play", "id": []}, {"t": "play", "id": {}, "col": []}, {"t": "peek", "seat": "x", "i": "y"},
                  {"t": "peek", "seat": a.st["players"][1]["id"], "i": True}, {"t": "emote", "e": []},
                  {"t": []}, {"t": "take"}, {"t": "takeall"}, {"t": "touch", "s": []}, {"t": "ban", "cards": [[], {}]}, {"t": "ban"}, {"t": "stop"}, {"t": "accuse", "seat": 10 ** 40}, {"t": "hide"}):
            a.send(m)
        n = len(a.all)
        a.send({"t": "ping"})
        self.until(lambda: any(m["t"] == "pong" for m in a.all[n:]), [a])


def area(t):
    return sum(abs((t[i + 2] - t[i]) * (t[i + 5] - t[i + 1]) - (t[i + 4] - t[i]) * (t[i + 3] - t[i + 1])) / 2
               for i in range(0, len(t), 6))


class Geometry(unittest.TestCase):
    def test_fill(self):
        square = [(0, 0), (10, 0), (10, 10), (0, 10)]
        self.assertAlmostEqual(area(fill_triangles(square)), 100)
        self.assertAlmostEqual(area(fill_triangles(square[::-1] + [square[-1]])), 100)
        arrow = [(0, 0), (5, 4), (10, 0), (10, 10), (5, 14), (0, 10)]              # hollow on top
        self.assertAlmostEqual(area(fill_triangles(arrow)), 100)
        self.assertAlmostEqual(area(fill_triangles(square + square)), 100)         # drawn over itself
        self.assertEqual(fill_triangles([(0, 0), (5, 0)]), [])

    def test_stroke(self):
        t = stroke_triangles([(0, 0), (50, 0), (50, 0), (100, 0)], 4)
        self.assertEqual((min(t[1::2]), max(t[1::2])), (-2, 2))
        self.assertAlmostEqual(min(t[::2]), -2)
        self.assertEqual(stroke_triangles([], 4), [])


class Looks(unittest.TestCase):
    def test_every_part_has_its_drawings(self):
        n = [len(x) for x in (draw.HEADS, draw.SKINS, draw.EYES, draw.MOUTHS, draw.HAIR, draw.COLOURS, draw.HATS, draw.COLOURS, draw.EXTRAS)]
        self.assertEqual(n, [k for _, k in PARTS])

    def test_every_reaction_has_its_face(self):
        self.assertEqual(len({str(draw.emote_shapes(e)) for e in EMOTES}), len(EMOTES))

    def test_rubbish_look(self):
        self.assertEqual(clean_look([10 ** 9, -1] + [0] * 7)[2:], [0] * 7)
        for bad in (None, 5, "x", [], [1] * 8, [True] * 9, [[]] * 9):
            look = clean_look(bad)
            self.assertTrue(all(0 <= v < n for v, (_, n) in zip(look, PARTS)) and len(look) == len(PARTS))


class Talking(unittest.TestCase):
    """The host passes voices on to the others, and only voices."""

    def test_passed_on(self):
        s = Server(0, host_key="k")
        self.assertIsNone(s.start_thread())
        self.addCleanup(s.stop)
        ana, leo, eva = people = [Client("127.0.0.1", s.port, {"t": "hello", "ver": VERSION, "name": n, "look": [1] * 9}) for n in ("Ana", "Leo", "Eva")]
        got = {c: [] for c in people}

        def until(what, seconds=5):
            end = time.time() + seconds
            while time.time() < end:
                for c in people:
                    got[c] += c.poll()
                if what():
                    return True
                time.sleep(.01)
            return False
        words = lambda c: [m["v"] for m in got[c] if m["t"] == "voice"]
        self.assertTrue(until(lambda: all(len([p for m in got[c] if m["t"] == "state" for p in m["players"]]) >= 3 for c in people)))
        for bad in (None, 5, [], "", "x" * 9000, {"a": 1}):
            ana.send({"t": "voice", "v": bad})
        said = ["AAAA%04d" % i for i in range(20)]
        for text in said:
            ana.send({"t": "voice", "v": text})
        self.assertTrue(until(lambda: len(words(leo)) >= 20 and len(words(eva)) >= 20))
        self.assertEqual((words(leo), words(eva), words(ana)), (said, said, []))
        you = next(m["you"] for m in got[ana] if m["t"] == "state")
        self.assertEqual({m["p"] for m in got[leo] if m["t"] == "voice"}, {you})
        for i in range(400):                              # a flood is cut, and whoever floods can still play
            ana.send({"t": "voice", "v": "BBBB%04d" % i})
        ana.send({"t": "emote", "e": "giggle"})
        self.assertTrue(until(lambda: any(m.get("k") == "emote" for m in got[leo])))
        self.assertLess(len(words(leo)), 120)
        for c in people:
            c.close()


class Matches(unittest.TestCase):
    """A round over the network ends up in the profiles of both players, the same in both."""

    def test_profiles(self):
        ana, leo = profile.make("Ana"), profile.make("Leo")
        s = Server(0, host_key="k", bot_speed=0.01, rng=random.Random(5))
        self.assertIsNone(s.start_thread())
        self.addCleanup(s.stop)
        self.assertEqual(net.ask("127.0.0.1", s.port)["game"], "cluno")
        hello = lambda who, **kw: dict({"t": "hello", "ver": VERSION, "name": who.name, "look": [1] * 9, "card": who.card("cluno")}, **kw)
        people = {who: Client("127.0.0.1", s.port, hello(who, **more)) for who, more in ((ana, {"host": "k"}), (leo, {}))}
        end, got = time.time() + 20, {}
        while len(got) < 2 and time.time() < end:
            for who, c in people.items():
                for m in c.poll():
                    if m["t"] == "match":
                        got[who] = m
                    elif m["t"] == "state" and m["phase"] == "lobby" and who is ana and len(m["players"]) > 1:
                        c.send({"t": "addbot" if len(m["players"]) == 2 else "start"})
            a, l = ({p.name: p for p in s.game.players}.get(n) for n in ("Ana", "Leo"))
            if s.game.phase == "play":                       # Leo is about to win
                l.hand[1:], l.owe, l.took = [], 0, 0
                l.hand[0].update(c="wild", v="?")
                if s.game.cur is l:
                    people[leo].send({"t": "play", "id": l.hand[0]["id"], "col": "red"})
                elif s.game.cur is a:
                    people[ana].send({"t": "draw"}), people[ana].send({"t": "pass"})
            elif s.game.phase == "verdict":
                s.game.deadline = 0
            time.sleep(.1)                                   # the host ignores whoever sends too much
        self.assertEqual(len(got), 2, (s.game.phase, s.game.turns, [(p.name, len(p.hand), p.owe, p.cheats) for p in s.game.players], [(c.alive, c.error) for c in people.values()]))
        self.assertEqual(got[ana]["match"], got[leo]["match"])
        for m in got.values():
            profile.keep(profile.clean_match(m["match"]), [profile.clean(c) for c in m["cards"]])
        self.assertEqual([len(w.matches("cluno")) for w in (ana, leo)], [1, 1], "once, although both windows are on this PC")
        self.assertEqual((ana.ratings("cluno")[-1], leo.ratings("cluno")[-1]), (980, 1020))
        mine = next(p for p in leo.matches()[0]["players"] if p["id"] == leo.id)
        self.assertEqual((mine["place"], mine["stats"]["Cards played"], mine["stats"]["Wild cards played"], mine["elo"]), (1, 1, 1, 1000))
        self.assertEqual({p["name"]: p["bot"] for p in leo.matches()[0]["players"] if p["id"]}, {"Ana": False, "Leo": False})
        for c in people.values():
            c.close()

    def test_standing(self):
        g, ps, _ = table()
        g.winner, ps[1].hand[1:], ps[3].owe = ps[2], [], 3
        self.assertEqual([(place, left) for _, place, left in g.standing()], [(3, 4), (2, 1), (1, 0), (4, 7)])


class Window(unittest.TestCase):
    """The real window, invisible, clicking everywhere: as host and as guest."""

    def play(self, guest):
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        from cluno import app, rules
        place = tempfile.TemporaryDirectory()
        keep, app.SETTINGS, usual = app.SETTINGS, os.path.join(place.name, "set.json"), dict(rules.CHANCES)
        rules.CHANCES.update(wild=.4, j=.1)                      # many purple cards, and many to touch
        s = Server(0, host_key="k", bot_speed=0.05, rng=random.Random(3))
        self.assertIsNone(s.start_thread())
        a = app.App((960, 600))
        r, phases, chosen = random.Random(7), set(), 0
        try:
            a.fields["name"].text = "Eva"
            boss = Client("127.0.0.1", s.port, {"t": "hello", "ver": VERSION, "name": "Boss", "look": [1] * 9, "host": "k"})
            for _ in range(5):
                boss.send({"t": "addbot"})
                time.sleep(.05)
            if guest:
                a.connect("127.0.0.1", s.port)
            else:
                a.net = Client("127.0.0.1", s.port, a.hello(host="k"))
                a.server = s
            end = time.time() + 12
            while time.time() < end:
                if any(m["t"] == "state" and (m["cur"] == m["you"] or m["phase"] == "touch") for m in boss.poll()):
                    for t in ("touch", "stop", "draw", "pass"):
                        boss.send({"t": t})
                if a.st:
                    phases.add(a.st["phase"])
                    if a.st["phase"] in ("lobby", "over"):
                        boss.send({"t": "start"})
                        a.send("start")
                x, y = r.choice((*[(r.randint(400, 1040), 790)] * 6, (660, 390), (1293, 640), (1293, 714), (558, 410), (784, 390), (784, 390), (995, 630),
                                 (r.randint(30, 300), r.randint(700, 880)), (r.randint(330, 1100), r.randint(30, 700))))
                x, y = a.ox + x * a.k if hasattr(a, "ox") else 0, a.oy + y * a.k if hasattr(a, "oy") else 0
                u = r.choice(((x, y), (x, y), (940, 330)))
                a.step([("move", x, y), ("down", 1, x, y)])
                a.step([("move", *u), ("up", 1, *u)] + [("text", r.choice("123456789"))] * (r.random() < .05))
                time.sleep(.02)                  # the host ignores whoever sends too much
                a.screen.show()
                chosen += a.wild is not None
                self.assertTrue(a.st or a.net, a.note)
            self.assertIn("play", phases)
            self.assertIn("touch", phases)
            self.assertGreater(chosen, 0)
            self.assertGreater(s.game.turns, 20)
        finally:
            boss.close()
            a.server = None
            a.leave()
            a.screen.close()
            s.stop()
            app.SETTINGS = keep
            rules.CHANCES.update(usual)
            place.cleanup()

    def test_as_guest(self):
        self.play(True)

    def test_as_host(self):
        self.play(False)

    def test_no_value_hides_a_method(self):
        folder = os.path.dirname(draw.__file__)
        for f in os.listdir(folder):
            if f.endswith(".py"):
                with open(os.path.join(folder, f), encoding="utf-8") as src:
                    tree = ast.parse(src.read())
                for c in [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]:
                    methods = {n.name for n in c.body if isinstance(n, ast.FunctionDef)}
                    values = {n.attr for n in ast.walk(c) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)
                              and isinstance(n.value, ast.Name) and n.value.id == "self"}
                    self.assertEqual(methods & values, set(), c.name)


if __name__ == "__main__":
    unittest.main()
