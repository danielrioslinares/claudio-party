"""What is new on GitHub. When the launcher of the .exe opens, it reads games.json from the newest release:

    release     its number
    launcher    the newest launcher. If it is newer than this one, the player is asked whether to open the download page
    common      the code that the games share, and
    games       every game: the file, and in which release it is. A game that has not changed stays in an older release

So a new game reaches everybody without a new launcher. Without internet the last list counts, or the one inside the .exe.
Whoever starts the launcher from the folder has the code anyway, and nobody is asked.
"""
import json
import re
import threading
import urllib.request
import webbrowser

import pygame as pg

from common import fetch, start
from common.files import read_json, write_json
from . import games
from .page import BAND, INK, PAPER, SOFT, Page

LIST, FORMAT = "games.json", 1


def number(text):
    """"0.10" as (0, 10), which is more than (0, 9). "1.0" is the same as "1"."""
    parts = [int(n) for n in re.findall(r"\d+", str(text))]
    while parts and not parts[-1]:
        parts.pop()
    return tuple(parts)


def fine(pack):
    return bool(re.match(r"[a-z]+-[0-9a-f]{10}\.zip$", pack["file"]) and re.match(r"v[\w.]+$", pack["release"])
                and re.match(r"[0-9a-f]{64}$", pack["sha256"]) and isinstance(pack["size"], int))


class News:
    def __init__(self, own=None):
        """own: packs.json of this launcher."""
        self.own = games.PACKS if own is None else own
        self.base, self.newer, self.seen = self.own.get("base", ""), None, start.HOME / LIST
        self.page, self.list, self.fresh, self.thread, self.near = self.base + "/releases/latest", self.own, False, None, ()
        if self.own:
            near = fetch.near(LIST)                              # next to the .exe: a folder that was copied from a friend, or dist
            for more in (read_json(self.seen, {}), read_json(near, {}) if near else {}):
                if self.fits(more) and number(more["release"]) >= number(self.list.get("release", "")):
                    self.list = more
            self.near = number(self.list["release"]) if near and self.list == read_json(near, {}) else ()
        if self.base:
            self.thread = threading.Thread(target=self._ask, daemon=True)
            self.thread.start()

    def fits(self, there):
        """Whether this launcher can use the list. Games that need another Python need another launcher too."""
        try:
            return there["format"] == FORMAT and there["python"] == self.own["python"] and fine(there["common"]) and all(fine(p) for p in there["games"].values())
        except (KeyError, TypeError, AttributeError):
            return False

    def _ask(self):
        try:
            ask = urllib.request.Request(self.page + "/download/" + LIST, headers={"User-Agent": "Claudio Party", "Cache-Control": "no-cache"})
            with urllib.request.urlopen(ask, timeout=15, context=fetch.safe()) as answer:
                there = json.loads(answer.read(1 << 20).decode("utf-8"))
            if self.fits(there):
                write_json(self.seen, there)
                if number(there["release"]) >= self.near:        # also if the one inside the .exe is higher: that was never published
                    self.list, self.fresh = there, True
            if number(there["launcher"]["version"]) > number(self.own["version"]):
                self.newer = there["launcher"]["version"]
        except Exception:                                        # not worth a word: the games that are here work without it
            pass

    def wait(self, seconds):
        """Until the answer is there, but not for long."""
        if self.thread:
            self.thread.join(seconds)


class Newer(Page):
    """The question. It covers only a part of the games."""
    whole = False

    def __init__(self, window, news):
        super().__init__(window)
        self.news = news

    def draw(self, s):
        px = self.px
        box = pg.Rect(0, 0, px(660), px(304))
        box.center = self.w.w // 2, self.w.top + (self.w.h - self.w.top) // 2
        pg.draw.rect(s, INK, box, border_radius=px(22))
        x, y = box.x + px(40), box.y + px(30)
        self.say(s, "Claudio Party {} is out".format(self.news.newer), 40, PAPER, x, y, wide=box.w - px(80))
        for n, line in enumerate(("You have {}. To play online, everybody needs the same version.".format(self.news.own.get("version", "an older one")),
                                  "Download the new .exe and open it instead of this one.", "Your profiles and statistics stay.")):
            self.say(s, line, 19, SOFT, x, y + px(64 + 29 * n))
        self.button(s, (x, box.bottom - px(90), px(300), px(58)), "Open download page", self.download, BAND, 24)
        self.button(s, (x + px(316), box.bottom - px(90), px(150), px(58)), "Not now", self.back, None, 24)

    def download(self):
        webbrowser.open(self.news.page)
        self.back()

    def handle(self, e):
        if e.type == pg.JOYBUTTONDOWN and e.button in (0, 1):
            self.back() if e.button else self.download()
            return True
        return super().handle(e)
