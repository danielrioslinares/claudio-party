"""What you see: one tall slanted panel for each game. The chosen one grows and tells what it is. The other pages (who plays,
join a friend, statistics) are in door.py and stats.py and cover it."""
import math
import os
import random
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
import pygame as pg

from common import profile, start
from common.files import read_json, write_json
from . import door, news, photo, stats
from .games import Hours
from .page import BAND, INK, PAPER, bright, font, mix, words

W, H, HEAD, LEAN = 1280, 800, 76, 84                            # everything is measured for a window of this size
WIDE, NARROW = 5.0, 1.45                                        # how much room the chosen panel gets, and the others
SETTINGS = start.HOME / "launcher.json"


def ease(v):
    return v * v * (3 - 2 * v)


class Window:
    def __init__(self, games, size=None):
        if os.name == "nt":                                      # an own button in the task bar, not one of Python
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ClaudioParty.Launcher")
        pg.display.init(), pg.font.init(), pg.joystick.init()   # no sound: the games need the sound card
        pg.key.set_repeat(350, 160)
        if not size:
            wide, high = pg.display.get_desktop_sizes()[0]
            k = min(1.5, wide * 0.8 / W, high * 0.8 / H)
            size = int(W * k), int(H * k)
        pg.display.set_icon(self.icon(games))
        pg.display.set_caption("Claudio Party")
        self.screen = pg.display.set_mode(size, pg.RESIZABLE)
        self.games, self.settings = games, read_json(SETTINGS, {})
        self.at = next((n for n, g in enumerate(games) if g.id == self.settings.get("last")), 0)
        self.room = [1.0 if n == self.at else 0.0 for n in range(len(games))]         # 0 narrow, 1 wide, and on the way between
        self.source = [pg.image.load(str(g.picture)).convert() for g in games]
        self.running, self.full, self.away, self.fresh, self.pressed, self.known = True, False, False, True, "", None
        self.mouse, self.over, self.stick, self.pads = (-1, -1), None, 0, {}
        self.clock, self.hours, self.page, self.behind, self.pictures = pg.time.Clock(), Hours(), None, None, {}
        self.profile, self.news, self.asked = profile.current(), news.News(), False
        for g in games:
            g.news = self.news
            g.take(self.news.list)
        self.fit()
        if not self.profile:
            self.open(door.Who(self) if profile.everybody() else door.Edit(self))

    @staticmethod
    def icon(games, side=64):
        s, k = pg.Surface((side, side), pg.SRCALPHA), side / 64
        s.fill((*BAND, 0))
        pg.draw.rect(s, BAND, s.get_rect(), border_radius=int(12 * k))
        wide = 60 / len(games)
        for n, g in enumerate(games):
            x = 4 + n * (wide - 1)
            pg.draw.polygon(s, g.colour, [(k * u, k * v) for u, v in ((x + 4, 9), (x + wide + 2, 9), (x + wide - 4, 55), (x - 2, 55))])
        return s

    # ------------------------------------------------------------ sizes
    def fit(self):
        """After the window changed its size."""
        self.w, self.h = self.screen.get_size()
        self.k = min(self.w / W, self.h / H)
        self.top = self.px(HEAD)
        self.high, self.lean = max(1, self.h - self.top), self.px(LEAN)
        most = self.w * WIDE / (WIDE + NARROW * max(1, len(self.games) - 1)) + 2 * self.lean
        self.picture = []
        for s in self.source:                                    # as high as the panel, and wide enough for the largest one
            k = max(self.high / s.get_height(), most / s.get_width())
            self.picture.append(pg.transform.smoothscale(s, (math.ceil(s.get_width() * k), math.ceil(s.get_height() * k))))
        shade = pg.Surface((1, 64), pg.SRCALPHA)
        for y in range(64):
            shade.set_at((0, y), (*INK, int(244 * ease(min(1, max(0, (y - 24) / 19))))))
        self.shade = pg.transform.smoothscale(shade, (int(most) + 4, self.high))
        k, line = 3, self.px(7)                                  # the line between two panels, drawn large and made smaller so that it is smooth
        big = pg.Surface(((self.lean + line) * k, self.high * k), pg.SRCALPHA)
        big.fill((*BAND, 0))
        pg.draw.polygon(big, BAND, [(self.lean * k, 0), ((self.lean + line) * k, 0), (line * k, self.high * k), (0, self.high * k)])
        self.line = pg.transform.smoothscale(big, (self.lean + line, self.high))
        self.head, self.behind, self.fresh = self.header(), None, True

    def px(self, v):
        return max(1, round(v * self.k))

    def header(self):
        s = pg.Surface((self.w, self.top))
        s.fill(BAND)
        title = words("Claudio Party", self.px(44), INK)
        x = self.px(30)
        s.blit(title, (x, (self.top - title.get_height()) // 2))
        right = self.corner()[0].x - self.px(20)
        rng, left = random.Random(12), x + title.get_width() + self.px(26)
        for n in range(max(0, int((right - left) / self.px(21)))):                    # confetti in the colours of the games
            c, side = self.games[n % len(self.games)].colour, self.px(rng.choice((9, 11, 13)))
            bit = pg.Surface((side * 4, side * 4), pg.SRCALPHA)
            bit.fill((*c, 0))
            (pg.draw.circle(bit, c, (side * 2, side * 2), side * 1.1) if n % 3 == 0 else pg.draw.rect(bit, c, (side * 0.6, side * 1.3, side * 2.8, side * 1.4)))
            bit = pg.transform.rotozoom(bit, rng.uniform(0, 180), 0.5)
            s.blit(bit, bit.get_rect(center=(left + (n + rng.uniform(0.2, 0.8)) * self.px(21), self.top * rng.uniform(0.18, 0.82))))
        return s

    def corner(self):
        """Where "Join a friend" and the profile are."""
        name = font(self.px(21)).size(self.profile.name if self.profile else "Sign in")[0]
        who = pg.Rect(0, 0, name + self.px(76 if self.profile else 24), self.top)
        who.right = self.w - self.px(24)
        join = pg.Rect(0, (self.top - self.px(46)) // 2, self.px(168), self.px(46))
        join.right = who.x - self.px(14)
        return join, who

    def draw_head(self):
        self.screen.blit(self.head, (0, 0))
        join, who = self.corner()
        over = join.collidepoint(self.mouse) and not self.page
        pg.draw.rect(self.screen, mix(INK, PAPER, 0.16) if over else INK, join, border_radius=self.px(12))
        t = words("Join a friend", self.px(20), PAPER)
        self.screen.blit(t, t.get_rect(center=join.center))
        t = words(self.profile.name if self.profile else "Sign in", self.px(21), INK)
        at = self.screen.blit(t, t.get_rect(midright=(who.right - self.px(6), who.centery)))
        if who.collidepoint(self.mouse):
            pg.draw.rect(self.screen, INK, (at.x, at.bottom - self.px(2), at.w, max(2, self.px(2))))
        if self.profile:
            size = self.px(54), self.px(56)
            self.screen.blit(self.portrait(self.profile, size, self.px(9)), (at.x - size[0] - self.px(8), who.centery - size[1] // 2))

    # ------------------------------------------------------------ pictures of people
    def photo_of(self, who, side):
        """The square picture of a profile of this PC. None if it has none."""
        try:
            return pg.transform.smoothscale(pg.image.load(str(who.picture)).convert(), (side, side))
        except (pg.error, OSError):
            return photo.face(who.face)

    def portrait(self, who, size, lean):
        """who: a Profile, or {"id", "name", "face"} of somebody else. Without a picture: the first letter."""
        own = not isinstance(who, dict)
        key, name, face = (who.id, who.name, who.face) if own else (who["id"], who["name"], who["face"])
        what = key, name[:1], face[:200] + face[-200:], len(face), size, lean
        if what not in self.pictures:
            square = self.photo_of(who, 512) if own else photo.face(face)
            if not square:
                square = pg.Surface((512, 512))
                square.fill(photo.colour(key))
                t = words(name[:1].upper(), 300, PAPER)
                square.blit(t, t.get_rect(center=(256, 256)))
            if len(self.pictures) > 100:
                self.pictures.clear()
            self.pictures[what] = photo.leaning(photo.cover(square, size), size, lean)
        return self.pictures[what]

    def edges(self):
        """Where each panel begins, halfway down, and the end of the last one."""
        share = [NARROW + (WIDE - NARROW) * ease(v) for v in self.room]
        k, x, out = self.w / sum(share), 0.0, [0.0]
        for v in share:
            x += v * k
            out.append(x)
        return out

    def panel_at(self, pos):
        if pos[1] < self.top:
            return None
        x = pos[0] - self.lean * (0.5 - (pos[1] - self.top) / self.high)
        e = self.edges()
        return next((n for n in range(len(self.games)) if x < e[n + 1]), len(self.games) - 1)

    def button(self):
        """Where Play is, once the chosen panel has all its room."""
        share = self.w / (WIDE + NARROW * (len(self.games) - 1))
        return pg.Rect(self.at * NARROW * share + self.px(30), self.h - self.px(96), self.px(170), self.px(58))

    def buttons(self):
        """[(where, text, what the game gets told)]"""
        play = self.button()
        if self.games[self.at].share is not None:
            return [(pg.Rect(play.x + self.px(308), play.y + self.px(5), self.px(126), self.px(48)), "Cancel", "")]
        return [(play, "Play", "")] + ([(play.move(play.w + self.px(12), 0), "Host", "host")] if self.games[self.at].online else [])

    # ------------------------------------------------------------ drawing
    def draw(self):
        if self.page and not self.page.whole and not self.behind:                     # a page that covers only a part
            self.draw_games()
            self.behind = self.screen.copy()
            self.behind.fill((90, 84, 110), (0, self.top, self.w, self.high), pg.BLEND_MULT)
        if not self.page:
            self.draw_games()
        else:
            if not self.page.whole:
                self.screen.blit(self.behind, (0, 0))
            self.page.show(self.screen)
        self.draw_head()
        pg.display.flip()

    def draw_games(self):
        e, last = self.edges(), len(self.games) - 1
        for n in range(last + 1):
            left, right = e[n] - (2 * self.lean if n == 0 else 0), e[n + 1] + (2 * self.lean if n == last else 0)
            s = self.panel(n, e[n], e[n + 1], left, right)
            x0, wide = left - self.lean / 2, math.ceil(right - left) + 1
            self.screen.fblits([(s.subsurface((max(0, int(d + self.lean / 2)), y, min(wide, s.get_width() - max(0, int(d + self.lean / 2))), min(2, self.high - y))),
                                 (round(x0) + max(0, int(d + self.lean / 2)), self.top + y))
                                for y in range(0, self.high, 2) for d in (self.lean * (0.5 - y / self.high),)])
        for x in e[1:-1]:
            self.screen.blit(self.line, (round(x - self.lean / 2 - self.px(7) / 2), self.top))

    def panel(self, n, x0, x1, left, right):
        """One panel, with the corners that the slant cuts off."""
        g, v, picture = self.games[n], ease(self.room[n]), self.picture[n]
        wide = math.ceil(right - left) + self.lean + 2
        s = pg.Surface((wide, self.high))
        origin = left - self.lean / 2                            # the x in the window of this surface's left side
        middle = (x0 + x1) / 2 - origin
        at = min(max(g.focus * picture.get_width() - middle, 0), max(0, picture.get_width() - wide))
        s.blit(picture, (-int(at), -(picture.get_height() - self.high) // 3))
        dim = int(255 * (0.5 + 0.5 * v + (0.22 * (1 - v) if self.over == n else 0)))
        if dim < 255:
            s.fill((dim, dim, min(255, int(dim * 1.06))), special_flags=pg.BLEND_MULT)
        self.shade.set_alpha(int(255 * (0.55 + 0.45 * v)))
        s.blit(pg.transform.scale(self.shade, (wide, self.high)) if wide > self.shade.get_width() else self.shade, (0, 0))
        show = min(1.0, max(0.0, v * 2.5 - 1.5))
        if show > 0:
            self.about(s, g, n, x0 - origin + self.px(30), x1 - x0 - self.px(60), int(255 * show))
        hide = max(0.0, 1 - v * 3)
        if hide > 0:
            turn = 90 - math.degrees(math.atan2(self.lean, self.high))                 # along the lines between the panels
            name, dark = (pg.transform.rotozoom(words(g.name, self.px(42), c), turn, 1) for c in (PAPER, INK))
            y = self.high - self.px(34) - name.get_height() / 2
            x = middle + self.lean * (0.5 - y / self.high)
            for t, d, a in ((dark, self.px(2), 230), (name, 0, 255)):
                t.set_alpha(int(a * hide))
                s.blit(t, t.get_rect(center=(x + d, y + d)))
        return s

    def about(self, s, g, n, x, wide, alpha):
        y, button = self.high - self.px(96), self.button()
        lines, line = [], ""
        for word in g.about.split():
            if font(self.px(21)).size(line + " " + word)[0] > min(wide, self.px(470)):
                lines.append(line)
                line = word
            else:
                line = (line + " " + word).strip()
        lines.append(line)
        parts = [words(t, self.px(17), BAND) for t in (self.score(g) if g.share is None else "", g.players) if t] + [words(t, self.px(21), PAPER) for t in reversed(lines)]
        up = y - self.px(18)
        for k, t in enumerate(parts):
            up -= t.get_height() + (self.px(8) if k == len(parts) - len(lines) else 0)
            t.set_alpha(alpha)
            s.blit(t, (x, up))
            t.set_alpha(255)
        name = words(g.name, self.px(66), PAPER)
        name.set_alpha(alpha)
        s.blit(name, (x - self.px(3), up - name.get_height()))
        name.set_alpha(255)
        busy = {"starting": g.doing, "playing": "Playing"}.get(g.state)
        if busy:
            t = words(busy, self.px(21 if g.share is None else 18), PAPER)
            t.set_alpha(alpha)
            s.blit(t, (x, y + (button.h - t.get_height()) // 2 - (self.px(10) if g.share is not None else 0)))
            t.set_alpha(255)
            if g.share is None:
                return
            bar = pg.Rect(x, y + self.px(40), self.px(290), self.px(10))
            pg.draw.rect(s, mix(INK, PAPER, 0.3), bar, border_radius=self.px(5))
            pg.draw.rect(s, g.colour, (bar.x, bar.y, max(bar.h, round(bar.w * g.share)), bar.h), border_radius=self.px(5))
        for where, text, go in self.buttons() if n == self.at else [(button, "Play", "")]:
            hover = n == self.at and where.collidepoint(self.mouse) and not self.page
            c = PAPER if go or text == "Cancel" else g.colour
            b = pg.Surface(where.size, pg.SRCALPHA)
            pg.draw.rect(b, tuple(min(255, int(v * 1.12) + 12) for v in c) if hover and c != PAPER else (226, 220, 240) if hover else c, b.get_rect(), border_radius=self.px(14))
            t = words(text, self.px(22 if text == "Cancel" else 28), INK if bright(c) else PAPER)
            b.blit(t, t.get_rect(center=b.get_rect().center))
            b.set_alpha(alpha)
            s.blit(b, (x + where.x - button.x, y + where.y - button.y + (self.px(2) if hover and self.pressed == text else 0)))

    def score(self, g):
        """The last line under the description: what the profile has done in it, and how much has to be downloaded first."""
        if self.known is None:
            self.known = {}
            for o in self.games:
                hours, line = (profile.hours(self.profile, o.id), self.profile.ratings(o.id)) if self.profile else (0, [])
                parts, missing = [stats.span(hours) + " played"] * (hours >= 60) + ["ELO {:.0f}".format(r) for r in line[-1:] if len(line) > 1], o.missing()
                if missing > 1e6:                                # less than that is there before anybody notices
                    parts.append("{}ownloads {:.0f} MB first".format("d" if parts else "D", missing / 1e6))
                self.known[o.id] = ", ".join(parts)
        return self.known[g.id]

    # ------------------------------------------------------------ what the player does
    def choose(self, n):
        self.at = n % len(self.games)
        self.settings["last"] = self.games[self.at].id

    def play(self, go=""):
        """go: "host", "join ADDRESS", or nothing for the menu of the game."""
        g = self.games[self.at]
        if not go or g.online:
            g.play(self.profile, go)
        self.fresh = True

    def game(self, name):
        return next((g for g in self.games if g.id == name and g.online), None)

    def open(self, page):
        """Another page, or None for the games."""
        if hasattr(self.page, "close"):
            self.page.close()
        self.page, self.behind, self.known, self.fresh = page, None, None, True

    def stats(self):
        return stats.Stats(self)

    def sign_in(self, who):
        profile.sign_in(who)
        self.profile = profile.current()
        self.open(None)
        self.head = self.header()

    def click(self, pos):
        """In the yellow bar. True if something is there."""
        join, who = self.corner()
        if join.collidepoint(pos):
            self.open(None if isinstance(self.page, door.Join) else door.Join(self))
        elif who.collidepoint(pos):
            self.open(None if isinstance(self.page, stats.Stats) else self.stats() if self.profile else door.Who(self) if profile.everybody() else door.Edit(self))
        return pos[1] < self.top

    def handle(self, e):
        if e.type == pg.QUIT:
            self.running = False
        elif e.type in (pg.VIDEORESIZE, pg.WINDOWSIZECHANGED):
            self.screen = pg.display.get_surface()
            if self.screen.get_size() != (self.w, self.h):
                self.fit()
        elif e.type in (pg.WINDOWEXPOSED, pg.WINDOWRESTORED, pg.WINDOWFOCUSGAINED):
            self.fresh = True
        elif e.type == pg.MOUSEBUTTONDOWN and e.button == 1 and self.click(e.pos):
            self.mouse = e.pos
        elif self.page and e.type not in (pg.JOYDEVICEADDED, pg.JOYDEVICEREMOVED) and not (e.type == pg.KEYDOWN and e.key == pg.K_F11):
            self.mouse = e.pos if e.type in (pg.MOUSEMOTION, pg.MOUSEBUTTONDOWN) else (-1, -1) if e.type == pg.WINDOWLEAVE else self.mouse
            self.fresh |= self.page.handle(e) or e.type in (pg.MOUSEMOTION, pg.WINDOWLEAVE)
        elif e.type == pg.KEYDOWN:
            if e.key in (pg.K_LEFT, pg.K_a):
                self.choose(self.at - 1)
            elif e.key in (pg.K_RIGHT, pg.K_d, pg.K_TAB):
                self.choose(self.at + 1)
            elif pg.K_1 <= e.key < pg.K_1 + len(self.games):
                self.choose(e.key - pg.K_1)
            elif e.key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
                self.play()
            elif e.key == pg.K_h:
                self.play("host")
            elif e.key == pg.K_j:
                self.open(door.Join(self))
            elif e.key == pg.K_p and self.profile:
                self.open(self.stats())
            elif e.key == pg.K_F11:
                self.full = not self.full
                pg.display.toggle_fullscreen()
            elif e.key == pg.K_ESCAPE:
                if self.games[self.at].share is None:
                    self.running = False
                self.games[self.at].cancel()
        elif e.type == pg.MOUSEMOTION:
            before = self.over, self.under(self.mouse)
            self.mouse, self.over = e.pos, self.panel_at(e.pos)
            self.fresh |= before != (self.over, self.under(self.mouse))
        elif e.type == pg.WINDOWLEAVE:
            self.mouse, self.over, self.fresh = (-1, -1), None, True
        elif e.type == pg.MOUSEBUTTONDOWN and e.button == 1:
            self.mouse, n = e.pos, self.panel_at(e.pos)
            self.pressed = self.under(e.pos) if n == self.at else ""
            if n is not None and n != self.at:
                self.choose(n)
            self.fresh = True
        elif e.type == pg.MOUSEBUTTONUP and e.button == 1:
            if self.pressed == "Cancel" and self.under(e.pos) == "Cancel":
                self.games[self.at].cancel()
            if self.pressed in ("Play", "Host") and self.under(e.pos) == self.pressed:
                self.play("host" if self.pressed == "Host" else "")
            self.pressed, self.fresh = "", True
        elif e.type == pg.MOUSEWHEEL and e.y:
            self.choose(min(max(self.at - (1 if e.y > 0 else -1), 0), len(self.games) - 1))
        elif e.type == pg.JOYDEVICEADDED:
            pad = pg.joystick.Joystick(e.device_index)
            self.pads[pad.get_instance_id()] = pad
        elif e.type == pg.JOYDEVICEREMOVED:
            self.pads.pop(e.instance_id, None)
        elif pg.key.get_focused():                               # a gamepad also talks to windows that are not in front
            if e.type == pg.JOYBUTTONDOWN and e.button == 0:
                self.play()
            elif e.type == pg.JOYHATMOTION and e.value[0]:
                self.choose(self.at + e.value[0])
            elif e.type == pg.JOYAXISMOTION and e.axis == 0:
                way = 0 if abs(e.value) < 0.4 else (e.value > 0) - (e.value < 0) if abs(e.value) > 0.6 else self.stick
                if way and way != self.stick:
                    self.choose(self.at + way)
                self.stick = way

    def under(self, pos):
        """What the mouse is on: the text of a button."""
        join, who = self.corner()
        return next((text for where, text, *_ in self.buttons() + [(join, "Join"), (who, "Who")] if where.collidepoint(pos)), "")

    def follow(self):
        """What the games do: this window steps aside while somebody plays, and comes back."""
        for g in self.games:
            before = g.state
            doing, news = g.doing, g.look()
            if g.state == "starting" and doing != getattr(self, "doing", ""):
                self.doing, self.fresh = doing, True
            if not news:
                continue
            self.fresh, self.known = True, None
            if before == "playing":
                self.hours.ended(g, self.games)
            if news == "started":
                self.step_aside()
            elif self.away and not any(o.state for o in self.games):
                self.come_back()
            if news == "failed":
                pg.display.message_box(g.name, "{} could not start.\n\n{}".format(g.name, g.problem), "error")

    def step_aside(self):
        self.away = True
        pg.Window.from_display_module().minimize()

    def come_back(self):
        self.away, window = False, pg.Window.from_display_module()
        window.restore()
        window.focus()

    def frame(self, events, seconds):
        for e in events:
            self.handle(e)
        self.follow()
        self.hours.look(self.games)
        if self.news.fresh:                                      # the newest list has arrived
            self.news.fresh, self.known, self.fresh = False, None, True
            for g in self.games:
                if not g.state:
                    g.take(self.news.list)
        if self.news.newer and not self.asked and not self.page and not self.away and not any(g.state for g in self.games):
            self.open(news.Newer(self, self.news))               # once, and never on top of something else
            self.asked = True
        self.fresh |= bool(self.page and self.page.tick(seconds))
        for n in range(len(self.room)):
            goal = float(n == self.at)
            if self.room[n] != goal:
                step = seconds * 4.5
                self.room[n] = min(goal, self.room[n] + step) if goal > self.room[n] else max(goal, self.room[n] - step)
                self.fresh = True
        if self.fresh and pg.display.get_active():
            self.fresh = False
            self.draw()

    def run(self):
        try:
            while self.running:
                self.frame(pg.event.get(), min(0.05, self.clock.tick(60 if pg.display.get_active() else 10) / 1000))
        finally:
            try:
                write_json(SETTINGS, self.settings)
            except OSError:
                pass
            self.open(None)
            pg.quit()
        for g in self.games:
            g.cancel()                                           # a download, and nothing else
        while any(g.state for g in self.games):                  # without a window, until the hours are written down
            time.sleep(0.5)
            for g in self.games:
                before = g.state
                if g.look() and before == "playing":
                    self.hours.ended(g, self.games)
            self.hours.look(self.games)
