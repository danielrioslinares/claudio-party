"""Boss mode: everybody plays together against the song.

Its health goes down with every unit the players clear. It fights back with grey blocks: every second box that a player
misses falls grey into the lane it was missed in, and when the song's anger is full, a grey block falls on everybody, in
the lane they are in. A large group calms it down. Knows nothing about drawing or time, so it can be simulated.
"""
import numpy as np

MISSES = 2                                       # how many missed boxes make a grey block
ANGER = 20.0                                     # seconds until it strikes, half of that in a chorus
CALM = 8                                         # a group of this many units calms it down
HEALTH = 0.65                                    # units to clear, as a share of all that fall for everybody

FACE = np.array([(-.9, -.9, -.55, -.35), (-.55, -.35, .55, -.35), (.55, -.35, .9, -.9), (.9, -.9, .85, .3), (.85, .3, .45, .9), (.45, .9, -.45, .9),
                 (-.45, .9, -.85, .3), (-.85, .3, -.9, -.9), (-.55, -.05, -.15, .15), (.55, -.05, .15, .15),
                 (-.45, .55, -.2, .4), (-.2, .4, 0, .55), (0, .55, .2, .4), (.2, .4, .45, .55)], np.float32)


class Boss:
    def __init__(self, units, players):
        self.full = self.health = max(8.0, HEALTH * units)
        self.missed, self.anger, self.hurt = [0] * players, 0.0, -9.0          # hurt: when it was hit last, for show

    @property
    def beaten(self):
        return self.health <= 0

    def miss(self, player):
        """A player missed a box. Returns True if it comes back as a grey block."""
        self.missed[player] += not self.beaten
        if self.missed[player] < MISSES:
            return False
        self.missed[player] = 0
        return True

    def hit(self, units, now):
        """A group was cleared. Returns True if that beats the song."""
        if self.beaten:
            return False
        self.health, self.hurt = max(0.0, self.health - units), now
        if units >= CALM:
            self.anger = 0.0
        return self.beaten

    def tick(self, seconds, chorus):
        """Returns True when it strikes."""
        if self.beaten:
            return False
        self.anger += seconds / ANGER * (2 if chorus else 1)
        if self.anger < 1:
            return False
        self.anger = 0.0
        return True
