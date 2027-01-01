"""A game on several PCs: who is there, what they chose, the song on its way to them, and when it all begins.

The host decides the songs, the mode and the lanes. Every PC plays the whole game for its own players (see shared.py for
what goes to and fro during a song), so a slow connection never makes a catch late. The song is sent split into its
instruments, as the host has it, and waits in the folder "online", apart from the guest's own songs.
"""
import copy
import hashlib
import json
import math
import pathlib
import queue
import re
import secrets
import shutil
import threading

from common import net, profile, voice

from . import VERSION, paths, wire
from .analyse import FORMAT, ORDER
from .chart import LANES
from .characters import CHARACTERS
from .scores import SLOTS
from .shelf import Entry
from .wire import Refused, clock

PEOPLE, PCS = 8, 12                              # players on one PC, and PCs, at most
LARGEST = 150_000_000                            # bytes of one instrument
KEPT = 12                                        # songs of others that stay for the next time
MODES = ("Band", "Boss")
LEAD = 1.4                                       # seconds from "everybody is ready" to the first moment of a song


def folder():
    return paths.BASE / "online"


# ------------------------------------------------------------------------------------ what others send is checked
def _name(text, most=12):
    return "".join(c for c in str(text) if c.isprintable())[:most].strip()


def _whole(value, low, high):
    value = int(value)
    if not low <= value <= high:
        raise ValueError(value)
    return value


def seat_of(seat):
    """What the others have to know about a player."""
    return {"name": seat.name, "character": seat.character, "level": seat.level, "keyboard": bool(seat.keyboard), "pad": bool(seat.pad), "bundle": list(seat.bundle), "card": seat.card}


def clean_seat(raw):
    return {"name": _name(raw["name"]), "character": _whole(raw["character"], 0, len(CHARACTERS) - 1), "level": _whole(raw["level"], 1, 4),
            "keyboard": raw["keyboard"] is True, "pad": raw["pad"] is True, "bundle": [t for t in ORDER if t in raw["bundle"]], "card": profile.clean(raw.get("card"))}


_NUMBERS = {"level", "score", "raw", "caught", "passed", "cleared", "largest", "joined", "lost", "empty", "chain", "uses", "doubled", "flags", "left"}
_COUNTS = {"from", "took", "gained"}


def _number(value, most=1e12):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or abs(value) > most:
        raise ValueError(value)
    return value


def clean_player(raw):
    """The result of a player on another PC, as history.record writes it. Raises ValueError, KeyError or TypeError if it is
    not one: a broken line would stay in the history for ever."""
    player = {"name": _name(raw["name"]), "named": raw["named"] is True, "character": raw["character"], "input": raw["input"], "colours": [t for t in ORDER if t in raw["colours"]]}
    card = profile.clean({"id": raw.get("id"), "elo": raw.get("elo")})
    player["id"], player["elo"] = card["id"], card["elo"]
    if player["character"] not in [c.name for c in CHARACTERS] or player["input"] not in ("mouse", "keyboard", "gamepad") or not player["name"]:
        raise ValueError("player")
    for name in _NUMBERS:
        player[name] = int(_number(raw[name]))
    _whole(player["level"], 1, 4)
    for name in _COUNTS:
        player[name] = {_name(k, 30): int(_number(v)) for k, v in list(raw[name].items())[:40]}
    player["tones"] = {t: [int(_number(n)) for n in raw["tones"][t][:2]] for t in raw["tones"] if t in (*ORDER, "white", "stone", "grey")}
    player["badges"] = [_name(b, 40) for b in raw["badges"][:40]]
    player["parts"] = [int(_number(v)) for v in raw["parts"]]
    if len(player["parts"]) != SLOTS or any(len(pair) != 2 for pair in player["tones"].values()):
        raise ValueError("parts")
    numbers = {}
    for name, value in list(raw["stats"].items())[:60]:
        if isinstance(value, list):
            numbers[_name(name, 20)] = [[_number(n) for n in v[:4]] if isinstance(v, list) else _number(v) for v in value[:40]]
        elif isinstance(value, dict):
            numbers[_name(name, 20)] = {_name(k, 30): _number(v) for k, v in list(value.items())[:40]}
        else:
            numbers[_name(name, 20)] = _number(value)
    player["stats"] = numbers
    return player


# ------------------------------------------------------------------------------------ songs
def packed(entry, known={}):
    """What a song consists of: (what the others get to know, the files to send)."""
    place = entry.folder
    files = [(name, place / entry.song["tracks"][name]["file"]) for name in ORDER if name in entry.song["tracks"]]
    stamp = str(place), tuple((f.stat().st_size, f.stat().st_mtime_ns) for _, f in files)
    if stamp not in known:
        known[stamp] = [{"track": name, "size": f.stat().st_size, "sum": hashlib.sha256(f.read_bytes()).hexdigest()} for name, f in files]
    return {"folder": place.name, "song": entry.song, "files": known[stamp]}, [f for _, f in files]


def pieces(files):
    """The files as pieces to send, each with the number of its file in front."""
    for number, file in enumerate(files):
        with open(file, "rb") as data:
            while piece := data.read(wire.PIECE):
                yield bytes([number]) + piece


class Arriving:
    """A song that comes from the host. It may be here already, from an earlier game or because the guest has it too."""

    def __init__(self, about, shelf):
        song = about["song"]
        name = re.sub(r"[^\w -]", "", str(about["folder"]))[:80].strip()
        self.files = [{"track": f["track"], "size": _whole(f["size"], 1, LARGEST), "sum": str(f["sum"])} for f in about["files"]]
        tracks = [f["track"] for f in self.files]
        if not name or song.get("format") != FORMAT or len(set(tracks)) != len(tracks) or not tracks or not set(tracks) <= set(ORDER) or set(song["tracks"]) != set(tracks):
            raise ValueError("song")
        self.place, self.error = folder() / name, ""
        song = {**song, "title": _name(song["title"], 200), "artist": _name(song["artist"], 200), "file": _name(song["file"], 200)}
        for track in tracks:                                 # the host does not decide what files are called here
            song["tracks"][track] = {**song["tracks"][track], "file": track + ".ogg"}
        self.entry = Entry(self.place, song)
        self.size, self.got = sum(f["size"] for f in self.files), 0
        own = shelf.entries.get(name)
        self.out, self.number, self.sum, self.count = None, 0, None, 0
        for home, there in ((own.folder, own.song) if own else (None, None), (self.place, song)):
            if home and all(track in there["tracks"] and self._same(home / there["tracks"][track]["file"], f) for track, f in zip(tracks, self.files)):
                self.entry.folder, self.entry.song = home, {**song, "tracks": {t: {**song["tracks"][t], "file": there["tracks"][t]["file"]} for t in tracks}}
                self.got = self.size
                return
        self.half = folder() / f".{secrets.token_hex(4)}"
        self.half.mkdir(parents=True)

    @staticmethod
    def _same(file, about):
        try:
            return file.stat().st_size == about["size"] and hashlib.sha256(file.read_bytes()).hexdigest() == about["sum"]
        except OSError:
            return False

    @property
    def here(self):
        return self.got >= self.size and not self.error

    @property
    def share(self):
        return self.got / max(1, self.size)

    def take(self, piece):
        """The next piece. The files come one after the other."""
        if self.here or self.error:
            return
        about = self.files[self.number]
        if piece[0] != self.number or self.count + len(piece) - 1 > about["size"]:
            return self.fail("The song did not arrive in one piece")
        try:
            if self.out is None:
                self.out, self.sum = open(self.half / (about["track"] + ".ogg"), "wb"), hashlib.sha256()
            self.out.write(piece[1:])
            self.sum.update(piece[1:])
            self.count += len(piece) - 1
            if self.count == about["size"]:
                self.out.close()
                if self.sum.hexdigest() != about["sum"]:
                    return self.fail("The song did not arrive in one piece")
                self.out, self.count, self.number = None, 0, self.number + 1
                if self.number == len(self.files):
                    shutil.rmtree(self.place, ignore_errors=True)
                    paths.move(self.half, self.place)
                    tidy(self.place)
            self.got += len(piece) - 1
        except OSError as problem:
            self.fail(f"The song could not be saved: {problem}")

    def fail(self, why):
        self.error = why
        self.drop()

    def drop(self):
        if self.out:
            self.out.close()
            self.out = None
        if not self.here:
            shutil.rmtree(self.half, ignore_errors=True)


def tidy(keep=None):
    """Only the last few songs of others stay, and nothing that is half finished."""
    try:
        found = sorted((p for p in folder().iterdir() if p.is_dir()), key=lambda p: -p.stat().st_mtime)
    except OSError:
        return
    whole = [p for p in found if not p.name.startswith(".")]
    for p in [p for p in found if p.name.startswith(".") and keep is None] + [p for p in whole[KEPT:] if p != keep]:
        shutil.rmtree(p, ignore_errors=True)


# ------------------------------------------------------------------------------------ the session
class PC:
    """One PC in the game."""

    def __init__(self, number, link=None, name=""):
        self.number, self.link, self.name = number, link, name                    # name: of who is signed in there, until somebody takes a seat
        self.seats, self.ready, self.share, self.loaded, self.result, self.asked = [], False, 0.0, False, None, False
        self.talk = voice.Limit()

    @property
    def called(self):
        names = [s["name"] for s in self.seats if s["name"]]
        return " + ".join(names) if names else self.name if self.name else "The host" if self.number == 0 else f"PC {self.number + 1}"


def own_name(app):
    return app.owner.name if app.owner else ""


class Session:
    """What host and guest have in common. The game's screens look at `pcs`, and at `song`, the one that was chosen."""
    host, message = False, ""

    def __init__(self, app):
        self.app, self.inbox, self.me = app, queue.Queue(), 0
        self.pcs, self.song, self.play, self.closed = {}, None, None, False      # play: the shared.Shared of the song that is being played
        self.ready, self._told = False, None
        self.paused_by = None                                # the number of the PC that paused the song
        self.talk = None                                     # the voice chat, see common/voice.py

    # what the screens ask
    @property
    def others(self):
        return [pc for n, pc in sorted(self.pcs.items()) if n != self.me]

    def now(self):
        """The host's clock."""
        return clock()

    def tick(self):
        for _ in range(4000):
            try:
                link, message = self.inbox.get_nowait()
            except queue.Empty:
                break
            try:
                self.receive(link, message)
            except (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError) as problem:       # not what this version sends
                self.wrong(link, problem)
            if self.closed:
                return
        if bool(self.others) != bool(self.talk):             # the microphone is only open while somebody is there
            self.quiet() if self.talk else self.speak()
        self.look_after()

    def speak(self):
        self.talk = voice.Voice(self.said)

    def quiet(self):
        if self.talk:
            self.talk.close()
            self.talk = None

    def heard(self, number, text):
        if self.talk:
            self.talk.hear(number, text)

    def talking(self):
        """The names of those who talk right now."""
        found = self.talk.talking() if self.talk else ()
        return [pc.called for n, pc in sorted(self.pcs.items()) if (voice.ME if n == self.me else n) in found]

    def wrong(self, link, problem):
        """A message that makes no sense is left out."""

    def finished(self):
        self.play = None


class Host(Session):
    host = True

    def __init__(self, app):
        super().__init__(app)
        self.pcs = {0: PC(0, name=own_name(app))}
        self.files, self.about, self.starting = [], None, False
        self.router, self.public, self.internet = None, None, ""                  # public: (address, port). internet: what happened when the way in was opened
        self.opening = False
        self.door = wire.Door(self.inbox, lambda port: net.about("claudiosurf", VERSION, self.pcs[0].called, sum(max(1, len(p.seats)) for p in self.pcs.values()), port=port))
        self.open_internet()

    @property
    def addresses(self):
        """What the others type: [(from where, address)], the one for the internet first if there is one."""
        found = [("From the internet", net.shown(*self.public))] if self.public else []
        return found + [("In your network", net.shown(a, self.door.port)) for a in wire.own_addresses()[:1]]

    def open_internet(self):
        """Asks the router to let others in. It takes some seconds."""
        if self.opening or self.public:
            return
        self.opening, self.internet, self.router = True, "Asking your router...", wire.Router(self.door.port)

        def ask():
            try:
                self.public = self.router.open()
                self.internet = "Your router lets them in until you stop hosting"
            except Refused as problem:
                self.internet = str(problem)
            self.opening = False
            if self.closed:
                self.router.close()
        threading.Thread(target=ask, daemon=True).start()

    # ------------------------------------------------------------------ messages
    def tell(self, message, but=None):
        for n, pc in self.pcs.items():
            if pc.link and n != but:
                pc.link.send(message)

    def said(self, text, number=0):
        """Somebody's words go to all the others. Comes from the thread of the voice chat too."""
        for pc in list(self.pcs.values()):
            if pc.link and pc.number != number:
                pc.link.send({"t": "voice", "pc": number, "v": text}, True)

    def receive(self, link, message):
        pc = next((p for p in self.pcs.values() if p.link is link), None)
        if message is None:
            return self.gone(pc) if pc else None
        if isinstance(message, bytes):
            return                                           # guests send no files
        kind = message.get("t")
        if kind == "hello" and pc is None:
            if message.get("version") != VERSION:
                link.send({"t": "no", "why": f"The host has version {VERSION}, this is {_name(message.get('version'), 12)}. Both need the same"})
                return link.close()
            if len(self.pcs) >= PCS:
                link.send({"t": "no", "why": "The game is full"})
                return link.close()
            number = max(self.pcs) + 1
            self.pcs[number] = PC(number, link, _name(message.get("name", ""), 12))
            link.send({"t": "welcome", "pc": number})
            self._told = None
            if self.about and not self.play and not self.starting:
                link.send({"t": "song", **self.about})
        elif pc is None:
            link.close()
        elif kind == "voice":
            if voice.fits(message["v"]) and pc.talk.ok():
                self.said(message["v"], pc.number)
                self.heard(pc.number, message["v"])
        elif kind == "seats":
            pc.seats, pc.ready = [clean_seat(s) for s in message["seats"][:PEOPLE]], message["ready"] is True
        elif kind == "want" and self.about and message["folder"] == self.about["folder"]:
            link.stream(pieces(self.files))
        elif kind == "share":
            pc.share = min(1.0, max(0.0, float(message["share"]))) if self.about and message["folder"] == self.about["folder"] else 0.0
        elif kind == "loaded":
            pc.loaded = True
        elif kind == "game" and self.play:
            self.tell({"t": "game", "pc": pc.number, "m": message["m"]}, pc.number)
            self.play.receive(pc.number, message["m"])
        elif kind == "pause" and self.play:
            self.tell({"t": "pause", "by": pc.called}, pc.number)
            self.play.pause(True, pc.called)
            self.paused_by = pc.number
        elif kind == "go" and self.play:
            self.go_on()
        elif kind == "result" and self.play:
            pc.result = [clean_player(p) for p in message["players"][:PEOPLE]]
        elif kind == "out" and self.play:                    # it left the song, but is still there
            pc.ready = False
            self.tell({"t": "gone", "pc": pc.number}, pc.number)
            self.play.gone(pc.number)
            self.not_paused(pc.number)

    def wrong(self, link, problem):
        if link and link.alive and not any(p.link is link for p in self.pcs.values()):
            link.close()

    def gone(self, pc):
        del self.pcs[pc.number]
        self.message = f"{pc.called} left"
        self.app.say(self.message)
        if self.play:
            self.tell({"t": "gone", "pc": pc.number})
            self.play.gone(pc.number)
            self.not_paused(pc.number)

    def not_paused(self, number):
        """Whoever leaves in a pause of their own does not keep the others waiting."""
        if self.paused_by == number:
            self.go_on()

    def remove(self, number):
        """The host sends somebody away."""
        pc = self.pcs.get(number)
        if pc and pc.link:
            pc.link.send({"t": "no", "why": "The host removed you from the game"})
            pc.link.close()
            self.gone(pc)

    def look_after(self):
        """What has changed goes to everybody."""
        app = self.app
        own = self.pcs[0]
        own.seats, own.ready, own.share = [seat_of(s) for s in app.crew.seats[:PEOPLE]], True, 1.0
        told = {"t": "lobby", "pcs": [{"pc": n, "name": pc.name, "seats": pc.seats, "ready": pc.ready, "share": round(pc.share, 2)} for n, pc in sorted(self.pcs.items())],
                "mode": {"versus": bool(app.versus), "style": app.style, "iron": bool(app.iron), "potato": bool(app.potato), "lanes": app.lanes, "colours": app.colours},
                "song": self.about["folder"] if self.about else None}
        if told != self._told:
            self._told = copy.deepcopy(told)
            self.tell(told)
        if self.play and self.play.at is None and self.play.loaded and all(pc.loaded for pc in self.others if pc.number in self.play.pcs):
            at = self.now() + LEAD
            self.tell({"t": "begin", "at": at})
            self.play.begin(at)
        if self.play:
            self.play.gather()

    # ------------------------------------------------------------------ the song
    def choose(self, entry):
        """The host is on the preparation screen of this song, or on none (None)."""
        self.starting = False
        for pc in self.others:
            pc.share, pc.ready = 0.0, False
            pc.link.stream(None)
        if entry is None:
            self.about, self.files, self.song = None, [], None
            self.tell({"t": "no song"})
            return
        self.about, self.files = packed(entry)
        self.song = entry
        self.tell({"t": "song", **self.about})

    def missing(self):
        """Who is not ready yet, as a text, or "" if the song can start."""
        waiting = [pc.called for pc in self.others if not (pc.ready and pc.seats and pc.share >= 1)]
        return " and ".join(waiting)

    def start(self):
        """Everybody is ready. Returns what shared.Shared needs, and what the others get too."""
        start = {"t": "start", "seed": secrets.randbits(48), "id": secrets.token_hex(8), "pace": 0,
                 "players": [[n, clean_seat(seat)] for n, pc in sorted(self.pcs.items()) for seat in pc.seats]}
        seed = self.app.settings.get("seed")
        if seed is not None:
            start["seed"] = seed
        for pc in self.pcs.values():
            pc.loaded, pc.result = False, None
        self.starting = True
        self.tell(start)
        return start

    def go_on(self):
        self.paused_by = None
        at = self.now() + 0.5
        self.tell({"t": "go", "at": at})
        self.play.go_on(at)

    # what the song asks for
    def game(self, message):
        self.tell({"t": "game", "pc": 0, "m": message})

    def pause(self, on):
        if on:
            self.paused_by = 0
            self.tell({"t": "pause", "by": self.pcs[0].called})
            self.play.pause(True, "")
        else:
            self.go_on()

    def leave_song(self):
        """The host goes back to the songs in the middle of one: it ends for everybody."""
        self.tell({"t": "stop"})
        self.play, self.starting = None, False

    def close(self):
        self.closed = True
        self.quiet()
        self.door.close()
        self.tell({"t": "no", "why": "The host has ended the game"})
        for pc in self.others:
            pc.link.close()
        if self.router and not self.opening:
            self.router.close_later()


class Guest(Session):
    def __init__(self, app, address, port):
        super().__init__(app)
        self.link, self.state, self.arriving, self.mode, self.lead = None, "Connecting...", None, None, None
        self._shared, self._share = -1.0, -1.0
        self.saved = {"versus": app.versus, "style": app.style, "iron": app.iron, "potato": app.potato, "lanes": app.lanes, "colours": app.colours}

        def go():
            try:
                link = wire.connect(address, port, VERSION, self.inbox, own_name(app))
                if self.closed:
                    link.close()
                self.link = link
            except Refused as problem:
                self.inbox.put((None, {"t": "no", "why": str(problem)}))
        threading.Thread(target=go, daemon=True).start()

    def now(self):
        return clock() + (self.link.offset if self.link else 0.0)

    def send(self, message):
        if self.link:
            self.link.send(message)

    def said(self, text):
        if self.link:
            self.link.send({"t": "voice", "v": text}, True)

    def receive(self, link, message):
        if message is None:
            return self.end("The connection to the host is gone" if self.pcs else "The host did not let you in")
        if isinstance(message, bytes):
            if self.arriving:
                self.arriving.take(message)
                if self.arriving.error:
                    self.app.say(self.arriving.error)
            return
        kind, app = message["t"], self.app
        if kind == "no":
            self.end(_name(message["why"], 160))
        elif kind == "voice":
            self.heard(int(message["pc"]), message["v"])
        elif kind == "welcome":
            self.me, self.state = int(message["pc"]), ""
        elif kind == "lobby":
            pcs = {}
            for raw in message["pcs"][:PCS]:
                pc = PC(int(raw["pc"]), name=_name(raw["name"], 12))
                pc.seats, pc.ready, pc.share = [clean_seat(s) for s in raw["seats"][:PEOPLE]], raw["ready"] is True, float(raw["share"])
                pcs[pc.number] = pc
            mode = message["mode"]
            if mode["style"] not in MODES or mode["lanes"] not in LANES:
                raise ValueError("mode")
            self.pcs, before, self.mode = pcs, self.mode, mode
            app.versus, app.style, app.iron, app.potato, app.lanes = mode["versus"] is True, mode["style"], mode["iron"] is True, mode["potato"] is True, mode["lanes"]
            app.colours = _whole(mode["colours"], 1, 5)
            lead = pcs[0].seats[0] if 0 in pcs and pcs[0].seats else None
            self.lead = lead
            app.screen.host_changed(before != mode)
        elif kind == "song":
            if self.arriving:
                self.arriving.drop()
            self.arriving = None
            self.arriving = Arriving(message, app.shelf)
            self.song, self.ready, self._share = self.arriving.entry, False, -1.0
            if not self.arriving.here:
                self.send({"t": "want", "folder": message["folder"]})
            self.wanted = message["folder"]
            app.host_chose(self.song)
        elif kind == "no song":
            self.song, self.ready = None, False
            app.host_chose(None)
        elif kind == "start" and self.arriving and self.arriving.here:
            players = [[int(n), clean_seat(s)] for n, s in message["players"][:PCS * PEOPLE]]
            app.host_starts(self.arriving.entry, {"seed": message["seed"], "id": _name(message["id"], 32), "players": players})
        elif kind == "begin" and self.play:
            self.play.begin(float(message["at"]))
        elif kind == "game" and self.play:
            self.play.receive(int(message["pc"]), message["m"])
        elif kind == "gone" and self.play:
            self.play.gone(int(message["pc"]))
        elif kind == "pause" and self.play:
            self.play.pause(True, _name(message["by"], 40))
        elif kind == "go" and self.play:
            self.play.go_on(float(message["at"]))
        elif kind == "stop" and self.play:
            self.play = None
            app.host_chose(None)
            app.say("The host stopped the song")
        elif kind == "record" and self.play:
            self.play.record([clean_player(p) for p in message["players"][:PCS * PEOPLE]], [int(n) for n in message["pcs"]], _name(message["when"], 19))

    def look_after(self):
        if not self.pcs:
            return
        told = {"t": "seats", "seats": [seat_of(s) for s in self.app.crew.seats[:PEOPLE]], "ready": bool(self.ready and self.app.crew.seats)}
        if told != self._told:
            self._told = told
            self.send(told)
        if self.arriving:
            share = 1.0 if self.arriving.here else min(0.99, self.arriving.share)
            if share != self._share and (share == 1 or clock() - self._shared > 0.3):
                self._share, self._shared = share, clock()
                self.send({"t": "share", "folder": self.wanted, "share": round(share, 3)})
        if self.play:
            if self.play.loaded and self.play.waiting and not self.play.told:
                self.play.told = True
                self.send({"t": "loaded"})
            self.play.gather()

    def game(self, message):
        self.send({"t": "game", "m": message})

    def pause(self, on):
        if on:
            self.send({"t": "pause"})
            self.play.pause(True, "")
        else:
            self.send({"t": "go"})

    def leave_song(self):
        self.send({"t": "out"})
        self.play, self.ready = None, False

    def end(self, why):
        """The connection is over. A song that is being played goes on for the players here."""
        if self.closed:
            return
        self.close()
        self.message = why
        self.app.lost_host(why)

    def close(self):
        self.closed = True
        self.quiet()
        for name, value in self.saved.items():               # the mode was the host's
            setattr(self.app, name, value)
        if self.arriving:
            self.arriving.drop()
        if self.link:
            self.link.close()
