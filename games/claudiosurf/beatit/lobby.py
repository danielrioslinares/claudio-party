"""The screen for a game on several PCs: host one, find one in the same network, or join with its address. And the strip on the
preparation screen that shows who else is there."""
import re
import time

from common import net as network

from . import online, sdl, wire
from .badges import LEVELS
from .characters import CHARACTERS
from .sdl import Key
from .songlist import Button
from .vector import FAINT, QUIET, RULE, TEXT, text_width

GOLD, GOOD, BAD = (248, 212, 78), (120, 230, 150), (255, 130, 120)


def about(pc):
    """The players at a PC, one text for each."""
    return [f"{s['name'] or 'Player'}   {CHARACTERS[s['character']].name}   {LEVELS[s['level'] - 1].name}" for s in pc.seats] or ["no player yet"]


def strip(screen, x, y):
    """On the preparation screen: the players at the other PCs, and whether they are ready."""
    c, u, net = screen.c, screen.c.u, screen.net
    others, row = net.others, 0
    c.text(f"Online with {len(others)} other PC{'s' * (len(others) != 1)}" if others else "Nobody else is here yet", x, y, 11 * u, FAINT)
    for pc in others:
        state, colour = (("the host", QUIET) if pc.number == 0 else ("ready", GOOD) if pc.ready and pc.share >= 1 else (f"gets the song: {100 * pc.share:.0f}%", GOLD) if pc.share < 1 else ("not ready", QUIET))
        for n, text in enumerate(about(pc)):
            if row >= 6:
                return
            wide = c.text(text, x, y + (22 + 24 * row) * u, 13 * u, TEXT, width=0.2 * c.w, squeeze=0.7)
            if n == 0:
                c.text(state, x + wide + 16 * u, y + (22 + 24 * row) * u, 13 * u, colour)
            row += 1


class Lobby:
    typing = True

    def ready_for_options(self):
        return False                                         # the letters belong to the address

    def begin(self, app, back):
        self.app, self.back, self.mouse, self.address, self.search = app, back, (-1, -1), app.settings.get("host", ""), None
        self.places = []                                     # (button, what it does)
        if app.net is None:
            self.search = wire.Search()

    def leave(self):
        if self.search:
            self.search.close()
            self.search = None

    # ------------------------------------------------------------------ what the buttons do
    def host(self):
        self.leave()
        try:
            self.app.net = online.Host(self.app)
        except wire.Refused as problem:
            self.app.say(str(problem))
            self.search = wire.Search()

    def join(self, address, port):
        self.leave()
        self.app.net = online.Guest(self.app, address, port)

    def join_address(self):
        try:
            place = network.split(self.address)
        except ValueError:
            return self.app.say("That is not an address. It looks like 83.45.1.2")
        self.app.settings["host"] = self.address
        self.join(*place)

    def paste(self):
        self.address = self.shape(sdl.pasted())
        self.join_address()

    def copy(self, address):
        sdl.SetClipboardText(address.encode())
        self.app.say("The address is in the clipboard: send it to the others")

    @staticmethod
    def shape(text):
        return re.sub(r"[^\w.:\[\]-]", "", text)[:60]

    # ------------------------------------------------------------------ input
    def input(self, e, density):
        net = self.app.net
        if e.kind in ("move", "button"):
            self.mouse = e.x * density, e.y * density
            if e.kind == "button" and e.button == 1:
                for button, action in list(self.places):
                    if button.over(self.mouse):
                        action()
                        return
        elif e.kind == "text" and net is None:
            self.address = self.shape(self.address + e.path)
        elif e.kind == "key":
            if e.key == Key.BACKSPACE:
                self.address = self.address[:-1]
            elif e.repeat:
                return
            elif e.key == Key.ESCAPE:
                self.app.hang_up() if net and not net.host else self.back()
            elif e.key in (Key.ENTER, Key.PAD_ENTER):
                if net is None:
                    self.join_address() if self.address else self.host()
                elif net.host:
                    self.back()

    # ------------------------------------------------------------------ drawing
    def button(self, text, action, x, y, primary=False):
        button = Button(text, action, primary)
        wide = button.draw(self.c, x, y, self.mouse)
        self.places.append((button, action))
        return wide

    def paint(self, c):
        u, net = c.u, self.app.net
        self.places = []
        left, right = 60 * u, c.w - 60 * u
        c.text("Play online", left, 52 * u, 58 * u, TEXT, glow=0.8, weight=0.8)
        self.button("Back" if net is None or net.host else "Leave the game", self.back if net is None or net.host else self.app.hang_up, right - text_width("Back" if net is None or net.host else "Leave the game", 15 * u) - 44 * u, 58 * u)
        c.boxes(left, 158 * u, right - left, 1, RULE)
        if self.app.message:
            c.text(self.app.message, left, c.h - 60 * u, 18 * u, GOLD, width=right - left)
        if net is None:
            self._alone(c, u, left, right)
        elif net.host:
            self._host(c, u, net, left, right)
        else:
            self._guest(c, u, net, left)

    def _alone(self, c, u, left, right):
        middle = c.w / 2 + 20 * u
        c.text("Host a game", left, 196 * u, 26 * u, TEXT, glow=0.3)
        for n, line in enumerate(("You choose the songs and the mode, and your PC sends the songs to the others.", "They join from your network, or from the internet with your address.",
                                  "Everybody plays with their own mice, keyboards and gamepads, as many as they like.", "All need the same version of the game.")):
            c.text(line, left, (244 + 26 * n) * u, 14 * u, QUIET, width=middle - left - 60 * u, squeeze=0.7)
        self.button("Host a game", self.host, left, 366 * u, True)
        c.text("Join a game", middle, 196 * u, 26 * u, TEXT, glow=0.3)
        c.text("Type the address of the host", middle, 244 * u, 14 * u, QUIET)
        c.boxes(middle, 268 * u, 330 * u, 46 * u, (17, 23, 32))
        c.text((self.address + ("_" if time.monotonic() % 1 < 0.6 else "")) or " ", middle + 16 * u, 282 * u, 19 * u, TEXT, width=300 * u, squeeze=0.5)
        x = middle + 346 * u
        x += self.button("Join", self.join_address, x, 268 * u, bool(self.address)) + 12 * u
        self.button("Paste", self.paste, x, 268 * u)
        c.text("In your network", middle, 352 * u, 14 * u, QUIET)
        c.boxes(middle, 376 * u, right - middle, 1, RULE)
        games = sorted(self.search.found.items()) if self.search else []
        for n, ((address, port), game) in enumerate(games[:8]):
            y = (392 + 58 * n) * u
            same = game.get("version") == online.VERSION
            c.text(online._name(game.get("name"), 30) or address, middle, y + 6 * u, 18 * u, TEXT, width=0.45 * (right - middle), squeeze=0.7)
            c.text(f"{address}    {int(game.get('players') or 0)} players" if same else f"has version {online._name(game.get('version'), 12)}, this is {online.VERSION}", middle, y + 32 * u, 12 * u, QUIET if same else BAD)
            if same:
                go = lambda a=address, p=port: self.join(a, p)
                self.button("Join", go, right - 110 * u, y)
        if not games:
            c.text("Looking for games" + "." * (1 + int(time.monotonic() * 2) % 3), middle, 398 * u, 16 * u, FAINT)

    def _host(self, c, u, net, left, right):
        middle = c.w / 2 + 20 * u
        c.text("You are the host", left, 196 * u, 26 * u, TEXT, glow=0.3)
        y = 250 * u
        for where, address in net.addresses:
            c.text(where, left, y, 14 * u, QUIET)
            wide = c.text(address, left, y + 24 * u, 32 * u, GOLD, glow=0.4)
            self.button("Copy", lambda address=address: self.copy(address), left + wide + 40 * u, y + 16 * u)
            y += 92 * u
        c.text("In the same network, the others see your game in their list, without typing anything.", left, y, 14 * u, QUIET, width=middle - left - 60 * u, squeeze=0.7)
        y += 40 * u
        if net.public is None:
            c.text(net.internet, left, y, 14 * u, GOLD, width=middle - left - 60 * u, squeeze=0.6)
            if not net.opening:
                for n, line in enumerate((f"Instead: open TCP port {net.door.port} to this PC in the router's settings by hand, once for all games.",
                                          "Friends then type your public address (search for \"what is my IP\").",
                                          "Or put all PCs in one virtual network, for example with Tailscale or Radmin VPN.")):
                    c.text(line, left, y + (28 + 24 * n) * u, 14 * u, QUIET, width=middle - left - 60 * u, squeeze=0.6)
                self.button("Ask the router again", net.open_internet, left, y + 116 * u)
        else:
            c.text(net.internet, left, y, 14 * u, GOOD, width=middle - left - 60 * u, squeeze=0.7)
        wide = self.button("Choose a song", self.back, left, c.h - 150 * u, True)
        self.button("Stop hosting", self.app.hang_up, left + wide + 14 * u, c.h - 150 * u)
        self._people(c, u, net, middle, right, True)

    def _guest(self, c, u, net, left):
        if net.state or not net.pcs:
            c.text(net.state or "Connecting...", left, 210 * u, 26 * u, TEXT, glow=0.3)
            return
        c.text("You are in", left, 196 * u, 26 * u, GOOD, glow=0.3)
        c.text("The host chooses the next song. It comes to this PC by itself.", left, 244 * u, 16 * u, QUIET)
        self._people(c, u, net, c.w / 2 + 20 * u, c.w - 60 * u, False)

    def _people(self, c, u, net, x, right, may):
        c.text("Who is there", x, 196 * u, 26 * u, TEXT, glow=0.3)
        y = 250 * u
        for number, pc in sorted(net.pcs.items()):
            title = pc.called + (" (you)" if number == net.me else " (host)" if number == 0 else "")
            c.text(title, x, y, 18 * u, TEXT, width=0.5 * (right - x), squeeze=0.7)
            link = pc.link if may else net.link if number == 0 and not may else None
            if link and link.delay is not None:
                c.text(f"{1000 * link.delay:.0f} ms", x + 0.62 * (right - x), y + 2 * u, 14 * u, GOOD if link.delay < 0.08 else GOLD if link.delay < 0.25 else BAD, "right")
            if may and pc.link:
                self.button("Remove", lambda n=number: net.remove(n), right - 120 * u, y - 8 * u)
            c.text("    ".join(about(pc)), x, y + 28 * u, 13 * u, QUIET, width=right - x, squeeze=0.6)
            y += 66 * u
