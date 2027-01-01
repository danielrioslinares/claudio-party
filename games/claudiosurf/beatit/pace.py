"""Reads the mice as late as possible in each frame, so the ships are drawn where the hands are now."""
import collections
import time


class Pace:
    """`refresh` is how many pictures a second the screen shows. Call wait() before reading the input,
    and shown() right after the picture went out."""

    def __init__(self, refresh, clock=time.perf_counter, sleep=time.sleep):
        self.period = 1 / refresh if refresh and refresh > 20 else 0.0
        self.clock, self.sleep = clock, sleep
        self.work = collections.deque(maxlen=120)         # how long recent frames took to prepare
        self.gaps = collections.deque(maxlen=30)          # time between recent pictures
        self.margin = 0.004                               # spare time; grows as soon as a picture comes late
        self.last = self.woke = clock()

    def wait(self):
        steady = len(self.gaps) == 30 and abs(sorted(self.gaps)[15] - self.period) < 0.15 * self.period
        if self.period and steady:                        # the screen really sets the pace
            pause = self.last + self.period - max(self.work) - self.margin - self.clock()
            if pause > 0.001:
                self.sleep(pause)
        self.woke = self.clock()

    def ready(self):
        """The picture is drawn and about to go out."""
        self.work.append(self.clock() - self.woke)

    def shown(self):
        now = self.clock()
        gap = now - self.last
        self.last = now
        self.gaps.append(gap)
        if self.period and gap > 1.5 * self.period:
            self.margin = min(self.period, self.margin + 0.002)
        else:
            self.margin = max(0.004, self.margin - 0.000002)
        if not self.period or gap < 0.5 * self.period:    # nothing holds the loop back: do not use a whole core
            spare = 1 / 400 - (now - self.woke)
            if spare > 0:
                self.sleep(spare)
