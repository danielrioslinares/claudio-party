"""What all pages of the launcher have in common: buttons, a text field, the keyboard, notes next to the mouse.

A page draws itself new each time something changed. While it draws, it says where its buttons are, so there is no second list
of them to keep up to date.
"""
import pathlib
from functools import lru_cache

import pygame as pg

INK, PAPER, BAND = (30, 24, 44), (255, 255, 255), (255, 201, 60)
LIFT, SOFT, LINE = (48, 40, 68), (182, 174, 202), (66, 57, 90)      # a raised area, quiet words, lines


@lru_cache(60)
def font(size):
    return pg.font.Font(str(pathlib.Path(__file__).with_name("Fredoka.ttf")), max(6, size))


@lru_cache(600)
def words(text, size, colour):
    return font(size).render(text, True, colour)


def mix(a, b, v):
    return tuple(round(x + (y - x) * v) for x, y in zip(a, b))


def bright(c):
    return c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11 > 140


class Page:
    whole = True                                                 # covers the games, and not only a part of them

    def __init__(self, window):
        self.w, self.spots, self.notes = window, [], []          # spots: [(where, what it does, name)]. notes: [(where, text)]
        self.chosen, self.down, self.text, self.most = None, None, None, 60          # chosen: name of the button for the keyboard. text: of the field
        self.problem = ""

    px = property(lambda self: self.w.px)

    # ------------------------------------------------------------ drawing
    def draw(self, s):
        raise NotImplementedError

    def show(self, s):
        self.spots, self.notes = [], []
        self.draw(s)
        note = next((text for where, text in reversed(self.notes) if where.collidepoint(self.w.mouse)), None)
        if note:
            self.note(s, note)

    def note(self, s, text):
        lines = [words(t, self.px(17), INK) for t in text.split("\n")]
        box = pg.Rect(0, 0, max(t.get_width() for t in lines) + self.px(24), sum(t.get_height() for t in lines) + self.px(14))
        box.midbottom = self.w.mouse[0], self.w.mouse[1] - self.px(12)
        if box.top < self.w.top:
            box.top = self.w.mouse[1] + self.px(24)
        box.clamp_ip(s.get_rect())
        pg.draw.rect(s, PAPER, box, border_radius=self.px(8))
        y = box.y + self.px(7)
        for t in lines:
            s.blit(t, (box.x + self.px(12), y))
            y += t.get_height()

    def say(self, s, text, size, colour, x, y, side="left", wide=None):
        """Words at (x, y). side: which side of them is at x. wide: cut them off there. Returns where they are."""
        size = self.px(size)
        if wide and font(size).size(text)[0] > wide:
            while text and font(size).size(text + "…")[0] > wide:
                text = text[:-1]
            text += "…"
        t = words(text, size, colour)
        return s.blit(t, t.get_rect(**{{"left": "topleft", "right": "topright", "middle": "midtop"}[side]: (round(x), round(y))}))

    def button(self, s, where, text, action, colour=None, size=20, name=None):
        """colour: None for a quiet one. name: if another button has the same text."""
        where, name = pg.Rect(where), name or text
        over = where.collidepoint(self.w.mouse)
        c = colour or LIFT
        pg.draw.rect(s, mix(c, PAPER, 0.14) if over else c, where.move(0, self.px(2) if over and self.down == name else 0), border_radius=self.px(12))
        t = words(text, self.px(size), INK if colour and bright(colour) else PAPER)
        s.blit(t, t.get_rect(center=where.move(0, self.px(2) if over and self.down == name else 0).center))
        self.spot(s, where, action, name)

    def spot(self, s, where, action, name):
        if self.chosen == name:
            pg.draw.rect(s, BAND, where.inflate(self.px(8), self.px(8)), max(2, self.px(2)), border_radius=self.px(15))
        self.spots.append((pg.Rect(where), action, name))

    def field(self, s, where, hint, size=26):
        """The text field. There is never more than one on a page."""
        where = pg.Rect(where)
        pg.draw.rect(s, PAPER, where, border_radius=self.px(12))
        x, text = where.x + self.px(16), self.text
        while text and font(self.px(size)).size(text)[0] > where.w - self.px(36):
            text = text[1:]
        t = words(text or hint, self.px(size), INK if text else (150, 144, 164))
        s.blit(t, (x, where.centery - t.get_height() // 2))
        end = x + (t.get_width() if text else 0) + self.px(2)
        pg.draw.rect(s, (220, 60, 110), (end, where.y + self.px(10), max(2, self.px(2)), where.h - self.px(20)))

    # ------------------------------------------------------------ the player
    def enter(self):
        """Enter was pressed, and no button is chosen."""

    def back(self):
        self.w.open(None)

    def tick(self, seconds):
        """Called all the time. True if something has to be drawn again."""
        return False

    def handle(self, e):
        """True if the page took care of it."""
        names = [name for _, _, name in self.spots]
        if e.type == pg.KEYDOWN:
            held = e.__dict__.get("mod", 0)
            if e.key == pg.K_ESCAPE:
                self.back()
            elif e.key in (pg.K_TAB, pg.K_DOWN, pg.K_UP) and names:
                at = names.index(self.chosen) if self.chosen in names else None
                back = e.key == pg.K_UP or held & pg.KMOD_SHIFT
                self.chosen = names[(-1 if back else 0) if at is None else (at + (-1 if back else 1)) % len(names)]
            elif e.key in (pg.K_RETURN, pg.K_KP_ENTER) or e.key == pg.K_SPACE and self.text is None:
                self.press(self.chosen) if self.chosen in names else self.enter()
            elif self.text is not None and e.key == pg.K_BACKSPACE:
                self.write("" if held & pg.KMOD_CTRL else self.text[:-1])
            elif self.text is not None and e.key == pg.K_v and held & pg.KMOD_CTRL:
                self.write(self.text + self.pasted())
            elif e.key == pg.K_F11:
                return False
        elif e.type == pg.TEXTINPUT and self.text is not None:
            self.write(self.text + e.text)
        elif e.type == pg.MOUSEBUTTONDOWN and e.button == 1:
            self.down, self.chosen = self.under(e.pos), None
        elif e.type == pg.MOUSEBUTTONUP and e.button == 1:
            name, self.down = self.down, None
            if name is not None and self.under(e.pos) == name:
                self.press(name)
        elif e.type == pg.JOYBUTTONDOWN and e.button in (0, 1) and pg.key.get_focused():
            self.back() if e.button else self.press(self.chosen) if self.chosen in names else self.enter()
        elif e.type == pg.JOYHATMOTION and any(e.value) and names and pg.key.get_focused():
            at = names.index(self.chosen) if self.chosen in names else -1
            self.chosen = names[(at + (1 if e.value[0] - e.value[1] > 0 else -1)) % len(names)]
        else:
            return False
        return True

    def under(self, pos):
        return next((name for where, _, name in reversed(self.spots) if where.collidepoint(pos)), None)

    def press(self, name):
        next(action for _, action, n in self.spots if n == name)()

    def write(self, text):
        self.text, self.problem, self.chosen = "".join(c for c in text if c.isprintable())[:self.most], "", None

    @staticmethod
    def pasted():
        try:
            return (pg.scrap.get_text() or "").strip()
        except pg.error:
            return ""
