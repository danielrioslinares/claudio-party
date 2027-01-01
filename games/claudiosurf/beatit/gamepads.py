"""Turns what SDL says about gamepads into presses and releases of named buttons.

The left stick and the triggers count as buttons too: past `ON` they are down, below `OFF` they are up again. The stick and
the cross do the same, so a direction is only released when neither of them holds it. Names are those of an Xbox pad.
"""
BUTTONS = {0: "a", 1: "b", 2: "x", 3: "y", 4: "view", 6: "start", 9: "lb", 10: "rb", 11: "up", 12: "down", 13: "left", 14: "right"}
STICK_X, STICK_Y, LEFT_TRIGGER, RIGHT_TRIGGER = 0, 1, 4, 5
ON, OFF = 0.55, 0.40


class Pads:
    def __init__(self):
        self.held = {}                             # (pad, name): what holds it down, "cross", "stick" or "button"
        self.stick = {}                            # (pad, axis): where the stick is, -1 to 1

    def _set(self, pad, name, source, down):
        """Returns [(pad, name, down)] if that changes the button, or []."""
        sources = self.held.setdefault((pad, name), set())
        before = bool(sources)
        sources.add(source) if down else sources.discard(source)
        return [(pad, name, down)] if before != bool(sources) else []

    def button(self, pad, number, down):
        name = BUTTONS.get(number)
        return self._set(pad, name, "button", down) if name else []

    def _way(self, pad, names, value, source, allowed=True):
        """One axis: names are what it presses below and above the middle."""
        found = []
        for name, much in zip(names, (-value, value)):
            if name:
                was = source in self.held.get((pad, name), ())
                found += self._set(pad, name, source, much > OFF if was else allowed and much > ON)
        return sorted(found, key=lambda change: change[2])         # what is let go comes first

    def axis(self, pad, axis, value):
        value /= 32767
        if axis in (STICK_X, STICK_Y):
            self.stick[pad, axis] = value
            x, y = self.stick.get((pad, STICK_X), 0.0), self.stick.get((pad, STICK_Y), 0.0)
            # Sideways steers, so it always counts. Up and down only chooses, so it has to be meant.
            return self._way(pad, ("left", "right"), x, "stick") + self._way(pad, ("up", "down"), y, "stick", abs(y) > abs(x))
        if axis in (LEFT_TRIGGER, RIGHT_TRIGGER):
            return self._way(pad, (None, "lt" if axis == LEFT_TRIGGER else "rt"), value, "trigger")
        return []

    def forget(self, pad):
        """The pad is gone. What it held is let go."""
        found = [(pad, name, False) for (p, name), sources in self.held.items() if p == pad and sources]
        self.held = {key: s for key, s in self.held.items() if key[0] != pad}
        self.stick = {key: s for key, s in self.stick.items() if key[0] != pad}
        return found
