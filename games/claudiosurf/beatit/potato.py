"""The hot potato, a kind of versus. It looks like a bomb. There is always exactly one on the screen: one of the falling blocks of one player.

Whoever catches it passes it on to another player, by chance. If it is not caught, it breaks the top block of the lane it
falls in, and stays with the same player. When its time is up, it explodes: whoever has it loses all blocks and the
multiplier. Then another one starts with somebody else.
"""
import numpy as np

from .chart import SPECIAL
from .stack import STONE, WHITE

FUSE = (15.0, 25.0)                              # after how many seconds it explodes, by chance
SOON = 0.9                                       # seconds that a player has at least to get to it
FLIGHT = 0.4                                     # how long it flies from one player to the next
BODY, HOT, PALE, SPARK = (24, 16, 20), (255, 90, 50), (255, 226, 206), (255, 214, 90)


class Potato:
    def __init__(self, game):
        self.game, self.player, self.box, self.last = game, None, None, 0
        self.until, self.whole = None, 1.0       # when it explodes, and how long it had
        self.place = None                        # where it was drawn last: (x, y)
        self.shared = game.shared                # the other PCs, if there are any
        self.left = (-9.0, None)                 # when it was thrown, and from where

    # ------------------------------------------------------------------ rules
    def tick(self, now):
        if self.player is None:                  # the first one: its time starts with the music
            if now >= 0 and (not self.shared or self.shared.leads()):
                self.light(now, self.game.luck.randrange(len(self.game.seats)))
            return
        if self.player >= self.game.own:         # it is at another PC, which decides about it
            if now > self.until + 6 and self.shared.leads():
                self.light(now, self.somebody())
            return
        if self.box is None:
            self.choose(now)
        if now >= self.until and self.box:
            self.explode(now)
        elif self.box and self.until - now < 5 and int(self.until - now) != self.last:
            self.last = int(self.until - now)
            self.game.sound(self.player, ("tick",))

    def light(self, now, player):
        self.whole, self.last = self.game.luck.uniform(*FUSE), 9
        self.until, self.player = now + self.whole, player
        self.give(now, "light")

    def somebody(self):
        """Another player than the one who has it, by chance."""
        gone = self.shared.left if self.shared else ()
        return self.game.luck.choice([n for n in range(len(self.game.seats)) if n != self.player and n not in gone] or [self.player])

    def give(self, now, why):
        """self.player has it from now on."""
        if self.shared:
            self.shared.pass_bomb(self.player, why)
        self.box = None
        if self.player < self.game.own:
            self.choose(now)

    # what other PCs tell
    def arrives(self, player, until, whole, why):
        game, now = self.game, self.game.now
        self.hide(1.0 if why == "boom" else 0.0)
        self.left = (now, self.place) if why == "toss" else (-9.0, None)
        if why == "boom" and self.player is not None:
            game.say(self.player, "Boom", colour=HOT)
            game.sound(self.player, ("boom",), 0.6)
            game.flash = game.kick = now
        self.player, self.until, self.whole, self.last, self.box = player, until, whole, 9, None
        if player < game.own:
            self.choose(now)

    def is_block(self, player, i):
        """Which block it is, at another PC."""
        if player == self.player:
            self.hide(1.0)
            self.box = self.game.parts[player].boxes[i]
            self.hide(0.0)

    def choose(self, now):
        """One of the player's blocks that are on the screen becomes the potato, or the next one that comes."""
        game, k = self.game, self.player
        coming = [b for b in game.parts[k].boxes[game.first[k]:game.first[k] + 80] if b.state == "coming" and b.time > now + SOON
                  and b.track not in (*SPECIAL, STONE, WHITE) and not (b.hold or b.mate or b.partner)]
        seen = [b for b in coming if game.fall(b.time) < game.fall(now) + 1.0]
        self.box = game.luck.choice(seen) if seen else coming[0] if coming else None
        self.hide(0.0)
        if self.box and self.shared:
            self.shared.show_bomb(game.parts[k].boxes.index(self.box))

    def hide(self, alpha):
        """The block itself is not drawn while it is the potato."""
        if self.box:
            self.game.looks[self.player]["alpha"][self.game.parts[self.player].boxes.index(self.box)] = alpha

    def arrive(self, over, late, now):
        """It is at the ship. over: the ship is there too. late: it is past."""
        game, k, box = self.game, self.player, self.box
        if not over and not late:
            return
        box.state, self.box = "gone", None
        if over:
            game.popped[k] = now
            game.bursts.append((now, k, box.x, box.w, np.array(HOT, np.float32)))
            game.sound(k, ("toss",))
            self.left = now, self.place
            game.tallies[k].took["potato passed on"] += 1
            self.player = self.somebody()
            self.give(now, "toss")
            return
        else:
            broken = game.wall.burn(k, box.column, now)
            game.tallies[k].took["potato missed"] += 1
            game.shards += [(now, *cell) for cell in broken]
            game.say(k, "Ouch" if broken else "Missed", box.column, HOT)
            game.sound(k, ("crash",) if broken else ("push",))
        self.choose(now)

    def explode(self, now):
        game, k = self.game, self.player
        game.shards += [(now, *cell) for cell in game.wall.blast(k, now)]
        game.tallies[k].took["potato exploded"] += 1
        game.hands[k] = None                                       # also the block that is about to land
        game.say(k, "Boom", colour=HOT)
        game.sound(k, ("boom",))
        game.flash = game.kick = now
        game.bursts += [(now, k, 0.5, 0.3 * n, np.array(HOT, np.float32)) for n in (1, 2, 3)]
        self.hide(1.0)                                             # its block is an ordinary one again
        self.left = -9.0, None
        self.whole, self.last, self.player = game.luck.uniform(*FUSE), 9, self.somebody()
        self.until = now + self.whole
        self.give(now, "boom")

    # ------------------------------------------------------------------ drawing
    def draw(self, c, now, gone, line, field, top, count):
        if self.player is None or not self.box:
            return
        u, k, box = c.u, self.player, self.box
        x, width = self.game.region(k, count)
        left = max(0.0, self.until - now)
        size = min(44 * u, 0.40 * width / self.game.parts[k].columns)
        px = x + box.x * width
        py = max(top + 1.5 * size, line - (float(self.game.fall(box.time)) - gone) * field - 0.6 * size)          # waits at the top until its block comes
        way = (now - self.left[0]) / FLIGHT
        if 0 <= way < 1 and self.left[1]:                          # it flies over in an arc
            sx, sy = self.left[1]
            px, py = sx + (px - sx) * way, sy + (py - sy) * way - 170 * u * np.sin(np.pi * way)
        self.place = px, py
        hurry = 1 - left / self.whole
        beat = 0.5 + 0.5 * np.sin(now * (6 + 20 * hurry ** 2))
        for side in (0, 1):                                        # whose it is: the region glows at both sides
            c.fade(x + side * (width - 40 * u), top, 40 * u, line - top, HOT, (0.32, 0.0)[side] * (0.5 + 0.5 * beat), (0.0, 0.32)[side] * (0.5 + 0.5 * beat), True)
        c.halo(px - 0.6 * size, py - 0.5 * size, 1.2 * size, size, HOT, 0.2 + 0.5 * hurry * beat, 1.6 * size)
        self.icon(c, px, py, size * (1 + 0.10 * hurry * beat), hurry, 0.7 * hurry * beat, now)
        c.text(int(np.ceil(left)), px, py - 0.36 * size, 0.68 * size, (255, 255, 255), "centre", weight=1.5)

    @staticmethod
    def icon(c, x, y, size, burnt=0.0, heat=0.0, now=0.0):
        """A bomb made of lines, like the ships: a dark ball with a bright edge, and a fuse that gets shorter.
        burnt: how much of the fuse is gone, 0 to 1. heat: 0 to 1, how much it glows."""
        turn, r = np.linspace(0, 2 * np.pi, 41), size
        across = np.linspace(-1, 1, 41)
        half = r * np.sqrt(np.maximum(0, 1 - across ** 2))                       # the ball, in thin slices
        c.boxes(x - half, y + across * r - r / 40, 2 * half, r / 19, tuple(a + (b - a) * 0.5 * heat for a, b in zip(BODY, HOT)))
        ring = np.stack([x + r * np.sin(turn), y - r * np.cos(turn)], 1)
        c.lines(np.concatenate([ring[:-1], ring[1:]], 1), 0.11 * r, HOT, glow=0.25 + 0.6 * heat)
        shine = np.linspace(-1.35, -0.55, 9)                                     # light on its upper left
        arc = np.stack([x + 0.70 * r * np.sin(shine), y - 0.70 * r * np.cos(shine)], 1)
        c.lines(np.concatenate([arc[:-1], arc[1:]], 1), 0.09 * r, PALE, 0.9)
        out, side = np.array([np.sin(0.62), -np.cos(0.62)]), np.array([np.cos(0.62), np.sin(0.62)])
        low, high, wide = np.array([x, y]) + out * r, np.array([x, y]) + out * 1.27 * r, side * 0.27 * r
        c.quads([[high - wide, low - wide, high + wide, low + wide]], HOT)        # the neck
        t = np.linspace(0, 1, 17)[:, None]                                       # the fuse, a curve from the neck to the right
        fuse = high + out * 0.75 * r * np.sin(0.72 * np.pi * t) + side * 1.15 * r * t ** 1.3
        left = fuse[:max(2, round(17 * (1 - 0.85 * min(1.0, burnt))))]
        c.lines(np.concatenate([left[:-1], left[1:]], 1), 0.11 * r, PALE)
        tip, beat = left[-1], 0.5 + 0.5 * np.sin(now * 31)
        rays = np.arange(8) * np.pi / 4 + now * 3                                # its spark
        long = r * np.where(np.arange(8) % 2, 0.24 + 0.14 * beat, 0.42 - 0.14 * beat)
        c.lines(np.stack([tip[0] + 0.08 * r * np.cos(rays), tip[1] + 0.08 * r * np.sin(rays), tip[0] + long * np.cos(rays), tip[1] + long * np.sin(rays)], 1), 0.08 * r, SPARK, glow=0.9)
