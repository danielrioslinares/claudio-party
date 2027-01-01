"""Who plays here: choosing a profile, making or changing one. And how to get into the game of a friend."""
import os
import queue
import threading

import pygame as pg

from common import net, profile
from . import photo
from .page import BAND, INK, LIFT, PAPER, SOFT, Page, mix

BAD = (255, 128, 120)


class Who(Page):
    """Everybody who has a profile on this PC."""
    TILE = 190, 250, 40                                          # width, height, slant

    def draw(self, s):
        px, (wide, high, lean) = self.px, map(self.px, self.TILE)
        s.fill(INK)
        people = profile.everybody()
        each = wide - lean + px(18)
        row = max(1, min(len(people) + 1, (self.w.w - px(80)) // each))
        rows = -(-(len(people) + 1) // row)
        y = self.w.top + max(px(30), (self.w.h - self.w.top - rows * (high + px(70))) // 2 - px(60))
        self.say(s, "Who plays?", 44, PAPER, self.w.w / 2, y, "middle")
        y += px(90)
        for n, who in enumerate(people + [None]):
            x = (self.w.w - each * row - lean) // 2 + n % row * each
            at = pg.Rect(x, y + n // row * (high + px(64)), wide, high)
            over = at.collidepoint(self.w.mouse)
            if who:
                s.blit(self.w.portrait(who, (wide, high), lean), at.move(0, -px(6) if over else 0))
            else:
                pg.draw.polygon(s, mix(LIFT, PAPER, 0.12) if over else LIFT, [(at.x + lean, at.y), (at.right, at.y), (at.right - lean, at.bottom), (at.x, at.bottom)])
                for box in ((px(44), px(6)), (px(6), px(44))):
                    pg.draw.rect(s, SOFT, pg.Rect((0, 0), box).move(at.centerx - box[0] // 2, at.centery - box[1] // 2), border_radius=px(3))
            self.say(s, who.name if who else "New player", 21, PAPER if who or over else SOFT, at.centerx - lean / 2, at.bottom + px(10), "middle")
            self.spot(s, at, (lambda who=who: self.w.sign_in(who)) if who else lambda: self.w.open(Edit(self.w)), who.id if who else "new")


class Edit(Page):
    """A new profile, or the own one. The square shows what the others get to see."""
    SIDE = 320

    def __init__(self, window, who=None):
        super().__init__(window)
        self.who, self.text, self.most = who, who.name if who else "", profile.NAME
        self.cut, self.drag = None, False
        self.now = self.w.photo_of(who, 512) if who and who.picture.exists() else None
        pg.key.start_text_input()

    def draw(self, s):
        px, side = self.px, self.px(self.SIDE)
        s.fill(INK)
        x, y = self.w.w // 2 - px(470), self.w.top + max(px(40), (self.w.h - self.w.top - px(470)) // 2)
        self.at = pg.Rect(x, y, side, side)
        if self.cut or self.now:
            s.blit(self.cut.square(side) if self.cut else pg.transform.smoothscale(self.now, (side, side)), self.at)
        else:
            pg.draw.rect(s, LIFT, self.at)
            self.say(s, "Drop a picture here", 21, SOFT, self.at.centerx, self.at.centery - px(14), "middle")
        if os.name == "nt":
            self.button(s, (x, y + side + px(20), side, px(50)), "Choose a picture", self.choose)
        for n, line in enumerate(("Drag the picture to move it.", "Turn the wheel to make it larger.") if self.cut else ("You can also drop a file on this window.",)):
            self.say(s, line, 16, SOFT, x, y + side + px((84 if os.name == "nt" else 16) + 23 * n))
        x += side + px(70)
        self.say(s, "Change your profile" if self.who else "New player", 44, PAPER, x, y - px(10))
        self.say(s, "Name", 18, SOFT, x, y + px(74))
        self.field(s, (x, y + px(102), px(420), px(58)), "Up to 12 letters")
        text = "Your hours, matches, and ELO are saved on this computer.\nIn a game, friends see your name, picture, and ELO."
        for n, line in enumerate(text.split("\n")):
            self.say(s, line, 18, SOFT, x, y + px(182 + 27 * n))
        if self.problem:
            self.say(s, self.problem, 18, BAD, x, y + px(246))
        self.button(s, (x, y + side - px(38), px(170), px(58)), "Save", self.enter, BAND, 26)
        self.button(s, (x + px(186), y + side - px(38), px(170), px(58)), "Cancel" if self.who or self.w.profile or profile.everybody() else "Play without", self.back)

    def back(self):
        self.w.open(self.w.stats() if self.who else Who(self.w) if not self.w.profile and profile.everybody() else None)

    def enter(self):
        name = profile.clean_name(self.text)
        same = profile.find(name)
        if not name:
            self.problem = "Write a name first."
        elif same and (not self.who or same.id != self.who.id):
            self.problem = "There is already a {} on this computer.".format(same.name)
        else:
            try:
                who = self.who or profile.make(name)
                who.name = name
                if self.cut:
                    who.face = photo.small(self.cut.square(512))
                    pg.image.save(self.cut.square(512), str(who.picture))
                who.save()
                self.w.sign_in(who)
            except (OSError, pg.error) as problem:
                self.problem = "It could not be saved: {}".format(problem)

    def choose(self):
        path = photo.ask()
        self.w.fresh = True
        if path:
            self.take(path)

    def take(self, path):
        try:
            self.cut, self.problem = photo.Cut(photo.load(path)), ""
        except (pg.error, OSError, ValueError):
            self.problem = "This file is no picture that can be read here. Use JPG or PNG."

    def handle(self, e):
        if e.type == pg.DROPFILE:
            self.take(e.file)
        elif self.cut and e.type == pg.MOUSEWHEEL:
            self.cut.zoom(1.1 ** e.y)
        elif self.cut and e.type == pg.MOUSEBUTTONDOWN and e.button == 1 and self.at.collidepoint(e.pos):
            self.drag = True
        elif self.drag and e.type == pg.MOUSEMOTION:
            self.cut.move(e.rel[0] / self.at.w, e.rel[1] / self.at.w)
            self.w.fresh = True
            return False
        else:
            self.drag = self.drag and e.type != pg.MOUSEBUTTONUP
            return super().handle(e)
        return True


class Join(Page):
    """The address of a friend is enough: it says itself which game is open there."""
    whole = False

    def __init__(self, window):
        super().__init__(window)
        self.finder, self.answers, self.busy, self.seen = net.Finder(), queue.Queue(), False, None
        self.text = self.w.settings.get("address", "")
        try:                                                     # a friend has sent it, and it has just been copied
            host, port = net.split(self.pasted())
            self.text = net.shown(host, port) if host.count(".") == 3 and host.replace(".", "").isdigit() or ":" in host else self.text
        except ValueError:
            pass
        pg.key.start_text_input()

    def close(self):
        self.finder.stop()

    def draw(self, s):
        px = self.px
        found = self.games()
        box = pg.Rect(0, 0, px(760), px(296 + 66 * max(1, min(4, len(found))) - (24 if not found else 0)))
        box.center = self.w.w // 2, self.w.top + (self.w.h - self.w.top) // 2
        pg.draw.rect(s, INK, box, border_radius=px(22))
        x, y, wide = box.x + px(40), box.y + px(30), box.w - px(80)
        self.say(s, "Join a friend", 40, PAPER, x, y)
        self.say(s, "Type the address that your friend sees in the game. It works for every game.", 18, SOFT, x, y + px(54))
        self.field(s, (x, y + px(92), wide - px(176), px(58)), "83.45.1.2")
        self.button(s, (x + wide - px(160), y + px(92), px(160), px(58)), "Asking" if self.busy else "Join", self.enter, BAND, 26, "join")
        self.say(s, self.problem, 17, BAD, x, y + px(160), wide=wide)
        y += px(200)
        self.say(s, "In your network", 18, SOFT, x, y)
        y += px(32)
        if not found:
            self.say(s, "No open game yet. It appears here by itself.", 20, PAPER, x, y + px(8))
        for host, there in found[:4]:
            g, at = self.w.game(there["game"]), pg.Rect(x, y, wide, px(56))
            over = at.collidepoint(self.w.mouse)
            pg.draw.rect(s, mix(LIFT, PAPER, 0.14) if over else LIFT, at, border_radius=px(12))
            pg.draw.rect(s, g.colour, (at.x, at.y, px(14), at.h), border_top_left_radius=px(12), border_bottom_left_radius=px(12))
            self.say(s, g.name, 22, PAPER, at.x + px(32), at.y + px(14))
            self.say(s, there["name"], 20, PAPER, at.x + px(220), at.y + px(15), wide=px(230))
            count = "{} of {}".format(there["players"], there["most"]) if there["most"] else "{} playing".format(there["players"])
            self.say(s, count, 18, SOFT, at.right - px(20), at.y + px(17), "right")
            self.spot(s, at, lambda host=host, there=there: self.go(host, there["port"], there), host + str(there["port"]))
            y += px(66)

    def games(self):
        return [(host, there) for host, there in self.finder.found() if self.w.game(there["game"])]

    def tick(self, seconds):
        now = [(h, t["players"], t["name"]) for h, t in self.games()]
        fresh, self.seen = now != self.seen, now
        try:
            host, port, answer = self.answers.get_nowait()
        except queue.Empty:
            return fresh
        self.busy = False
        if isinstance(answer, str):
            self.problem = answer
        else:
            self.go(host, port, answer)
        return True

    def enter(self):
        if self.busy:
            return
        try:
            host, port = net.split(self.text)
        except ValueError:
            self.problem = "This is no address. It looks like 83.45.1.2."
            return
        self.busy, self.problem = True, ""

        def ask():
            try:
                answer = net.ask(host, port)
            except ValueError:
                answer = "Something else answers there, or a game that is older than this one."
            except OSError:
                answer = "Nobody answers there. Is the game open, and is the address right?"
            self.answers.put((host, port, answer))
        threading.Thread(target=ask, daemon=True).start()

    def go(self, host, port, there):
        g = self.w.game(there["game"])
        if not g:
            self.problem = "Your friend plays a game that you don't have: {}.".format(there["game"])
        elif g.state:
            self.problem = "{} is already open.".format(g.name)
        else:
            self.w.settings["address"] = net.shown(host, port)
            self.w.open(None)
            self.w.choose(self.w.games.index(g))
            self.w.play("join " + net.shown(host, port))
