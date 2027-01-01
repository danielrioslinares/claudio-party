"""The list of songs, each with a row that shows at a glance what every instrument plays."""
import datetime
import time
import unicodedata

import numpy as np

from . import sdl
from .sdl import Key
from .rarity import SCALE
from .vector import BLACK, FAINT, NAMES, QUIET, RULE, TEXT, WHITE

LANES = ("drums", "bass", "vocals", "piano", "other")
PANEL, HOVER, PICKED = (13, 17, 24), (19, 25, 35), (26, 35, 50)
ALARM, GOLD = (240, 96, 80), (248, 212, 78)
STAR = [(np.sin(k * np.pi / 5) * r, -np.cos(k * np.pi / 5) * r) for k in range(10) for r in ((1.0, 0.45)[k % 2],)]
STAR = np.array([(*a, *b) for a, b in zip(STAR, STAR[1:] + STAR[:1])], np.float32)


def plain(text):
    """For the search: no capitals and no accents."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()


def ago(when):
    """The day a song came: today, yesterday, 28 Dec, or 28 Dec 25 if it was another year."""
    try:
        came = datetime.date.fromisoformat(when[:10])
    except ValueError:
        return "-"
    today = datetime.date.today()
    if 0 <= (today - came).days < 2:
        return ("today", "yesterday")[(today - came).days]
    month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[came.month - 1]
    return f"{came.day} {month}" + (f" {came.year % 100:02d}" if came.year != today.year else "")


def clock(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


class Button:
    def __init__(self, text, action, primary=False):
        self.text, self.action, self.primary = text, action, primary
        self.box = (0, 0, 0, 0)

    def draw(self, c, x, y, mouse):
        u = c.u
        from .vector import text_width
        w, h = text_width(self.text, 15 * u) + 44 * u, 46 * u
        self.box = (x, y, w, h)
        over = self.over(mouse)
        if self.primary:
            c.boxes(x, y, w, h, TEXT if over else (196, 206, 220))
        else:
            c.boxes(x, y, w, h, PICKED if over else HOVER)
        c.text(self.text, x + w / 2, y + h / 2 - 7.5 * u, 15 * u, BLACK if self.primary else TEXT, "centre", weight=1.25 if self.primary else 1)
        return w

    def over(self, mouse):
        x, y, w, h = self.box
        return x <= mouse[0] < x + w and y <= mouse[1] < y + h


class SongList:
    """Rows of songs. `on_play(entry)` is called for a click or Enter."""

    ROW = 96
    SORTS = {"title": lambda e: (e.title.lower(), e.artist.lower()), "length": lambda e: e.seconds,
             "tempo": lambda e: e.tempo, "busy": lambda e: e.busy, "added": lambda e: (e.added, e.title.lower())}

    def __init__(self, shelf, jobs, on_play, favourites=None, save=lambda: None, order=None):
        self.shelf, self.jobs, self.on_play = shelf, jobs, on_play
        self.order = {} if order is None else order           # how it is sorted, kept in the settings
        self.sort = self.order.get("by") if self.order.get("by") in self.SORTS else "title"
        self.backwards = self.order.get("backwards", False) is True
        self.scroll, self.picked, self.mouse = 0.0, None, (-1, -1)
        self.doomed = None                                    # the song that a second Delete removes
        self.area, self._heads, self._crosses = (0, 0, 1, 1), {}, []
        self._sorted, self._stamp = [], None
        self.favourites, self.save = [] if favourites is None else favourites, save      # names of folders
        self.search, self._stars, self._clear = "", [], (0, 0, 0, 0)

    # ---------------------------------------------------------------------------- content
    def songs(self):
        stamp = (len(self.shelf.entries), tuple(self.shelf._seen.values()), self.sort, self.backwards, self.search, tuple(self.favourites))
        if stamp != self._stamp:
            found = [e for e in self.shelf.entries.values() if self._fits(f"{e.title} {e.artist} {e.song['file']}")]
            found.sort(key=self.SORTS[self.sort], reverse=self.backwards)
            self._sorted = sorted(found, key=lambda e: e.folder.name not in self.favourites)          # favourites on top
            self._stamp = stamp
        return self._sorted

    def rows(self):
        order = {"running": 0, "failed": 1, "waiting": 2}
        jobs, songs = sorted((j for j in self.jobs.jobs if self._fits(j.path.stem)), key=lambda j: order.get(j.state, 3)), self.songs()
        loved = sum(e.folder.name in self.favourites for e in songs)
        return songs[:loved] + jobs + songs[loved:]

    def _fits(self, text):
        text = plain(text)
        return all(word in text for word in plain(self.search).split())

    def find(self, text):
        """Shows only the songs that have all these words in their title, artist or file name, and goes to the first."""
        self.search, self.scroll, self.doomed = text.lstrip()[:60], 0.0, None
        if self.search:
            self.picked = next((e.folder.name for e in self.songs()), None)

    def love(self, entry):
        """A favourite stays on top. Again, and it is none any more."""
        name = entry.folder.name
        self.favourites.remove(name) if name in self.favourites else self.favourites.append(name)
        self.save()

    def _row_at(self, x, y):
        left, top, w, h = self.area
        if not (left <= x < left + w and top <= y < top + h):
            return None
        k = int((y - top + self.scroll) // self.row)
        rows = self.rows()
        return rows[k] if 0 <= k < len(rows) else None

    # ---------------------------------------------------------------------------- input
    def handle(self, e, density):
        """Returns True if the event was for the list."""
        if e.kind in ("move", "button", "wheel"):
            self.mouse = (e.x * density, e.y * density)
        if e.kind == "wheel":
            self.scroll -= e.dy * self.row * 0.9
            return True
        if e.kind == "button" and e.button == 1:
            for name, (x, y, w, h) in self._heads.items():
                if x <= self.mouse[0] < x + w and y <= self.mouse[1] < y + h:
                    self.backwards = not self.backwards if self.sort == name else name != "title"
                    self.sort = name
                    self.order.update(by=self.sort, backwards=self.backwards)
                    self.save()
                    return True
            for job, (x, y, r) in self._crosses:
                if abs(self.mouse[0] - x) < r and abs(self.mouse[1] - y) < r:
                    self.jobs.cancel(job)
                    return True
            x, y, w, h = self._clear
            if self.search and x <= self.mouse[0] < x + w and y <= self.mouse[1] < y + h:
                self.find("")
                return True
            row = self._row_at(*self.mouse)
            if hasattr(row, "song") and self._on_star():
                self.love(row)
                return True
            if row is not None and hasattr(row, "song"):
                self.picked, self.doomed = row.folder.name, None
                self.on_play(row)
                return True
        if e.kind == "text":
            self.find(self.search + e.path)
            return True
        if e.kind == "key" and e.key == Key.BACKSPACE:
            self.find(self.search[:-1])
            return True
        if e.kind == "key":
            songs = self.songs()
            at = next((k for k, s in enumerate(songs) if s.folder.name == self.picked), None)
            jump = {Key.DOWN: 1, Key.UP: -1, Key.PAGE_DOWN: 6, Key.PAGE_UP: -6, Key.HOME: -10**6, Key.END: 10**6}.get(e.key)
            if jump and songs:
                at = 0 if at is None else min(max(at + jump, 0), len(songs) - 1)
                self.picked, self.doomed = songs[at].folder.name, None
                self._show(songs[at])
                return True
            if at is not None and e.key == Key.TAB and not e.repeat:
                self.love(songs[at])
                self._show(songs[at])
                return True
            if at is not None and e.key in (Key.ENTER, Key.PAD_ENTER):
                self.on_play(songs[at])
                return True
            if at is not None and e.key == Key.DELETE and not e.repeat:
                if self.doomed == self.picked:
                    self.shelf.remove(songs[at])
                    self.picked = self.doomed = None
                else:
                    self.doomed = self.picked
                return True
        return False

    def _on_star(self):
        return self.area[0] <= self.mouse[0] < self.area[0] + 52 * self.row / self.ROW

    def _show(self, entry):
        """Scrolls so far that this song can be seen."""
        top = self.rows().index(entry) * self.row
        self.scroll = min(max(self.scroll, top + self.row - self.area[3]), top)

    @property
    def chosen(self):
        return self.shelf.entries.get(self.picked)

    # ---------------------------------------------------------------------------- drawing
    def draw(self, c, x, y, w, h):
        u, rows = c.u, self.rows()
        self.row = self.ROW * u
        head = 56 * u
        self.area = (x, y + head, w, h - head)
        limit = max(0.0, len(rows) * self.row - (h - head))
        self.scroll = min(max(self.scroll, 0.0), limit)
        title_w, number_w, busy_w, added_w = 0.235 * w, 96 * u, 128 * u, 146 * u
        columns = {"title": (x + 56 * u, title_w - 66 * u), "length": (x + title_w, number_w),
                   "tempo": (x + title_w + number_w, number_w), "busy": (x + title_w + 2 * number_w, busy_w),
                   "added": (x + title_w + 2 * number_w + busy_w, added_w)}
        strip_x = x + title_w + 2 * number_w + busy_w + added_w + 24 * u
        strip_w = x + w - strip_x - 28 * u
        over = self._row_at(*self.mouse)
        self._crosses = []
        first = int(self.scroll // self.row)
        for k in range(first, min(len(rows), first + int((h - head) // self.row) + 2)):
            top = y + head + k * self.row - self.scroll
            row = rows[k]
            if hasattr(row, "song"):
                self._song(c, row, x, top, w, columns, strip_x, strip_w, row is over, row.folder.name == self.picked)
            else:
                self._job(c, row, x, top, w, columns, strip_x, strip_w)
        if self.search and not rows:
            c.text(f"No song has \"{self.search}\" in its name", x + w / 2, y + head + 90 * u, 22 * u, QUIET, "centre", width=w * 0.9)
        # Covers rows that slide under the head and past the end, then draws the head
        c.boxes(x - 2, y - self.row, w + 4, self.row + head, BLACK)
        c.boxes(x - 2, y + h, w + 4, self.row, BLACK)
        self._heads = {}
        for name, text in (("title", "Song"), ("length", "Length"), ("tempo", "Tempo"), ("busy", "Boxes/min"), ("added", "Added")):
            hx, hw = columns[name]
            chosen = self.sort == name
            arrow = (" ↓" if self.backwards else " ↑") if chosen else ""
            size = 11.5 * u
            if name == "title":
                c.text(text + arrow, hx, y + 24 * u, size, TEXT if chosen else QUIET)
            else:
                c.text(text + arrow, hx + hw - 12 * u, y + 24 * u, size, TEXT if chosen else QUIET, "right")
            self._heads[name] = (hx - 10 * u, y + 8 * u, hw, 44 * u)
        lx = strip_x + c.text("Common", strip_x, y + 24 * u, 11.5 * u, QUIET) + 14 * u          # what the colours mean
        c.boxes(lx + np.arange(len(SCALE)) * 16 * u, y + 25 * u, 10 * u, 10 * u, np.array(SCALE))
        lx += len(SCALE) * 16 * u + 8 * u
        lx += c.text("Rare", lx, y + 24 * u, 11.5 * u, QUIET) + 30 * u
        c.text("Top to bottom: " + ", ".join(NAMES[n] for n in LANES), lx, y + 24 * u, 11.5 * u, FAINT, width=x + w - lx, squeeze=0.7)
        c.boxes(x, y + head - 1.5 * u, w, 1.5 * u, RULE)
        if limit > 0:
            size = max(30 * u, (h - head) * (h - head) / (limit + h - head))
            c.boxes(x + w + 6 * u, y + head + (h - head - size) * self.scroll / limit, 5 * u, size, FAINT)

    def _song(self, c, e, x, y, w, columns, strip_x, strip_w, over, picked):
        u = c.u
        if over or picked:
            c.boxes(x, y + 2 * u, w, self.row - 4 * u, PICKED if picked else PANEL)
        loved, near = e.folder.name in self.favourites, over and self._on_star()
        c.lines(STAR * 11 * u + np.array([x + 28 * u, y + self.row / 2] * 2, np.float32), 2 * u, GOLD if loved else TEXT if near else FAINT, 1.0 if loved or near else 0.7, 0.8 if loved else 0.0)
        tx, tw = columns["title"]
        if self.doomed == e.folder.name:
            c.text("Press Delete again to remove", tx, y + 27 * u, 15 * u, ALARM, width=tw)
            c.text("Your .mp3 stays where it is", tx, y + 56 * u, 11.5 * u, QUIET, width=tw)
        else:
            c.text(e.title, tx, y + (25 if e.artist else 38) * u, 18 * u, TEXT, width=tw)
            if e.artist:
                c.text(e.artist, tx, y + 57 * u, 12 * u, QUIET, width=tw)
        for name, value in (("length", clock(e.seconds)), ("tempo", f"{e.tempo:.0f}"), ("busy", f"{e.busy:.0f}"), ("added", ago(e.added))):
            hx, hw = columns[name]
            c.text(value, hx + hw - 12 * u, y + 40 * u, 15 * u, TEXT if name == self.sort else QUIET, "right")
        self.glance(c, e, strip_x, y + 14 * u, strip_w, self.row - 28 * u)
        c.boxes(x, y + self.row - 1, w, 1, RULE, 0.7)

    def draw_search(self, c, x, y, w, h):
        """The search. It needs no click: whatever is typed goes here."""
        u, middle = c.u, y + h / 2
        if w < 90 * u:                                         # no room in a very narrow window; typing still works
            return
        c.boxes(x, y, w, h, HOVER if self.search else PANEL)
        turn, r = np.linspace(0, 2 * np.pi, 17), 7 * u
        ring = np.stack([x + 22 * u + r * np.sin(turn), middle - 2 * u - r * np.cos(turn)], 1)
        c.lines([*np.concatenate([ring[:-1], ring[1:]], 1), (x + 27 * u, middle + 3 * u, x + 33 * u, middle + 9 * u)], 1.8 * u, TEXT if self.search else QUIET)
        left, room, size = x + 46 * u, w - 90 * u, 15 * u
        wide = c.text(self.search, left, middle - size / 2, size, TEXT, width=room, squeeze=0.6)
        if not self.search:
            c.text("Type to find a song", left + 10 * u, middle - size / 2, size, FAINT, width=room, squeeze=0.6)
        if time.monotonic() % 1 < 0.55:
            c.boxes(left + wide + 3 * u, middle - 11 * u, 2 * u, 22 * u, TEXT)
        self._clear = (x + w - 44 * u, y, 44 * u, h)
        if self.search:
            cx, r = x + w - 22 * u, 6 * u
            c.lines([(cx - r, middle - r, cx + r, middle + r), (cx + r, middle - r, cx - r, middle + r)], 1.8 * u, QUIET)

    @staticmethod
    def glance(c, e, x, y, w, h):
        """The whole song in one strip: a lane per instrument, a mark per note, brighter when louder."""
        lane = h / len(LANES)
        loud = np.asarray(e.song["loudness"], np.float32)
        if len(loud) > 1:                                      # the shape of the loudness behind the lanes
            count = max(2, min(len(loud), int(w / (3 * c.u))))
            level = np.interp(np.linspace(0, len(loud) - 1, count), np.arange(len(loud)), loud)
            tall = (0.12 + 0.88 * level) * h
            c.boxes(x + np.arange(count) * w / count, y + h - tall, w / count + 0.5, tall, (24, 31, 43), 0.75)
        colours = e.palette.colours
        for k, name in enumerate(LANES):
            middle = y + (k + 0.5) * lane
            if name not in e.ticks:
                continue
            c.boxes(x, middle - 0.5, w, 1, colours[name], 0.16)
            marks = e.ticks[name]
            room = int(w / (2 * c.u))
            if len(marks) > room:                              # a very long song: how busy it is there, or it would be one solid bar
                busy = np.bincount(np.clip(marks[:, 0] / e.seconds * room, 0, room - 1).astype(int), marks[:, 1] + 0.2, room)
                c.boxes(x + np.arange(room) * w / room, middle - lane * 0.36, w / room * 0.8, lane * 0.72, colours[name], busy / busy.max())
            elif len(marks):
                c.boxes(x + marks[:, 0] / e.seconds * w, middle - lane * 0.36, max(1.5, 1.6 * c.u), lane * 0.72, colours[name], 0.35 + 0.65 * marks[:, 1])

    def _job(self, c, job, x, y, w, columns, strip_x, strip_w):
        u = c.u
        tx, _ = columns["title"]
        bad = job.state == "failed"
        c.text(job.path.stem, tx, y + 25 * u, 18 * u, TEXT if job.state == "running" else QUIET, width=strip_x - tx - 30 * u)
        c.text(job.text, tx, y + 57 * u, 12 * u, ALARM if bad else QUIET, width=strip_x - tx - 30 * u)
        if not bad:
            c.boxes(strip_x, y + 45 * u, strip_w - 50 * u, 6 * u, RULE)
            c.boxes(strip_x, y + 45 * u, (strip_w - 50 * u) * job.share, 6 * u, TEXT)
        cx, cy, r = x + w - 34 * u, y + 48 * u, 7 * u
        near = abs(self.mouse[0] - cx) < 16 * u and abs(self.mouse[1] - cy) < 16 * u
        c.lines([(cx - r, cy - r, cx + r, cy + r), (cx + r, cy - r, cx - r, cy + r)], 1.8 * u, WHITE if near else FAINT)
        self._crosses.append((job, (cx, cy, 16 * u)))
        c.boxes(x, y + self.row - 1, w, 1, RULE, 0.7)
