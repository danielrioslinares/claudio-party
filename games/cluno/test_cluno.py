"""Run with:  python -m unittest"""
import array
import ast
import collections
import json
import os
import random
import socket
import tempfile
import time
import unittest

HOME = tempfile.TemporaryDirectory()
os.environ["CLAUDIO_PROFILES"], os.environ["CLAUDIO_HISTORY"] = HOME.name + "/profiles", HOME.name + "/history"

from cluno import draw, sound
from common import net, profile
from cluno.cast import CAST, USUAL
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
        for q in p:
            q.hand = [card(10 * q.id + k, "red", str(k)) for k in range(4)]
        self.assertEqual(g.peek(p[0], p[1])["v"], "3")           # on my left: I sit on their right, next to their last card
        self.assertIn({"k": "peek", "p": p[0].id, "at": p[1].id}, g.fx)
        self.assertEqual(g.peek(p[0], p[4])["v"], "0")           # on my right: next to their first card
        self.assertIsNone(g.peek(p[0], p[2]))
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
        self.assertIs(g.cur, p[1])                               # it is still their turn: play one, or pass
        self.assertFalse(g.draw(p[1]))
        self.assertTrue(g.pass_turn(p[1]))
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
        self.assertEqual((g.cur, g.attack, p[3].owe), (p[3], 0, 0))
        self.assertTrue(hit(g, p[3], "+2"))                      # now it is a normal card again
        self.assertEqual((g.cur, g.attack), (p[0], 2))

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
        self.assertIs(g.cur, p[1])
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
        self.assertIs(g.cur, p[1])
        now[0] += 16                                             # nobody there: it goes on without them
        g.tick()
        self.assertIs(g.cur, p[2])

    def test_leaving_during_an_attack(self):
        for who in (0, 1):
            g, p, _ = table()
            hit(g, p[0], "+4")
            g.remove(p[who])
            if who == 0:
                g.stop(p[1])
            self.assertIs(g.cur, p[1 if who == 0 else 2])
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
        self.assertEqual((len(p[1].hand), p[1].owe, p[1].cheats, g.cur), (9, 0, [], p[1]))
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
        kind = lambda c: "j" if "j" in c else "dark" if "dark" in c else "wild" + c["v"].strip("?") if c["c"] == "wild" else c["v"]
        self.assertEqual({kind(random_card(r)) for _ in range(20000)} - set("0123456789"), set(CHANCES))
        self.assertTrue(all(random_card(r, list(CHANCES))["v"].isdigit() for _ in range(3000)))
        g, p, _ = table()
        self.assertFalse(g.choose("banned", ["j"]))                           # not in the middle of a round
        g.phase = "over"
        for rubbish in (None, 5, "j", {"j": 1}):
            self.assertFalse(g.choose("banned", rubbish))
        self.assertTrue(g.choose("banned", ["j", "+2", "x", [], {}, None]))
        self.assertEqual(g.view(p[1])["banned"], ["+2", "j"])
        g.start()
        self.assertFalse({"+2", "j"} & {kind(g.new_card()) for _ in range(5000)})

    def test_playing_out_of_turn(self):
        g, p, now = table()
        p[2].hand[0] = card(60, "blue", "1")
        self.assertFalse(g.play(p[2], 60))                       # a click that comes too late is not cheating
        self.assertEqual(p[2].cheats, [])
        self.assertTrue(g.play(p[2], 60, jump=True))
        self.assertEqual((g.cur, g.pile[-1]["id"], len(p[2].hand)), (p[3], 60, 3))       # it goes on from there
        self.assertEqual([c[0] for c in p[2].cheats], ["played out of turn"])
        self.assertEqual([f["k"] for f in g.fx if f["k"] != "draw"], ["play"])           # nobody is told
        self.assertTrue(g.accuse(p[0], p[2]))
        self.assertEqual(p[2].owe, 4 + 1)
        self.assertFalse(g.play(p[2], p[2].hand[0]["id"], jump=True))                     # first take them
        p[3].hand[0] = card(61, "blue", "2")
        self.assertTrue(g.play(p[3], 61, jump=True))             # became their turn meanwhile: nothing wrong with it
        self.assertEqual(p[3].cheats, [])
        p[2].owe, p[1].hand[0] = 0, card(62, "green", "9")
        g.play(p[1], 62, jump=True)
        self.assertEqual(len(p[1].cheats), 2)                    # out of turn, and it does not match

    def test_out_of_turn_in_an_attack(self):
        g, p, now = table()
        hit(g, p[0], "+4")
        p[3].hand[0] = card(60, "blue", "1")
        g.play(p[3], 60, jump=True)
        self.assertEqual((g.cur, g.attack, p[1].owe), (p[0], 0, 4))                       # they still have to take them
        self.assertFalse(hit(g, p[1], "+2"))                     # but can't pass them on any more
        p[0].hand[0] = card(61, "blue", "+2")
        g.play(p[0], 61)
        self.assertEqual((g.cur, g.attack, p[1].owe), (p[1], 2, 6))
        self.assertTrue(hit(g, p[1], "+1"))                      # only the new ones
        self.assertEqual((g.cur, g.attack, p[1].owe, p[2].owe), (p[2], 3, 4, 3))

    def test_the_last_card_waits_for_its_turn(self):
        g, p, now = table()
        p[2].hand = [card(60, "blue", "1")]
        self.assertFalse(g.play(p[2], 60, jump=True))
        self.assertEqual((g.phase, g.cur, len(p[2].hand), p[2].cheats), ("play", p[0], 1, []))
        g.begin(p[2])
        self.assertTrue(g.play(p[2], 60, jump=True))
        self.assertEqual((g.phase, g.winner), ("verdict", p[2]))

    def test_cheating_with_a_full_hand_is_free(self):
        full = lambda q, n=24: q.__setattr__("hand", [card(2000 + q.id * 100 + k, "green", "8") for k in range(n)])
        for cheat in (lambda g, q: g.play(q, q.hand[0]["id"], jump=True), lambda g, q: g.hide(q, q.hand[0]["id"]), lambda g, q: g.peek(q, g.around(q, 1))):
            g, p, now = table()
            full(p[2])
            self.assertTrue(cheat(g, p[2]))
            self.assertTrue(g.accuse(p[0], p[2]))                # caught all the same, and it counts
            self.assertEqual((p[2].owe, g.fx[-1]["n"], g.fx[-1]["ok"], p[2].count["Cheats caught"] > 0), (0, 0, True, True))
            left = len(p[2].hand)
            full(p[2], 15)
            cheat(g, p[2])
            g.accuse(p[0], p[2])
            self.assertGreater(p[2].owe, 3)                      # not with fewer cards
        g, p, now = table()                                      # one with a full hand, one without: only that one is paid for
        full(p[2])
        g.hide(p[2], p[2].hand[0]["id"])
        full(p[2], 10)
        g.peek(p[2], p[1])
        g.accuse(p[0], p[2])
        self.assertEqual(p[2].owe, 4)

    def test_time_for_a_turn(self):
        g, p, now = table()
        self.assertEqual((g.view(p[0])["time"], g.view(p[0])["left"]), (60, 60))
        self.assertFalse(g.choose("time", 10))                   # not in the middle of a round
        g.phase = "over"
        for bad in (None, 0, 11, 10.0, True, "10", [], 10 ** 9):
            self.assertFalse(g.choose("time", bad), bad)
        for bad in ("phase", "players", None, [], {}):
            self.assertFalse(g.choose(bad, 10), bad)
        self.assertTrue(g.choose("time", 10))
        g.start()
        first = g.cur
        now[0] += 9.9
        self.assertFalse(g.tick())
        now[0] += .2
        self.assertTrue(g.tick())
        self.assertIsNot(g.cur, first)
        attacked = g.around(g.cur, g.dir)
        g.cur.hand[0] = card(900, g.pile[-1]["col"], "+2")
        g.play(g.cur, 900)
        now[0] += 10.1                                           # the same for whoever has to take cards
        self.assertTrue(g.tick())
        self.assertEqual((g.cur, attacked.owe, len(attacked.hand) >= 9), (attacked, 0, True))

    def test_without_cheating(self):
        g, p, now = table()
        g.phase = "over"
        for bad in (None, 0, 1, "no", []):
            self.assertFalse(g.choose("cheating", bad), bad)
        self.assertTrue(g.choose("cheating", False))
        g.phase = "play"
        p[0].hand = [card(50, "green", "9"), card(51, "red", "1")]
        p[2].hand[0] = card(60, "red", "1")
        before = json.dumps([q.hand for q in p])
        self.assertFalse(g.play(p[0], 50))                       # doesn't match
        self.assertFalse(g.play(p[2], 60, jump=True))
        self.assertFalse(g.hide(p[0], 50))
        self.assertIsNone(g.peek(p[0], p[1]))
        self.assertIsNone(g.accuse(p[0], p[1]))
        self.assertFalse(g.view(p[0])["accuse"])
        self.assertEqual((json.dumps([q.hand for q in p]), [q.cheats for q in p], g.cur), (before, [[]] * 4, p[0]))
        hit(g, p[0], "+4")
        g.take(p[1])
        self.assertFalse(g.stop(p[1]))                           # take them all
        self.assertEqual((p[1].owe, p[1].took), (4, 1))
        g.take_all(p[1])
        self.assertIs(g.cur, p[1])
        g.pass_turn(p[1])
        self.assertIs(g.cur, p[2])
        p[2].hand, g.cheated = [card(70, g.pile[-1]["col"], "3")], False
        g.fx.clear()
        self.assertTrue(g.play(p[2], 70))                        # nobody could object, so nobody is asked
        self.assertEqual((g.phase, g.winner, p[2].wins, g.cur), ("over", p[2], 1, None))
        self.assertEqual([f["k"] for f in g.fx], ["play", "win"])
        self.assertNotIn("did", g.view(p[0])["players"][0])
        self.assertEqual(g.view(p[0])["players"][2]["left"], 0)
        g.choose("cheating", True)                               # for the next round: this one is still shown as it was
        self.assertNotIn("did", g.view(p[0])["players"][0])
        g.start()
        g.phase = "over"
        self.assertIn("did", g.view(p[0])["players"][0])

    def test_lights_out(self):
        g, p, now = table()
        p[0].hand[0] = dict(card(60, "blue", "3"), dark=True)
        self.assertEqual(g.view(p[1])["dark"], 0)
        g.play(p[0], 60)
        self.assertEqual((g.cur, round(g.view(p[1])["dark"], 2), round(g.deadline - now[0], 2)), (p[1], 2.35, 62.35))       # it costs nobody any time
        g.fx.clear()
        now[0] += 2
        self.assertIsNotNone(g.peek(p[1], p[2]))
        self.assertTrue(g.hide(p[3], p[3].hand[0]["id"]))
        self.assertEqual(g.fx, [])                               # nobody sees the eyes of whoever peeks
        now[0] += .4
        self.assertEqual(g.view(p[1])["dark"], 0)
        g.peek(p[1], p[2])
        self.assertEqual([f["k"] for f in g.fx], ["peek"])
        self.assertTrue(g.accuse(p[0], p[3]))                    # but a card is missing
        g.phase = "over"
        cards = lambda: sum("dark" in g.new_card() for _ in range(4000))
        self.assertGreater(cards(), 30)
        g.choose("cheating", False)
        self.assertEqual(cards(), 0)                             # no use for it

    def test_first_three(self):
        """Whoever has no cards wins, and then come those with the fewest."""
        g, p, now = table(6)
        for q, n in zip(p[1:], (4, 2, 4, 9, 5)):
            q.hand = [card(5000 + k, "red", "3") for k in range(n)]
        p[5].owe, p[5].took = 3, 1                               # cards they still owe count too
        g.begin(p[0])
        p[0].hand = [card(6000, g.pile[-1]["col"], "3")]
        self.assertTrue(all("place" not in x for x in g.view(p[1])["players"]))
        g.play(p[0], 6000)
        now[0] += 11
        g.tick()
        self.assertEqual((g.phase, g.winner), ("over", p[0]))
        places = lambda: [(x["place"], x["left"]) for x in g.view(p[1])["players"]]
        self.assertEqual(places(), [(1, 0), (3, 4), (2, 2), (3, 4), (6, 9), (5, 7)])
        g.add("New")                                             # sits down now, and has not played
        self.assertEqual(places(), [(1, 0), (3, 4), (2, 2), (3, 4), (6, 9), (5, 7), (7, 0)])
        self.assertFalse(g.choose("points", 15))                 # there is nothing else to win

    def test_titles_after_the_round(self):
        g, p, now = table(5)
        for q, what in zip(p, ({"Cheats tried": 9, "Cheats caught": 1, "Turns": 10, "Seconds": 50, "Cards they had to take": 7, "J cards touched": 2, "Seconds to touch a J": 1.0},
                               {"Cheats tried": 5, "Cheats caught": 4, "Turns": 10, "Seconds": 120, "False accusations": 3, "J cards touched": 4, "Seconds to touch a J": 8.0},
                               {"Turns": 9, "Seconds": 20, "Right accusations": 1, "Cards they had to take": 7}, {"Cheats tried": 1, "Turns": 3}, {"Cheats tried": 2, "Cheats caught": 1, "Turns": 3})):
            q.count.update(what)
        self.assertEqual([(title, q.name, why) for title, q, why in g.titles()], [
            ("Best liar", "P0", "8 cheats that nobody noticed"), ("Worst liar", "P1", "4 cheats were called"), ("Most paranoid", "P1", "3 false accusations"),
            ("Best detective", "P2", "1 cheater caught"), ("The only honest one", "P2", "not one cheat"),
            ("Fastest hand", "P0", "0.5 s to touch a J"), ("Slowest thinker", "P1", "12 s for each turn")])          # two are equally unlucky
        for q in p:
            q.count.clear()
        self.assertEqual(g.titles(), [])
        q.count["Cheats tried"] = 3
        self.assertEqual(g.view(p[0])["titles"], [])             # never during a round

    def test_a_hand_has_a_limit(self):
        g, p, now = table()
        self.assertEqual(g.view(p[0])["most"], 24)
        for bad in (None, 9, 61, -1, 12.0, True, "20", []):
            g.phase = "over"
            self.assertFalse(g.choose("most", bad), bad)
        self.assertTrue(g.choose("most", 10))
        g.phase = "play"
        self.assertFalse(g.choose("most", 20))                            # not in the middle of a round
        full = lambda q, n=10: q.__setattr__("hand", [card(2000 + q.id * 100 + k, "red", "3") for k in range(n)])
        full(p[1], 8)
        hit(g, p[0], "+5")
        self.assertEqual((p[1].owe, g.attack), (5, 5))
        self.assertTrue(g.take_all(p[1]))
        self.assertEqual((len(p[1].hand), p[1].owe, p[1].cheats, g.cur), (10, 0, [], p[1]))        # two fit, and that is all
        g.pass_turn(p[1])
        full(p[3])
        hit(g, p[2], "+5")
        self.assertTrue(g.stop(p[3]))                            # full: it is no cheating to take none
        self.assertEqual((len(p[3].hand), p[3].cheats, g.cur), (10, [], p[3]))
        g.pass_turn(p[3])
        full(p[0])
        self.assertFalse(g.draw(p[0]))
        self.assertTrue(g.pass_turn(p[0]))
        g.accuse(p[0], p[2])                                     # a punishment that does not fit
        self.assertEqual((p[0].owe, g.fx[-1]["n"]), (0, 0))
        full(p[2], 9)
        g.accuse(p[2], p[0])
        self.assertEqual((p[2].owe, g.fx[-1]["n"]), (1, 1))
        full(p[1])
        hit(g, p[1], "+5")                                       # an attack on a full hand can still be passed on, whole
        full(p[2])
        self.assertTrue(hit(g, p[2], "+5"))
        self.assertEqual((g.cur, g.attack), (p[3], 10))
        now[0] += 21
        g.tick()
        self.assertEqual((len(p[3].hand), p[3].owe), (10, 0))
        g.phase = "over"
        self.assertTrue(g.choose("most", 0))
        full(p[1], 200)
        self.assertGreater(g.room(p[1]), 1000)

    def test_cheating_is_revealed_at_the_end(self):
        g, p, now = table()
        g.peek(p[1], p[2]), g.peek(p[1], p[0]), g.hide(p[1], p[1].hand[0]["id"])
        g.play(p[0], p[0].hand[0]["id"])
        g.accuse(p[2], p[0]), g.stop(p[0])
        self.assertIs(g.accuse(p[3], p[2]), False)
        self.assertIs(g.accuse(p[3], p[0]), True)
        self.assertEqual(g.accuse(p[1], p[0]), "late")           # late is not false
        for phase in ("play", "verdict"):
            self.assertNotIn("did", g.view(p[3])["players"][0])
            p[1].hand = [card(5, "red", "3")]
            g.play(p[1], 5)
        now[0] += 11
        g.tick()
        self.assertEqual(g.phase, "over")
        self.assertEqual([q["did"] for q in g.view(p[3])["players"]], [[0, 0, 1, 0, 1, 2, 0], [2, 1, 0, 0, 0, 0, 0], [0] * 7, [0, 0, 0, 0, 0, 0, 1]])
        self.assertEqual(g.view(p[3])["players"][1]["left"], 0)

    def test_view_leaks_nothing(self):
        g, p, _ = table()
        g.play(p[0], p[0].hand[0]["id"])
        g.hide(p[2], p[2].hand[0]["id"])
        view = g.view(p[1])
        self.assertIs(view.pop("cheating"), True)                # only the match setting
        s = json.dumps(view) + json.dumps(g.fx)
        for c in p[2].hand + p[0].hand:
            self.assertNotIn(str(c["id"]), s)
        for word in ("illegal", "cheat", "hid"):
            self.assertNotIn(word, s)

    def test_random_play(self):
        """Thousands of random moves by up to 8 players never break the game."""
        races = honest = 0
        for seed in range(40):
            r, now = random.Random(seed), [0.0]
            g = Game(r, clock=lambda: now[0])
            for i in range(r.randint(2, 8)):
                g.add("P%d" % i)
            g.start()
            for _ in range(2000):
                now[0] += r.random() * 3
                p, q, k = r.choice(g.players), r.choice(g.players), r.random()
                if g.phase == "over":
                    settings = {"banned": r.sample(sorted(CHANCES), 3), "most": r.choice((0, 10, 12, 24)), "cheating": r.random() < .6, "time": r.choice((10, 30, 180))}
                    self.assertTrue(all(g.choose(*q) for q in settings.items()))
                    g.start()
                elif g.phase == "touch" and k < .8:
                    races += 1
                    g.touch(r.choice(g.race["left"] or [p]), r.random() * 3)
                elif k < .4 and g.cur and g.cur.hand:
                    g.play(g.cur, r.choice(g.cur.hand)["id"], "red")
                    if k < .05 and p.hand:
                        g.play(p, r.choice(p.hand)["id"], "red", jump=True)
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
                    g.peek(p, q)
                elif k < .9:
                    g.accuse(p, q)
                elif k < .91:
                    g.take_all(r.choice((g.cur or p, p)))
                elif k < .94 and len(g.players) > 2:
                    g.remove(p)
                elif k < .95:
                    g.add("New")
                g.tick()
                self.assertTrue(not g.most or all(len(x.hand) <= g.most for x in g.players))
                if g.phase == "play":
                    self.assertIn(g.cur, g.players)
                    self.assertTrue(all(x.hand or x.owe for x in g.players))
                    self.assertTrue(g.cur.owe >= g.attack >= 0)
                    self.assertTrue(all(x.took < x.owe or not x.owe for x in g.players))
                if not g.cheating:
                    honest += 1
                    self.assertFalse(g.phase == "verdict" or any(x.cheats for x in g.players))
                self.assertEqual(g.phase == "touch", g.race is not None)
                self.assertTrue(not g.race or set(g.race["left"]) <= set(g.players))
        self.assertGreater(races, 300)
        self.assertGreater(honest, 3000)


class Cast(unittest.TestCase):
    """The 31 computer players, of which up to 7 sit down."""

    def test_who_they_are(self):
        self.assertEqual(len(CAST), 31)
        self.assertEqual(len({c["name"] for c in CAST.values()}), 31)
        self.assertEqual(len({c["about"] for c in CAST.values()}), 31)
        for c in CAST.values():
            self.assertTrue(len(c["name"]) <= 16 and len(c["about"]) < 48 and "lun" in c["name"] or c["name"] == "Clowno", c["name"])
            self.assertEqual(set(c["play"]), set(USUAL))
            self.assertTrue(set(c["play"]["likes"]) | {c["play"]["tell"] or "cool"} <= set(EMOTES))
        play = [json.dumps(c["play"]) for k, c in CAST.items() if k != "professor"]
        self.assertEqual(len(set(play)), 30)                     # no two alike

    def test_drawings_fit(self):
        for key, c in CAST.items():
            s = c["skin"]
            for part in ("behind", "under", "front", "calm", "glasses"):
                for q, how, *rest in s[part]:
                    edge = (rest[1] / 2 if how == "line" and rest else rest[1] / 2 + 3 if how == "tube" else 1.6) - 1.5
                    self.assertTrue(all(-60 <= x - edge and x + edge <= 60 and -96 <= y - edge and y + edge <= 54 for x, y in q), (key, part, how, q[0]))
                    self.assertIn(rest[0] if rest else how if how != "line" else "ink", draw.DAY)
            self.assertTrue(1 <= len(s["pupils"]) <= 3)

    def turns(self, key, n=1500, rig=None):
        """n turns of one of them, next to two people who do nothing -> what they did, what they played, who they accused"""
        s = Server(0, rng=random.Random(5))
        g, now = s.game, [1000.0]
        g.clock = lambda: now[0]
        people = [g.add("Ana"), g.add("Leo")]
        p = g.add(CAST[key]["name"], key, bot=True)
        seen, played = [], []
        s.everyone = lambda m, but=None: seen.append(m)
        g.start()
        total = collections.Counter()
        for k in range(n):
            for q in g.players:
                q.hand = q.hand[:0]
                g.give(q, 6, show=False)
                q.owe = q.took = 0
                q.cheats = []
            g.phase, g.race, g.dark = "play", None, 0.0
            g.pile = [dict(card(1, "blue", "7"), col="blue")]
            g.begin(p)
            if rig:
                rig(s, g, p, people)
            s.bot_accuses(p)
            s.bot_act(p)
            s.happened()
            if len(g.pile) > 1:
                played.append(g.pile[-1])
            now[0] += 20
        for q in g.players:
            total.update(q.count) if q is p else None
        return total, played, seen

    def test_how_they_play(self):
        usual = self.turns("octocluno")[0]
        self.assertTrue(usual["Cards hidden"] and usual["Wrong cards played"] and usual["Times peeked"])
        for key in ("george", "bot", "clunicorn"):
            self.assertEqual(self.turns(key)[0]["Cheats tried"], 0, key)
        self.assertGreater(self.turns("captain")[0]["Cards hidden"], 3 * usual["Cards hidden"])
        self.assertGreater(self.turns("meow")[0]["Times peeked"], 6 * usual["Times peeked"])
        self.assertGreater(self.turns("clowno")[0]["Wrong cards played"], 3 * usual["Wrong cards played"])
        self.assertGreater(self.turns("donclunote")[0]["False accusations"], 5 * usual["False accusations"])
        share = lambda key, like: (lambda cards: sum(map(like, cards)) / len(cards))(self.turns(key)[1])
        for key, like, more in (("clunotaur", lambda c: c["c"] == "red", 1.15), ("julius", lambda c: c["v"][0] == "+", 1.5), ("clunombus", lambda c: c["v"] == "rev", 1.5),
                                ("gates", lambda c: c["v"][0] == "+", 1.5), ("mercluno", lambda c: c["c"] == "wild", 1.5)):
            self.assertGreater(share(key, like), more * share("octocluno", like), key)
        self.assertLess(share("claus", lambda c: c["v"][0] == "+"), .6 * share("octocluno", lambda c: c["v"][0] == "+"))

        def guilty(s, g, p, people):
            g.cheat(people[0], "hid", "Cards hidden", 1)
        caught = {key: self.turns(key, rig=guilty)[0]["Right accusations"] for key in ("sherlock", "george", "octocluno", "clunicorn")}
        self.assertTrue(caught["sherlock"] > caught["george"] > caught["octocluno"] > caught["clunicorn"] == 0, caught)
        self.assertTrue(.3 < caught["sherlock"] / 1500 < .37, caught)               # Daniel: with more, nobody dares to cheat
        self.assertEqual(max(c["play"]["sharp"] for c in CAST.values()), CAST["sherlock"]["play"]["sharp"])
        faces = [m["e"] for m in self.turns("clunocchio")[2] if m.get("k") == "emote"]
        self.assertGreater(faces.count("shock"), 200)            # his face gives him away

        def winning(s, g, p, people):
            people[1].hand = people[1].hand[:1]
        whom = collections.Counter(m["who"] for m in self.turns("clunoparte", rig=winning)[2] if m.get("k") == "accuse")
        self.assertEqual(len(whom), 1)                           # only whoever has the fewest cards

    def test_one_look_at_each_cheat(self):
        found = 0
        for seed in range(600):
            s = Server(0, rng=random.Random(seed))
            g = s.game
            ana, p = g.add("Ana"), g.add("S", "sherlock", bot=True)
            g.start()
            g.cheat(ana, "played out of turn", "Cards played out of turn")
            found += any([s.notices(p, ana) for _ in range(20)])                    # however long it can be called
        self.assertTrue(160 < found < 240, found)

    def test_gates_is_immune(self):
        for key, immune in (("gates", True), ("count", False)):
            s = Server(0, rng=random.Random(5))
            g = s.game
            ana, p = g.add("Ana"), g.add(CAST[key]["name"], key, bot=True)
            s.host_action("start", {}, g)
            self.assertEqual((p.immune, ana.immune), (immune, False))
            g.cheat(p, "hid", "Cards hidden", 1)
            g.fx.clear()
            self.assertTrue(g.accuse(ana, p))
            said = [m for m in g.fx if m["k"] == "accuse"][0]
            self.assertEqual((p.owe == 0, ana.owe, said.get("immune", False), p.cheats), (immune, 0, immune, []))
            self.assertEqual((p.count["Cheats caught"], ana.count["Right accusations"]), (1, 1))
        self.assertEqual(draw.emote_shapes("teeth")[0], None)        # in his own colour
        self.assertNotIn("teeth", EMOTES)                            # and nobody else can send it

    def test_jobs_loses_his_temper(self):
        losing = lambda s, g, p, people: g.give(p, 1, show=False)
        plus = lambda cards: sum(c["v"][0] == "+" for c in cards) / len(cards)
        calm, angry = plus(self.turns("jobs")[1]), plus(self.turns("jobs", rig=losing)[1])
        self.assertGreater(angry, 4 * calm, (angry, calm))
        s = Server(0, rng=random.Random(5))
        g = s.game
        ana, p = g.add("Ana"), g.add("J", "jobs", bot=True)
        g.start()
        self.assertEqual(s.nature(p)["first"], "not +")              # as many as the others is not losing
        g.give(p, 1, show=False)
        self.assertEqual(s.nature(p)["first"], "+")

    def test_grudges(self):
        for key, happens in (("clunedusa", lambda g, p, ana: g.accuse(ana, p)), ("cactus", lambda g, p, ana: hit(g, ana, "+2"))):
            s = Server(0, rng=random.Random(5))
            g = s.game
            ana, p, leo = g.add("Ana"), g.add(CAST[key]["name"], key, bot=True), g.add("Leo")
            g.start()
            g.dir = 1
            g.begin(ana)
            happens(g, p, ana)
            s.happened()
            self.assertEqual(s.grudges, {p: ana})
            s.grudges = {}
            happens(g, leo, ana), s.happened()
            self.assertEqual(s.grudges, {})                      # people decide for themselves

    def test_in_the_dark(self):
        cheats = collections.Counter()
        for seed in range(60):
            s = Server(0, rng=random.Random(seed))
            g = s.game
            people = [g.add("Ana")] + [g.add(k, k, bot=True) for k in ("count", "george", "mars")]
            g.start()
            g.dark = time.monotonic() + 2
            s.bots_in_the_dark(), s.bots_in_the_dark()           # only once in each dark
            for p in people:
                cheats[p.name] += len(p.cheats)
        self.assertEqual((cheats["count"], cheats["george"], cheats["Ana"]), (60, 0, 0))
        self.assertTrue(8 < cheats["mars"] < 30)

    def test_who_sits_down(self):
        met = set()
        for seed in range(60):
            s = Server(0, rng=random.Random(seed))
            s.game.add("Ana")
            while s.host_action("addbot", {}, s.game):
                pass
            met |= {p.look for p in s.game.players if p.bot}
        self.assertEqual(met, set(CAST))                         # all of them come sooner or later
        s = Server(0, rng=random.Random(5))
        host = s.game.add("Ana")
        for _ in range(7):
            self.assertTrue(s.host_action("addbot", {}, s.game))
        self.assertFalse(s.host_action("addbot", {}, s.game))
        self.assertEqual(len({p.look for p in s.game.players if p.bot}), 7)
        for p in s.game.players[2:]:
            s.game.remove(p)
        professor = s.game.players[1]
        professor.look = "professor"
        natures = set()
        for _ in range(30):
            s.game.phase = "over"
            s.host_action("start", {}, s.game)
            natures.add(s.disguise[professor])
        self.assertGreater(len(natures), 10)                     # somebody else every round
        professor.away = True
        self.assertEqual(s.nature(professor)["hide"], 0)
        self.assertEqual(s.nature(host)["hide"], 0)              # the computer never cheats for people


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
        b.send({"t": "choose", "k": "banned", "v": ["j"]})                   # not the host
        a.send({"t": "choose", "k": "banned", "v": ["rev", "skip"]})
        self.until(lambda: b.st["banned"] == ["rev", "skip"], [a, b])
        b.send({"t": "choose", "k": "most", "v": 40}), a.send({"t": "choose", "k": "most", "v": 12}), a.send({"t": "choose", "k": "time", "v": 90})
        self.until(lambda: (b.st["most"], b.st["time"], b.st["cheating"]) == (12, 90, True), [a, b])
        a.send({"t": "addbot"}), a.send({"t": "start"})
        self.until(lambda: b.st["phase"] == "play", [a, b])
        late, top = (a if b.st["cur"] == b.st["you"] else b), b.st["pile"][-1]["id"]
        if late.st["cur"] != late.st["you"]:
            for jump in (None, 1, "yes", False):
                late.send({"t": "play", "id": late.st["hand"][0]["id"], "col": "red", "jump": jump})
            late.send({"t": "ping"})
            self.until(lambda: any(m["t"] == "pong" for m in late.all), [a, b])
            self.assertEqual(len(late.st["hand"]), 7)            # only on purpose
            late.send({"t": "play", "id": late.st["hand"][0]["id"], "col": "red", "jump": True})
            self.until(lambda: b.st["pile"][-1]["id"] != top, [a, b])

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
        self.until(lambda: a.st["phase"] == b.st["phase"] == "play" and all(any(m.get("k") == "slow" for m in c.all) for c in (a, b)), [a, b])
        for c in (a, b):
            self.assertEqual({m["p"] for m in c.all if m.get("k") == "touch"}, {p["id"] for p in c.st["players"]})
            self.assertEqual([len(m["who"]) for m in c.all if m.get("k") == "slow"], [1])

    def test_wins_survive_a_lost_connection(self):
        a = self.join("Ana", host="k")
        self.until(lambda: a.st, [a])
        b = self.join("Leo")
        self.until(lambda: b.st, [a, b])
        a.send({"t": "addbot"}), a.send({"t": "start"})
        self.until(lambda: b.st["phase"] == "play", [a, b])
        g, me = self.s.game, b.st["you"]

        def over():
            g.winner, g.get(me).hand = g.get(me), []
            g.won()
            self.s.push()
        self.s.loop.call_soon_threadsafe(over)
        self.until(lambda: b.st["phase"] == "over", [a, b])
        b.close()
        self.until(lambda: len(a.st["players"]) == 2, [a])
        wins = lambda c, name: next(p["wins"] for p in c.st["players"] if p["name"] == name)
        b2, c = self.join("Leo", token=b.token), self.join("Nora", token="nonsense")
        self.until(lambda: len(a.st["players"]) == 4 and b2.st and c.st, [a, b2, c])
        self.assertEqual((wins(a, "Leo"), wins(a, "Nora")), (1, 0))

    def test_full_table(self):
        cs = [self.join("H", host="k")]
        self.until(lambda: cs[0].st, cs)
        cs += [self.join("P%d" % i) for i in range(7)]
        self.until(lambda: len(cs[0].st["players"]) == 8 and all(c.st for c in cs), cs, 10)
        extra = self.join("Late")
        self.until(lambda: any(m["t"] == "bye" for m in extra.all), [extra])
        cs[0].send({"t": "start"})
        self.until(lambda: all(c.st["phase"] == "play" for c in cs), cs, 10)
        self.assertEqual(len({c["id"] for x in cs for c in x.st["hand"]}), 8 * 7)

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
                  {"t": []}, {"t": "take"}, {"t": "takeall"}, {"t": "touch", "s": []}, {"t": "choose", "k": "banned", "v": [[], {}]}, {"t": "choose"}, {"t": "choose", "k": [], "v": {}}, {"t": "choose", "k": "phase", "v": "over"}, {"t": "stop"}, {"t": "accuse", "seat": 10 ** 40}, {"t": "hide"}):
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


class Hearing(unittest.TestCase):
    def test_sounds_are_short_and_soft(self):
        for name, (make, many, loud) in sound.SOUNDS.items():
            for seed in range(many):
                data = array.array("h", sound.samples(make, seed))
                self.assertLess(len(data) / sound.RATE, 1.1 if name == "win" else .8, name)
                self.assertTrue(31000 < max(map(abs, data)) <= 32000 and abs(data[0]) < 900 and abs(data[-1]) < 300, name)        # no clicks
                self.assertLess(max(map(abs, data)) / 32768 * sound.LOUD * loud, .17)

    def test_without_a_sound_card(self):
        before = os.environ.get("SDL_AUDIO_DRIVER")
        os.environ["SDL_AUDIO_DRIVER"] = "nonsense"
        try:
            s = sound.Sounds()
            s.play("card"), s.play("caught", .5, .2), s.close()
        finally:
            os.environ.pop("SDL_AUDIO_DRIVER") if before is None else os.environ.update(SDL_AUDIO_DRIVER=before)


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
                if l.owe:                                    # nobody attacked Leo after all
                    l.owe, l.took, s.game.attack, s.game.open = 0, 0, 0, False
                l.hand[1:] = []
                l.hand[0].update(c="wild", v="?")
                if s.game.cur is l:
                    people[leo].send({"t": "play", "id": l.hand[0]["id"], "col": "red"})
                elif s.game.cur is a:
                    people[ana].send({"t": "takeall" if a.owe else "draw"}), people[ana].send({"t": "pass"})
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
        wait, rules.VERDICT_TIME = rules.VERDICT_TIME, .5        # so that several rounds fit
        rules.CHANCES.update(wild=.4, j=.1)                      # many purple cards, and many to touch
        s = Server(0, host_key="k", bot_speed=0.05, rng=random.Random(3))
        self.assertIsNone(s.start_thread())
        a = app.App((960, 600))
        r, phases, chosen, turns, last = random.Random(7), set(), 0, 0, 0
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
            while time.time() < end or time.time() < end + 40 and not (chosen and {"play", "touch"} <= phases and turns > 20):
                if any(m["t"] == "state" and (m["cur"] == m["you"] or m["phase"] == "touch") for m in boss.poll()):
                    for t in ("touch", "stop", "draw", "pass"):
                        boss.send({"t": t})
                if a.st:
                    phases.add(a.st["phase"])
                    if a.st["phase"] in ("lobby", "over"):
                        boss.send({"t": "start"})
                        a.send("start")
                x, y = r.choice((*[(r.randint(400, 1040), 790)] * 6, (660, 390), (1293, 640), (1293, 640), (1293, 714), (558, 410), (784, 390), (784, 390), (995, 630),
                                 (r.randint(30, 300), r.randint(700, 880)), (r.randint(330, 1100), r.randint(30, 700))))
                if a.st and a.owe and r.random() < .3:
                    x, y = 1293, 640                     # take them all, or there is little to do
                x, y = a.ox + x * a.k if hasattr(a, "ox") else 0, a.oy + y * a.k if hasattr(a, "oy") else 0
                u = r.choice(((x, y), (x, y), (940, 330)))
                a.step([("move", x, y), ("down", 1, x, y)])
                a.step([("move", *u), ("up", 1, *u)] + [("text", r.choice("123456789"))] * (r.random() < .05))
                time.sleep(.02)                  # the host ignores whoever sends too much
                a.screen.show()
                chosen += a.wild is not None
                now = s.game.turns
                turns, last = turns + max(0, now - last), now
                self.assertTrue(a.st or a.net, a.note)
            self.assertIn("play", phases)
            self.assertIn("touch", phases)
            self.assertGreater(chosen, 0)
            self.assertGreater(turns, 20)
        finally:
            boss.close()
            a.server = None
            a.leave()
            a.screen.close()
            s.stop()
            app.SETTINGS = keep
            rules.CHANCES.update(usual)
            rules.VERDICT_TIME = wait
            place.cleanup()

    def test_as_guest(self):
        self.play(True)

    def test_as_host(self):
        self.play(False)

    def table_for_one(self):
        """The window of P0 at a table without a network -> app module, window, game, players, clock, what is heard, what is sent,
        and a function that shows the window what has happened."""
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        from cluno import app
        place, keep = tempfile.TemporaryDirectory(), app.SETTINGS
        app.SETTINGS = os.path.join(place.name, "set.json")
        g, p, now = table(3)
        for q in p:
            q.look = [1] * 9
        a = app.App((1440, 900))
        heard, sent, mail = [], [], []
        a.sounds.play = lambda name, loud=1, wait=0: heard.append((name, loud < 1))
        a.net = type("Line", (), {"alive": True, "poll": lambda s: mail.pop(0) if mail else [], "send": lambda s, m: sent.append(m), "close": lambda s: None})()

        def close():
            a.sounds.close()
            a.screen.close()
            app.SETTINGS = keep
            place.cleanup()
        self.addCleanup(close)

        def tell():
            happened, g.fx = g.fx, []
            mail[:] = [[dict(g.view(p[0]), t="state", host=p[0].id)] + [dict(f, t="fx") for f in happened]]
            a.step([])
        g.fx = []
        tell()
        return app, a, g, p, now, heard, sent, tell

    def test_every_sound_at_its_moment(self):
        app, a, g, p, now, heard, sent, tell = self.table_for_one()

        def sounds():
            got, heard[:] = [n + "~" * quiet for n, quiet in heard], []
            return got
        self.assertEqual(sounds(), ["turn"])
        for left in (60, 10.4, 9.9, 9.5, 8.7, .3, -1):           # one tick for each of my last ten seconds
            now[0] = g.deadline - left
            tell()
        self.assertEqual(sounds(), ["tick"] * 3)
        g.choose("time", 10), g.begin(p[1])
        now[0] = g.deadline - 3
        tell()
        self.assertEqual(sounds(), [])                           # not for the others
        p[1].hand = [card(70, g.pile[-1]["col"], "5"), dict(card(71, g.pile[-1]["col"], "5"), j=True)]
        g.play(p[1], 71)
        tell()
        self.assertEqual(sounds(), ["joker", "card~", "cluno"])
        g.touch(p[2])
        tell()
        self.assertEqual(sounds(), ["touch~"])
        a.flights = []
        a.step([("move", 784, 390), ("down", 1, 784, 390)]), a.step([("up", 1, 784, 390)])
        self.assertEqual((sounds(), sent[-1]["t"]), (["touch"], "touch"))
        g.touch(p[0])
        now[0] += .2
        g.touch(p[1])
        tell()
        self.assertEqual(sounds(), ["touch~"])                   # mine was heard when I clicked, and not again
        self.assertIs(g.cur, p[2])
        p[2].hand = [card(72, "red", "5")]
        g.play(p[2], 72)
        now[0] += 11
        g.tick()
        tell()
        self.assertEqual(sounds(), ["card~", "win"])

    def test_lights_out_in_the_window(self):
        app, a, g, p, now, heard, sent, tell = self.table_for_one()
        heard.clear()
        shades, texts, put = [], [], a.text
        a.screen.shade, keep = lambda colour, alpha: shades.append(alpha), a.screen.shade
        a.text = lambda t, *x, **y: texts.append(t) or put(t, *x, **y)
        p[0].hand[0] = dict(card(60, "blue", "3"), dark=True)
        g.play(p[0], 60)
        tell()
        self.assertEqual(([n for n, _ in heard], shades), (["dark", "light", "card"], []))          # first the card lands
        a.dark_end -= .9
        tell_nothing = lambda: (texts.clear(), a.step([]))
        tell_nothing()
        self.assertEqual(shades, [1])
        self.assertIn("Lights out!", texts)
        above, a.put = [], lambda *x, **y: above.append(x)        # nobody's eyes either, nothing above the dark
        a.lights_out(1)
        self.assertEqual(len(above), 1)                          # the two words
        del a.put
        self.assertNotIn("Your turn!", texts)
        tell()                                                   # the host says it again: no second click of the switch
        self.assertEqual(len(heard), 3)
        a.dark_end = a.now - .1
        tell_nothing()
        self.assertTrue(0 < shades[-1] < 1 and "Lights out!" not in texts)
        a.dark_end = a.now - 1
        shades.clear(), tell_nothing()
        self.assertEqual(shades, [])
        keep((1, 2, 3), .5)

    def test_faces_of_gates_and_jobs(self):
        app, a, g, p, now, heard, sent, tell = self.table_for_one()
        faces, face = {}, a.face
        a.face = lambda look, mood, *x: faces.update({look: mood} if isinstance(look, str) else {}) or face(look, mood, *x)
        p[1].look, p[2].look, p[1].immune = "gates", "jobs", True
        g.accuse(p[0], p[1]), tell(), a.step([])
        self.assertEqual(faces, {"gates": "rage", "jobs": None})     # innocent
        a.emo.clear()
        g.cheat(p[1], "hid", "Cards hidden", 1)
        g.take_all(p[0])
        g.accuse(p[2], p[1]), g.give(p[2], 9, show=False), tell(), a.step([])
        self.assertEqual(faces["gates"], "teeth")
        self.assertTrue(any("immune" in n[0] for n in a.notes))
        a.emo.clear(), a.step([])
        self.assertEqual(faces, {"gates": None, "jobs": "rage"})     # as long as he has the most cards

    def test_name_tags(self):
        """Large, and never on each other or on the buttons or the notes, whatever the names are."""
        app, a, g, p, now, heard, sent, tell = self.table_for_one()
        tags = []
        names = sorted((c["name"] for c in CAST.values()), key=len)[-8:]
        beside = a.beside
        a.beside = lambda *q: tags.append((*beside(*q), *q[2:])) or beside(*q)
        for n in range(3, 9):
            while len(g.players) < n:
                g.add("x", [1] * 9)
            for phase in ("lobby", "play"):
                g.phase, g.cur = phase, g.players[1]
                for q, name in zip(g.players, names):
                    q.name = name
                    q.hand = [card(900 + q.id * 30 + k, "red", "1") for k in range(12)]
                tell()
                tags.clear()
                a.step([])
                self.assertEqual(len(tags), n - 1)
                for i, (x, y, w, h) in enumerate(tags):
                    self.assertTrue(262 <= x - w and x + w <= 1141, (n, phase, x, w))
                    self.assertTrue(phase == "lobby" or x - w >= 308 or not y + h > 464 or y - h > 542, (n, x, y))
                    self.assertTrue(all(abs(x - q[0]) >= w + q[2] or abs(y - q[1]) >= h + q[3] for q in tags[:i]), (n, phase, tags))
        self.assertGreater(h, 28 / 2 + 4)                        # only the longest ones shrink a little

    def test_the_mouse_stays_silent(self):
        app, a, g, p, now, heard, sent, tell = self.table_for_one()

        class Talk:
            mic, sound, clicks, hints = "on", True, True, 0
            talking = lambda self: set()

            def clicked(self):
                self.hints += 1

            def key(self, name):
                self.clicks ^= name == "clicks"
        a.talk = Talk()
        a.step([("move", 5, 5)])
        self.assertEqual(a.talk.hints, 0)
        a.step([("down", 1, 5, 5), ("up", 1, 5, 5)])
        a.step([("down", 3, 5, 5)])
        self.assertEqual(a.talk.hints, 3)
        a.step([("key", "f7")])
        self.assertFalse(a.talk.clicks)
        a.step([("down", 1, a.ox + 180 * a.k, a.oy + 521 * a.k)])
        self.assertTrue(a.talk.clicks)
        a.talk = None

    def test_with_fingers(self):
        """On a phone: nothing stays under a finger that is gone, the keyboard only comes when it is needed, and there is a button to go back."""
        app, a, g, p, now, heard, sent, tell = self.table_for_one()
        wanted, a.screen.typing = [], lambda on: wanted.append(on)
        before, app.TOUCH = app.TOUCH, True
        try:
            at = a.ox + 720 * a.k, a.oy + 800 * a.k
            a.step([("move", *at), ("down", 1, *at)])
            self.assertEqual(round(a.mouse[0]), 720)
            a.step([("up", 1, *at)])
            self.assertEqual((a.mouse, wanted[-1]), ((-1, -1), False))
            a.choosing = True
            a.step([("key", "back")])
            self.assertEqual((a.choosing, a.running), (False, True))
            a.step([("key", "back")])
            self.assertTrue(a.running and a.st)                      # nobody leaves a round by accident
            a.st, a.focus = None, "name"
            a.step([])
            self.assertTrue(wanted[-1])
            a.step([("key", "back")]), a.step([("key", "back")])
            self.assertFalse(a.running or wanted[-1])
        finally:
            app.TOUCH = before

    def test_what_goes_to_android(self):
        """build.py takes only some files of common/. Nothing that the game needs may be missing."""
        here = os.path.dirname(os.path.abspath(__file__))
        if not os.path.isdir(os.path.join(here, "android")):
            return
        with open(os.path.join(here, "android", "build.py"), encoding="utf-8") as src:
            build = {"__file__": src.name, "__name__": "build"}
            exec(src.read(), build)
        needed = set()
        for folder in (os.path.join(here, "cluno"), os.path.join(here, "..", "..", "common")):
            for f in os.listdir(folder):
                if f.endswith(".py") and (folder.endswith("cluno") or f[:-3] in build["COMMON"]):
                    with open(os.path.join(folder, f), encoding="utf-8") as src:
                        for n in ast.walk(ast.parse(src.read())):
                            if isinstance(n, ast.ImportFrom) and (n.module == "common" or n.level and folder.endswith("common")):
                                needed |= {n.module} if n.module not in (None, "common") else {x.name for x in n.names}
        self.assertLessEqual(needed, set(build["COMMON"]))
        self.assertTrue({"net", "profile", "voice", "files"} <= needed, needed)
        self.assertEqual([build["number"](v) for v in ("0.14", "0.14.2", "1.0")], [1400, 1402, 1000000])

    def test_end_of_a_round_in_the_window(self):
        app, a, g, p, now, heard, sent, tell = self.table_for_one()
        texts, put = [], a.text
        a.text = lambda t, *x, **y: texts.append(t) or put(t, *x, **y)
        p[1].look, p[1].name = "count", "Count Cluno"

        def click(x, y):
            a.step([("move", x, y), ("down", 1, x, y)]), a.step([("up", 1, x, y)])
            texts.clear(), a.step([])
        g.winner, p[1].hand, p[2].hand = p[1], [], p[2].hand[:1]
        p[1].count["Cheats tried"] = 4
        g.won()
        tell()
        click(1300, 860)
        self.assertTrue({"Count Cluno won!", "no cards left", "1 card left", "%d cards left" % len(p[0].hand), "Best liar: Count Cluno", "4 cheats that nobody noticed", "Deal again!"} <= set(texts), texts)
        click(420, 57)
        self.assertTrue({"Count Cluno won!", "first three", "place", "1", "2", "3"} <= set(texts), texts)
        click(450, 218)
        self.assertIn(CAST["count"]["about"], texts)
        click(420, 57)
        self.assertIn("no cards left", texts)
        g.start()
        tell()
        self.assertTrue(a.honours)
        g.phase = "lobby"
        tell()
        x, y = a.at(a.others()[0][1], 335)
        click(x, y)
        self.assertIn(CAST["count"]["about"], texts)

    def test_window_without_cheating(self):
        app, a, g, p, now, heard, sent, tell = self.table_for_one()

        def drag(x, y, to):
            sent.clear()
            a.step([("move", x, y), ("down", 1, x, y)]), a.step([("move", *to)]), a.step([("up", 1, *to)]), a.step([])
            return [(m["t"], m.get("jump")) for m in sent if m["t"] != "hover"]
        pile, outside, near = (784, 430), (1150, 560), next(a.at(ang, 205) for q, ang in a.others())
        for cheating in (True, False):
            g.cheating = cheating
            g.begin(p[0])
            p[0].hand = [card(50, "green", "9")]
            tell()
            self.assertEqual(drag(720, 790, pile), [("play", False)] * cheating)          # doesn't match
            p[0].hand = [card(50, "green", "9"), card(51, "green", "8")]
            tell()
            self.assertEqual(drag(690, 790, outside), [("hide", None)] * cheating)
            self.assertEqual(drag(*near, near), [("peek", None)] * cheating)
            g.begin(p[1])
            tell()
            self.assertEqual(drag(690, 790, pile), [("play", True)] * cheating)
            self.assertEqual(drag(690, 790, (690, 790)), [])     # only a click: never out of turn
            p[0].hand = [card(50, g.pile[-1]["col"], "9")]
            tell()
            self.assertEqual(drag(720, 790, pile), [])           # the last card waits for its turn
            g.begin(p[0])
            tell()
            self.assertEqual(drag(720, 790, pile), [("play", False)])
            p[0].owe, p[0].due = 3, now[0] + 9
            tell()
            self.assertEqual(drag(1290, 714, (1290, 714)), [("stop" if cheating else "takeall", None)])
            sent.clear()
            p[0].owe = 0
            tell()
            self.assertEqual(drag(1290, 810, (1290, 810)), [])
            self.assertEqual(a.mode, "accuse" if cheating else None)
            a.mode = None

    def test_choosing_match_settings(self):
        app, a, g, p, now, heard, sent, tell = self.table_for_one()
        g.phase, asked = "over", []
        tell()

        def click(x, y):
            a.step([("move", x, y), ("down", 1, x, y)]), a.step([("up", 1, x, y)])
            for m in sent:
                self.assertTrue(m["t"] != "choose" or g.choose(m["k"], m["v"]))
                asked.extend([m["t"]] * (m["t"] != "hover"))
                if m["t"] == "addbot":
                    g.add("Bot", [1] * 9, bot=True)
                elif m["t"] == "kickbot":
                    g.remove([q for q in g.players if q.bot][-1])
            sent.clear()
            tell()
        a.choosing = True
        click(792, 446)                                          # no computer player to remove
        for _ in range(40):
            click(968, 446)
        self.assertEqual((len(g.players), asked), (8, ["addbot"] * 5))                  # until the table is full
        for _ in range(40):
            click(792, 446)
        self.assertEqual((len(g.players), asked[5:]), (3, ["kickbot"] * 5))             # people stay
        for what, y, down, up in (("most", 506, 22, 24), ("time", 566, 45, 60), ("cheating", 626, False, True)):
            click(792, y)
            self.assertEqual(getattr(g, what), down)
            click(968, y)
            self.assertEqual(getattr(g, what), up)
            click(792, y)
            for _ in range(30):
                click(792, y)
        self.assertEqual((g.most, g.time, g.cheating), (10, 10, False))
        kept = app.read_json(app.SETTINGS, {})
        self.assertEqual((kept["most"], kept["time"], kept["cheating"]), (10, 10, False))
        for _ in range(30):
            click(968, 506), click(968, 566)
        self.assertEqual((g.most, g.time), (0, 180))
        click(608, 734)
        self.assertEqual({k: getattr(g, k) for k in app.USUAL}, app.USUAL)
        s = Server(0, settings={"most": 12, "time": 7, "cheating": False, "banned": ["j"], "phase": "x"})          # what was kept, with a mistake in it
        self.assertEqual((s.game.most, s.game.time, s.game.cheating, s.game.banned, s.game.phase), (12, 60, False, ["j"], "lobby"))

    def test_notes_and_sounds(self):
        """Every event leaves its own note, which goes by itself, and the right sounds."""
        app, a, g, p, now, heard, sent, tell = self.table_for_one()
        g.play(p[0], p[0].hand[0]["id"]), tell()
        g.accuse(p[1], p[0]), g.accuse(p[2], p[1]), tell()
        g.take_all(p[0]), tell()
        self.assertEqual(heard, [("turn", False), ("card", False), ("caught", False), ("innocent", False)] + [("take", False)] + [("take", True)] * 3)
        self.assertEqual([n[0] for n in a.notes], ["P2 accused P1: innocent! +2 for P2", "P1 caught you: played an illegal card. +4"])
        self.assertTrue(a.notes[0][2] < a.notes[1][2])
        a.notes[1][1] -= app.NOTE_TIME + app.FADE / 2
        a.step([])
        self.assertEqual((len(a.notes), a.screen.alpha), (2, 1))
        a.notes[1][1] -= app.FADE
        a.step([])
        self.assertEqual(len(a.notes), 1)
        for k in range(30):
            a.say("Something rather long happened at this table, number %d" % k)
        a.step([])
        self.assertLess(sum(a.now - n[1] < app.NOTE_TIME for n in a.notes), 8)          # old ones make room
        self.assertTrue(a.sounds.on)
        a.step([("key", "f6")])
        self.assertFalse(a.sounds.on or app.read_json(app.SETTINGS, {})["sounds"])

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
