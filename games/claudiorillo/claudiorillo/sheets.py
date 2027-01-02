"""The finished drawings of a round: they arrive as actions, and are drawn little by little while people play."""
import pygame as pg
from .chain import kept
from .engine import Doc
from .ui import LINE, MUT, PAPER, SHADE


class Sheets:
    """Everybody has every drawing before it is needed. Nothing here makes the window wait."""

    def __init__(self):
        self.size = (900, 616)
        self.clear()

    def clear(self):
        self.ops, self.pics, self.small, self.todo, self.busy = {}, {}, {}, [], None

    def add(self, i, ops, seen=True):
        """seen: a drawing that will be shown, and not only the ground of another one."""
        if self.ops.get(i) != ops:
            self.ops[i] = ops
            self.pics.pop(i, None)
            if seen:
                self.todo.append(i)

    def want(self, i):
        """This one is needed now."""
        if i in self.todo:
            self.todo.remove(i)
            self.todo.insert(0, i)
            if self.busy and self.busy[0] != i:
                self.todo.insert(1, self.busy[0])
                self.busy = None

    def work(self, ms=7):
        """Draws for a few thousandths of a second."""
        end = pg.time.get_ticks() + ms
        while pg.time.get_ticks() < end and (self.busy or self.todo):
            if not self.busy:
                i = self.todo.pop(0)
                if i in self.pics:
                    continue
                self.busy = (i, self._doc(), list(kept(self.ops[i])))
            i, doc, left = self.busy
            if left:
                doc.push(left.pop(0))
            else:
                self.pics[i] = pg.transform.smoothscale(doc.flat(), self.size)
                self.busy = None

    def _doc(self):
        d = Doc()
        d.snapping = False
        return d

    def full(self, i):
        """The drawing in its real size, for a file."""
        d = self._doc()
        for o in kept(self.ops.get(i, [])):
            d.push(o)
        return d.flat()

    def draw(self, u, i, x, y, w, h, shade=True):
        """Shows drawing number i. While it is not ready: an empty sheet."""
        if shade:
            u.box(x + 3, y + 4, w, h, SHADE, 4)
        q = u.rect(x, y, w, h)
        im = self.pics.get(i)
        if im is None:
            self.want(i)
            u.scr.fill(PAPER, q)
            if i is not None:
                u.text("…", x + w / 2, y + h / 2 - min(8, h / 8), min(40, h / 3), LINE if h < 80 else MUT, "D", "c")
            return
        k = (i, q.size)
        if k not in self.small:
            if len(self.small) > 90:
                self.small.clear()
            self.small[k] = pg.transform.smoothscale(im, q.size).convert()
        u.scr.blit(self.small[k], q)
