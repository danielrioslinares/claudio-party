"""What the players build: caught boxes pile up in lanes, and groups of one colour clear for points.

The regions stand side by side, so all their lanes together are one wall. Nobody can leave a region, but blocks match
across the border: the last lane of one player touches the first lane of the next.

A short note is a block of 1 unit, long notes are 2 or 3 units tall. Blocks of one colour that touch, side by side or
on top of each other, form a group. A group of at least 4 units lights up, waits a moment for more blocks to join and
then clears. Its points grow with the square of its size, so waiting pays, and with how rare the colour is. When it holds blocks of several players, each
gets the share of the units they brought. Every few groups raise a player's multiplier, and a lane that fills up is
lost together with it. A lane that holds all colours of its player in order makes a flag, which clears like a group of
the most valuable one. A full lane only ignores more blocks of the colour it ends in. In iron mode, losing a lane also
locks its player for a while: no points and no new blocks.
"""
ROWS = 8
LOCK = 5.0                   # iron mode: seconds that a player is locked after losing a lane
GROUP = 4                    # units that make a group, from at least two blocks
FLAG = 3                     # colours that make a flag at least
PATIENCE = 1.3               # seconds a finished group waits for more; every block that joins starts it again
CASCADE = 0.4                # the same for a group that forms by itself, after others fell away
STEP, MOST = 4, 6            # groups for one more on the multiplier, and its limit
WHITE = "white"              # fits every colour
GREY = "grey"                # fits none, and goes when a group next to it clears
STONE = "stone"              # fits none, and only goes when it reaches the bottom of its lane


class Block:
    __slots__ = ("track", "units", "row", "y", "x", "lit", "half")

    def __init__(self, track, units, row, y, half=False):
        self.track, self.units, self.row = track, units, row
        self.half = half                         # half of a short block: it takes a whole unit, but is worth half
        self.y, self.x, self.lit = y, 0.0, False # where it is drawn while it moves: its row, and how many lanes from its own


class Wall:
    """columns: how many lanes each player has, from left to right. Outside, a lane is always a player and a number.
    worth: tenths of a point per point for every colour, 10 if it is not there. orders: the colours that make a flag for
    each player, from common to rare. Fewer than three make none."""

    def __init__(self, columns, worth=None, iron=False, orders=None):
        self.columns, self.worth, self.iron = list(columns), worth or {}, iron
        self.until = [-99.0] * len(self.columns) # iron mode: until when each player is locked
        self.first = [sum(self.columns[:k]) for k in range(len(self.columns))]
        self.place = [(k, n) for k, count in enumerate(self.columns) for n in range(count)]      # whose lane it is
        self.lanes = [[] for _ in self.place]
        self.groups = {}                         # frozenset of blocks -> [when it clears, how many cascades led to it]
        self.orders = [tuple(o) if len(o) >= FLAG else () for o in orders or [()] * len(self.columns)]
        self.flags = {}                          # those of the groups that are flags -> the colour they count as
        self.foreign = set()                     # players at another PC: their lanes are only shown, and match nothing here
        self.events = []
        self.run = [0] * len(self.columns)       # groups each player had a part in since they last lost a lane

    def times(self, player):
        return min(MOST, 1 + self.run[player] // STEP)

    def locked(self, player, now):
        """How many seconds the player is still locked. 0 if not."""
        return max(0.0, self.until[player] - now)

    def _same(self, lane, track):
        """Whether a block of this colour is only more of what the lane ends in. White counts as any colour."""
        pile = self.lanes[lane]
        if track == WHITE:
            return pile[-1].track not in (GREY, STONE)
        end = next((b.track for b in reversed(pile) if b.track != WHITE), WHITE)
        return end == track or end == WHITE and track not in (GREY, STONE)

    def piles(self, player):
        return self.lanes[self.first[player]:self.first[player] + self.columns[player]]

    def height(self, player, lane):
        return sum(b.units for b in self.lanes[self.first[player] + lane])

    def top(self, player, column):
        pile = self.lanes[self.first[player] + column]
        return pile[-1] if pile else None

    def paint(self, player, column, track, now):
        """The top block of a lane gets another colour."""
        self.top(player, column).track = track
        self._regroup(now, PATIENCE, 0)

    def swap(self, player, column, other, now):
        """Two lanes of a player change places."""
        a, b = self.first[player] + column, self.first[player] + other
        self.lanes[a], self.lanes[b] = self.lanes[b], self.lanes[a]
        for lane, came in ((a, b), (b, a)):
            for block in self.lanes[lane]:
                block.x = float(came - lane)
        self._regroup(now, PATIENCE, 0)

    def sink(self, player, track, now):
        """All blocks of one colour sink to the bottom of their lanes. Returns False if they are there already."""
        moved = False
        for lane in range(self.first[player], self.first[player] + self.columns[player]):
            pile = self.lanes[lane]
            new = [b for b in pile if b.track == track] + [b for b in pile if b.track != track]
            moved |= new != pile
            self.lanes[lane] = new
        if moved:
            self._remove(())                     # nothing goes, but every block gets its new row
            self._regroup(now, PATIENCE, 0)
        return moved

    def shower(self, player, track, rows, now):
        """Whole rows of one colour on a player's lanes, as far as there is room."""
        if self.locked(player, now):
            return
        for column in range(self.columns[player]):
            pile = self.lanes[self.first[player] + column]
            for n in range(min(rows, ROWS - self.height(player, column))):
                pile.append(Block(track, 1, self.height(player, column), float(ROWS + n)))
        self._regroup(now, PATIENCE, 0)

    def sweep(self, now):
        """All grey blocks go. Returns their places."""
        cells = [(b.track, b.units, *self.place[lane], b.row) for lane, pile in enumerate(self.lanes) for b in pile if b.track == GREY]
        self._remove({b for pile in self.lanes for b in pile if b.track == GREY})
        self._regroup(now, CASCADE, 0)
        return cells

    def burn(self, player, column, now):
        """The top block of a lane is destroyed. Returns [(track, units, player, lane, row)]."""
        pile = self.lanes[self.first[player] + column]
        if not pile:
            return []
        block = pile.pop()
        self._regroup(now, PATIENCE, 0)
        return [(block.track, block.units, player, column, block.row)]

    def blast(self, player, now):
        """All blocks of a player are destroyed, and the multiplier with them. Returns them like burn."""
        cells = [(b.track, b.units, player, column, b.row) for column, pile in enumerate(self.piles(player)) for b in pile]
        for column in range(self.columns[player]):
            self.lanes[self.first[player] + column].clear()
        self.run[player] = 0
        self._regroup(now, PATIENCE, 0)
        return cells

    def topple(self, player, column, step, now):
        """The top block of a lane falls over onto the lane next to it, if there is room. Returns whether it did."""
        lane = self.first[player] + column
        if not self.lanes[lane] or not 0 <= column + step < self.columns[player]:
            return False
        block = self.lanes[lane][-1]
        if self.height(player, column + step) + block.units > ROWS:
            return False
        self.lanes[lane].pop()
        block.row, block.x = self.height(player, column + step), float(-step)
        self.lanes[lane + step].append(block)
        self._regroup(now, PATIENCE, 0)
        return True

    def _remove(self, gone):
        for lane, pile in enumerate(self.lanes):
            self.lanes[lane] = [b for b in pile if b not in gone]
            row = 0
            for b in self.lanes[lane]:
                b.row = row
                row += b.units

    def drop(self, player, column, track, units, now, half=False):
        """A caught box lands. If the lane has no room, its finished groups clear early. If that is not enough, a block of the
        colour the lane ends in is ignored, and any other one loses the lane. A locked player gets no blocks.
        Returns the new block, or None."""
        if self.locked(player, now):
            return None
        lane = self.first[player] + column
        if self.height(player, column) + units > ROWS:
            while True:
                inside = set(self.lanes[lane])
                group = next((g for g in self.groups if g & inside), None)
                if group is None:
                    break
                self._clear(group, now)
        if self.height(player, column) + units > ROWS:
            if self._same(lane, track):
                return None
            self.events.append(("lost", player, column, [(b.track, b.units, player, column, b.row) for b in self.lanes[lane]]))
            self.lanes[lane] = []
            self.run[player] = 0
            self._regroup(now, PATIENCE, 0)
            if self.iron:                        # the block that did it goes too
                self.until[player] = now + LOCK
                return None
        block = Block(track, units, self.height(player, column), float(ROWS), half)
        self.lanes[lane].append(block)
        self._regroup(now, PATIENCE, 0)
        return block

    def _touching(self):
        blocks = [(lane, b) for lane, pile in enumerate(self.lanes) if self.place[lane][0] not in self.foreign for b in pile]
        near = {b: [] for _, b in blocks}
        for i, (la, a) in enumerate(blocks):
            for lb, b in blocks[i + 1:]:
                if lb - la > 1:
                    break
                side = lb == la + 1 and a.row < b.row + b.units and b.row < a.row + a.units
                if side or lb == la and (a.row + a.units == b.row or b.row + b.units == a.row):
                    near[a].append(b)
                    near[b].append(a)
        return near

    def _flag(self, lane):
        """The blocks of a lane that show every colour of its player in order, upwards or downwards. White is any colour,
        and several blocks of one colour in a row are one stripe. Returns them, or None."""
        order = self.orders[self.place[lane][0]]
        pile = self.lanes[lane]
        if not order or len(pile) < len(order):
            return None
        for way in (order, order[::-1]):
            for i in range(len(pile)):
                at = {0} if pile[i].track in (way[0], WHITE) else set()          # which stripes this block may belong to
                for j in range(i + 1, len(pile)):
                    if not at:
                        break
                    at = {s for a in at for s in (a, a + 1) if s < len(way) and pile[j].track in (way[s], WHITE)}
                    if len(way) - 1 in at:
                        while j + 1 < len(pile) and pile[j + 1].track == way[-1]:            # the last stripe may be wide
                            j += 1
                        if any(b.track != WHITE for b in pile[i:j + 1]):
                            return pile[i:j + 1]
        return None

    def _regroup(self, now, wait, cascade):
        near, found, flags = self._touching(), [], {}
        for lane in range(len(self.lanes)):
            flag = self._flag(lane) if self.place[lane][0] not in self.foreign else None
            if flag:
                flags[frozenset(flag)] = self.orders[self.place[lane][0]][-1]
        for track in sorted({b.track for b in near if b.track not in (WHITE, GREY, STONE)}):
            seen = set()
            for first in near:
                if first.track != track or first in seen:
                    continue
                group, todo = set(), [first]
                while todo:
                    b = todo.pop()
                    if b not in group and b.track in (track, WHITE):
                        group.add(b)
                        todo += near[b]
                seen |= group
                if len(group) > 1 and sum(b.units for b in group) >= GROUP:
                    found.append(group)
        groups, used, self.flags = {}, set(), flags
        for group in [*flags, *sorted(found, key=lambda g: (-sum(b.units for b in g), -self.worth.get(self._colour(g), 10)))]:
            if group & used:                     # a white block belongs to the largest group it touches, or the rarest
                continue
            used |= group
            key = frozenset(group)
            if key in self.groups:
                groups[key] = self.groups[key]
            else:
                earlier = [v[1] for old, v in self.groups.items() if old & key]
                groups[key] = [now + wait, max([cascade, *earlier])]
        self.groups = groups
        for b in near:
            b.lit = b in used

    @staticmethod
    def _colour(group):
        return next(b.track for b in group if b.track != WHITE)

    def _clear(self, group, now):
        cascade = self.groups.pop(group)[1]
        units, near = sum(b.units for b in group), self._touching()
        gone = group | {b for a in group for b in near[a] if b.track == GREY}
        cells = [(b.track, b.units, *self.place[lane], b.row) for lane, pile in enumerate(self.lanes) for b in pile if b in gone]
        flag = self.flags.pop(group, None)
        track, shares = flag or self._colour(group), {}  # player -> [units, points]
        weight = {}                              # player -> units in halves, where half a block counts half
        for lane, pile in enumerate(self.lanes):
            for b in pile:
                if b in group:
                    player = self.place[lane][0]
                    weight[player] = weight.get(player, 0) + b.units * (1 if b.half else 2)
        for colour, own, player, _, _ in cells:
            if colour != GREY:
                shares.setdefault(player, [0, 0])[0] += own
        for player, share in shares.items():
            if self.locked(player, now):
                share[1] = 0
                continue
            share[1] = self.worth.get(track, 10) * sum(weight.values()) * weight[player] * (cascade + 1) * self.times(player) // 2
            self.run[player] += 1
        if flag:
            _, _, player, lane, _ = next(c for c in cells if c[0] != GREY)
            self.events.append(("flag", player, lane, []))
        self.events.append(("clear", track, units, cascade, shares, cells))
        self._remove(gone)
        self._regroup(now, CASCADE, cascade + 1)

    def _sink_stones(self, now, landed=True):
        """Stones at the bottom of a lane go. `landed`: only those that have finished falling."""
        gone = {pile[0] for lane, pile in enumerate(self.lanes) if pile and self.place[lane][0] not in self.foreign and pile[0].track == STONE and (pile[0].y <= 0 or not landed)}
        if gone:
            self.events += [("sunk", *self.place[lane], pile[0].units) for lane, pile in enumerate(self.lanes) if pile and pile[0] in gone]
            self._remove(gone)
            self._regroup(now, CASCADE, 0)
        return bool(gone)

    def tick(self, now, seconds):
        """Clears groups whose time has come and lets blocks fall. Returns what happened since the last call."""
        while True:
            due = [g for g, (when, _) in self.groups.items() if when <= now]
            if not due:
                break
            self._clear(due[0], now)
        for pile in self.lanes:
            for b in pile:
                b.y = max(float(b.row), b.y - 34 * seconds) if b.y > b.row else min(float(b.row), b.y + 34 * seconds)
                b.x = max(0.0, b.x - 9 * seconds) if b.x > 0 else min(0.0, b.x + 9 * seconds)
        self._sink_stones(now)
        events, self.events = self.events, []
        return events

    def finish(self, now):
        """The song is over: finished groups still count."""
        while self.groups or self._sink_stones(now, False):
            if self.groups:
                self._clear(next(iter(self.groups)), now)
        return self.tick(now, 0)
