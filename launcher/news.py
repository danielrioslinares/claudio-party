"""Is there a newer Claudio Party? The launcher asks GitHub once, when it opens, and says so. The player downloads it from the page of the release.

Only the .exe asks: it knows the address of its own release (packs.json). Whoever starts it from the folder has the code anyway.
Without internet, or if GitHub does not answer, nothing happens.
"""
import re
import threading
import urllib.request
import webbrowser

import pygame as pg

from common import fetch
from . import VERSION
from .games import PACKS
from .page import BAND, INK, PAPER, SOFT, Page


def number(text):
    """"0.10" as (0, 10), which is more than (0, 9). "1.0" is the same as "1"."""
    parts = [int(n) for n in text.split(".")]
    while parts and not parts[-1]:
        parts.pop()
    return tuple(parts)


class News:
    def __init__(self, address=None, version=VERSION):
        """address: where the games of this version are, .../releases/download/v0.1/"""
        found = re.match(r"(https?://.+/releases)/download/[^/]+/$", PACKS.get("address", "") if address is None else address)
        self.page, self.version, self.newer = found and found.group(1) + "/latest", version, None
        if found:
            threading.Thread(target=self._ask, daemon=True).start()

    def _ask(self):
        """The address of the newest release leads to the one with its version in it: .../releases/tag/v0.2"""
        try:
            ask = urllib.request.Request(self.page, headers={"User-Agent": "Claudio Party"}, method="HEAD")
            with urllib.request.urlopen(ask, timeout=15, context=fetch.safe()) as answer:
                found = re.search(r"/releases/tag/v?(\d+(?:\.\d+)*)$", answer.geturl())
            if found and number(found.group(1)) > number(self.version):
                self.newer = found.group(1)
        except Exception:                                        # not worth a word: the games work without it
            pass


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
        for n, line in enumerate(("You have {}. To play online, everybody needs the same version.".format(self.news.version),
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
