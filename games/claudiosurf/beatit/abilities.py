"""What each character can do with the two push buttons (left and right mouse button, Q E, up and down, or LB RB).

A player has one of these for a song. `game` is the Play screen, `k` the player's number. The numbers to tune are in
capitals. The circles next to a ship show how far an ability is loaded: 0 is empty, 1 is full and usable.
"""
from .stack import ROWS, STONE, WHITE


class Nothing:
    """Claudio. His extra points are in characters.py."""
    circle = False                               # whether the ship shows how far the ability is loaded
    ready = 1.0
    kept = None                                  # (colour, units) of a block that is being carried
    wobbles = False                              # whether the ship shows that something is about to go wrong

    def __init__(self, game, k):
        self.game, self.k = game, k

    @property
    def circles(self):
        """What is drawn next to the ship: (-1 left or 1 right, how full, the block that is kept)."""
        return ((1, self.ready, self.kept),) if self.circle else ()

    def sign(self, step):
        """What the mark next to the ship looks like while a button is held: "push", "keep", "split" or None."""
        return None

    def press(self, step):
        """A button went down."""

    def caught(self, box):
        """A box was caught."""

    def take(self, box, step):
        """A box was caught while a button is held. Returns True if that does something to it."""
        return False

    def carry(self, box, units):
        """The box has been held to its end. Returns True if it does not go to the stack."""
        return False

    def landing(self, box, lane, units):
        """Where a box is going to land: [(lane, units)]."""
        return [(lane, units)]

    def place(self, hand, now):
        """The block falls. Returns True if the ability has put it on the stack itself."""
        return False

    def used(self, sound="ability"):
        self.game.tallies[self.k].uses += 1
        self.game.sound(self.k, (sound,))


class Loaded(Nothing):
    """An ability that needs a number of caught blocks before each use. It starts loaded."""
    circle = True
    BLOCKS = 8

    def __init__(self, game, k):
        super().__init__(game, k)
        self.count = self.BLOCKS

    @property
    def ready(self):
        return min(1.0, self.count / self.BLOCKS)

    def caught(self, box):
        self.count += 1

    def used(self, sound="ability"):
        self.count = 0
        super().used(sound)


class Push(Nothing):
    """Danielote: a block goes one lane to the side, as often as he likes. At the edge of the region it stays."""

    def sign(self, step):
        return "push"

    def take(self, box, step):
        if box.push or not 0 <= box.column + step < self.game.parts[self.k].columns:
            return False
        box.push = step
        self.used("push")
        return True


class Keep(Nothing):
    """Bigote: the left button keeps a block in his moustache, the right one drops it in the lane he is in."""
    circle = True
    coming = None                                # a long box that will be kept when it ends

    @property
    def ready(self):
        return 0.0 if self.kept or self.coming else 1.0

    def sign(self, step):
        return "keep" if step < 0 and self.ready else None

    def take(self, box, step):
        if step > 0 or not self.ready:
            return False
        self.coming = box
        self.used()
        return True

    def carry(self, box, units):
        if box is not self.coming:
            return False
        self.coming, self.kept = None, (box.track, units)
        return True

    def press(self, step):
        if step > 0 and self.kept and not self.game.wall.locked(self.k, self.game.now):    # or it would be gone
            (track, units), self.kept = self.kept, None
            self.game.wall.drop(self.k, self.game.lane(self.k), track, units, self.game.now)
            self.game.sound(self.k, ("push",))


class Paint(Nothing):
    """Zazota: repaints the top block of the lane she is in, with the next of her colours or the one before, as often as
    she likes."""

    def press(self, step):
        game, lane = self.game, self.game.lane(self.k)
        top = game.wall.top(self.k, lane)
        order = game.palette.order
        hers = [t for t in order if t in game.seats[self.k].bundle]
        if len(hers) < 2:
            hers = order                         # with one colour there is nothing to change to
        if top is None or top.track in (WHITE, STONE) or len(hers) < 2:
            return
        if top.track in hers:
            new = hers[(hers.index(top.track) + step) % len(hers)]
        else:
            new = hers[0 if step > 0 else -1]
        game.wall.paint(self.k, lane, new, game.now)
        self.used()


class Shuffle(Loaded):
    """Lolilla: the whole column she is in moves one lane to the side, and the column there takes its place."""
    BLOCKS = 4

    def press(self, step):
        game, lane = self.game, self.game.lane(self.k)
        if self.ready < 1 or game.wall.top(self.k, lane) is None or not 0 <= lane + step < game.parts[self.k].columns:
            return
        game.wall.swap(self.k, lane, lane + step, game.now)
        self.used()


class Split(Nothing):
    """Pepote: a block is divided in two, one part for the lane on each side. The button says which side gets the larger
    part. A short block becomes two halves, each worth half. At the edge of the region one part stays in his lane."""
    box = None                                   # the box he splits
    side = 0

    def sign(self, step):
        return "split"

    def take(self, box, step):
        if box is self.box or box.track == STONE:
            return False
        self.box, self.side = box, step
        self.used("push")
        return True

    def landing(self, box, lane, units):
        if box is not self.box:
            return [(lane, units)]
        large, small, last = (units + 1) // 2, max(1, units // 2), self.game.parts[self.k].columns - 1
        left, right = (large, small) if self.side < 0 else (small, large)
        return [(lane - 1 if lane else lane, left), (lane + 1 if lane < last else lane, right)]

    def place(self, hand, now):
        if hand.box is not self.box:
            return False
        for lane, units in self.landing(hand.box, hand.lane, hand.units):
            block = self.game.wall.drop(self.k, lane, hand.track, units, now, half=hand.units == 1)
            if block:
                block.x = float(hand.lane - lane)          # it slides over from the middle
        self.box = None
        return True


class Clumsy(Nothing):
    """La Chesi: she knocks the top block of her lane over onto the next lane, as often as she likes. But every few
    blocks one slips out of her hands and lands beside her lane. Her ship wobbles before that."""
    SLIPS = 5

    def __init__(self, game, k):
        super().__init__(game, k)
        self.count = 0

    @property
    def wobbles(self):
        return self.count == self.SLIPS - 1

    def press(self, step):
        if self.game.wall.topple(self.k, self.game.lane(self.k), step, self.game.now):
            self.used("push")

    def caught(self, box):
        self.count += 1
        if self.count < self.SLIPS:
            return
        self.count, wall = 0, self.game.wall
        sides = [step for step in (-1, 1) if 0 <= box.column + step < self.game.parts[self.k].columns
                 and wall.height(self.k, box.column + step) + box.units <= ROWS]          # it never costs her a lane
        if sides and not box.push:
            box.push = self.game.luck.choice(sides)
            self.game.say(self.k, "Oops", box.column)


ABILITIES = {"Claudio": Nothing, "Danielote": Push, "Bigote": Keep, "Zazota": Paint, "Lolilla": Shuffle, "Pepote": Split, "La Chesi": Clumsy}
