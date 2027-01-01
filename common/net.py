"""What the games need from the network. Only the standard library here, so a server without a window can use it too.

All games connect in the same way. The host opens PORT (TCP, and UDP too for ClaudioWars). Friends type the address of the
host, and nothing else: no code, no port. Whoever asks a host "ClaudioParty?" gets to know which game is open there, over
TCP at PORT, or over UDP at SEARCH in the same network. So the launcher finds out by itself which game to start.

Beacon  answers the PCs in the same network that look for a game. Finder: looks for them.
ask     asks one address which game is open there. about(): what a host answers.
wish    what the launcher wants a game to do at once: host, or join a friend.
Router  asks the router at home to let friends in from the internet (UPnP), and takes that back at the end.
Lines   a connection that carries one JSON message per line.
"""
import html
import http.client
import ipaddress
import json
import os
import re
import secrets
import select
import socket
import threading
import time
import urllib.parse
import urllib.request

PORT, SEARCH = 47800, 47801                      # the same for all games. ClaudioWars has them too, in src/net.gd
QUESTION = b"ClaudioParty?"
GROUP = "239.255.77.55"                          # multicast address where hosts listen
SSDP = ("239.255.255.250", 1900)                 # where routers listen
REFRESH = 15                                     # seconds until it looks again at the networks of this PC: a Wi-Fi may appear later
FRESH = 6                                        # seconds that an answer counts
clock = time.monotonic


# ------------------------------------------------------------------------------------ addresses
def addresses():
    """The addresses of this PC in its networks (cable, Wi-Fi, VPN...), the one that leads to the internet first."""
    found = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))      # sends nothing: it only asks the system which way it would go
            found.append(probe.getsockname()[0])
    except OSError:
        pass
    try:
        found += [a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    return [a for a in dict.fromkeys(found) if not a.startswith("127.")]


def address():
    """The address that friends in the same network type."""
    return (addresses() or ["127.0.0.1"])[0]


def is_public(ip):
    """Can the internet reach this address? Not if it belongs to a home network, or if the provider shares it (CG-NAT)."""
    try:
        return ipaddress.ip_address(ip).is_global
    except ValueError:
        return False


def split(text):
    """(host, port) from what somebody typed or pasted: "83.45.1.2", "83.45.1.2:47801", "name.org", "[2001:db8::1]:47800".
    Raises ValueError if it is no address."""
    text = text.strip()
    if text.startswith("["):
        host, _, port = text[1:].partition("]")
        port = port.lstrip(":")
    elif text.count(":") == 1:
        host, port = text.split(":")
    else:
        host, port = text, ""
    port = int(port) if port else PORT
    if not re.fullmatch(r"[\w.:%-]{1,80}", host) or not 1 <= port <= 65535:
        raise ValueError("no address")
    return host, port


def shown(host, port=PORT):
    """The address as friends type it. The port only if it is not the usual one."""
    return host if port == PORT else ("[%s]:%d" if ":" in host else "%s:%d") % (host, port)


def wish():
    """What the launcher wants: ("host", None), ("join", (host, port)), or (None, None)."""
    text = os.environ.pop("CLAUDIO_GO", "")                  # only once: afterwards the player decides
    if text == "host":
        return "host", None
    try:
        return ("join", split(text[5:])) if text.startswith("join ") else (None, None)
    except ValueError:
        return None, None


def listening(port=PORT):
    """A socket that waits for friends at `port`, or at one of the next ones if a program on this PC already has it.
    With the new kind of addresses (IPv6) too, where the PC has them."""
    for number in range(port, port + 5):
        for six in (True, False) if socket.has_dualstack_ipv6() else (False,):
            try:
                return socket.create_server(("", number), family=socket.AF_INET6 if six else socket.AF_INET, backlog=64, dualstack_ipv6=six)
            except OSError as problem:
                last = problem
    raise last


# ------------------------------------------------------------------------------------ which game is open there?
def about(game, version, name, players, most=0, port=PORT, **more):
    """What a host answers. name: of the host or the room. most: how many fit in, 0 if it does not matter."""
    return dict(more, game=game, version=str(version), name=str(name), players=players, most=most, port=port)


def clean(answer):
    """The answer of a host, checked. Raises ValueError, KeyError or TypeError if it is none."""
    text = lambda key, most: "".join(c for c in str(answer[key]) if c.isprintable())[:most]
    if not re.fullmatch(r"[a-z]{3,20}", answer["game"]) or not 1 <= int(answer["port"]) <= 65535:
        raise ValueError("answer")
    return dict(answer, game=answer["game"], version=text("version", 12), name=text("name", 30), players=int(answer["players"]),
                most=int(answer["most"]), port=int(answer["port"]))


def ask(host, port=PORT, timeout=6):
    """Which game is open at this address. Raises OSError if nobody answers, ValueError if it is something else."""
    with socket.create_connection((host, port), timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall(QUESTION + b"\n")
        data = b""
        while not data.endswith(b"\n") and len(data) < 4000:
            piece = sock.recv(4000)
            if not piece:
                break
            data += piece
    try:
        return dict(clean(json.loads(data.decode("utf-8"))), port=port)          # the port outside may be another one
    except (KeyError, TypeError, AttributeError, RecursionError):
        raise ValueError("answer")


class Beacon:
    """Runs next to a host and answers whoever in the same network asks if there is a game here."""

    def __init__(self, describe, port=SEARCH):
        """describe(): what the others get to know, see about()."""
        self.describe, self.on, self.id = describe, True, secrets.token_hex(6)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.sock.bind(("", port))
        except OSError:                          # another host on this PC: that one answers
            self.sock.close()
            return
        self.sock.settimeout(0.5)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        joined, looked = set(), -99.0
        with self.sock:
            while self.on:
                if clock() - looked > REFRESH:
                    looked = clock()
                    for a in set(addresses()) - joined:
                        try:
                            self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(GROUP) + socket.inet_aton(a))
                            joined.add(a)
                        except OSError:
                            pass
                try:
                    data, who = self.sock.recvfrom(200)
                    if data == QUESTION:
                        self.sock.sendto(json.dumps(dict(self.describe(), id=self.id)).encode("utf-8"), who)
                except OSError:                  # nobody asked, or somebody who is gone again
                    continue

    def stop(self):
        self.on = False


class Finder:
    """Keeps asking for games through every network of this PC, in three ways: everybody (broadcast), whoever listens
    for games (multicast), and this same PC. `search_harder()` also asks each neighbour one by one, for networks that
    block the other two."""

    def __init__(self, game=None, port=SEARCH, addresses=None):
        """game: only this one. addresses: only through these networks."""
        self.game, self.port, self.addresses, self.on = game, port, addresses, True
        self.seen = {}                           # which game -> (address of the host, when, its answer)
        self.queue, self.harder = [], False
        threading.Thread(target=self._run, daemon=True).start()

    def found(self):
        """[(address of the host, its answer, see about())], sorted by name."""
        now = clock()
        return sorted(((host, game) for host, when, game in list(self.seen.values()) if now - when < FRESH), key=lambda g: (g[1]["name"], g[0]))

    def search_harder(self):
        self.harder = True

    def stop(self):
        self.on = False

    def _open(self):
        """One socket for each network: otherwise the question may leave through the wrong one."""
        socks = {}
        for a in ["127.0.0.1"] + (addresses() if self.addresses is None else self.addresses):
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                s.bind((a, 0))
                s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(a))
                s.setblocking(False)
                socks[a] = s
            except OSError:
                s.close()
        return socks

    def _ask(self, s, to):
        try:
            s.sendto(QUESTION, (to, self.port))
        except OSError:
            pass

    def _run(self):
        socks, opened, asked = {}, -99.0, -99.0
        while self.on:
            now = clock()
            if now - opened > REFRESH:
                opened = now
                for s in socks.values():
                    s.close()
                socks, self.queue = self._open(), []
            if now - asked > 1:
                asked = now
                for a, s in socks.items():
                    for to in ("127.0.0.1",) if a == "127.0.0.1" else ("255.255.255.255", a.rpartition(".")[0] + ".255", GROUP):
                        self._ask(s, to)
            if self.harder:
                self.harder, opened = False, now             # keep these sockets until it ends
                self.queue = [(s, a.rpartition(".")[0] + ".%d" % i) for i in range(1, 255) for a, s in socks.items()
                              if a != "127.0.0.1" and ipaddress.ip_address(a).is_private]
            for s, to in self.queue[:8]:                     # gently
                self._ask(s, to)
            del self.queue[:8]
            if not socks:
                time.sleep(0.5)
                continue
            for s in select.select(list(socks.values()), [], [], 0.04 if self.queue else 0.3)[0]:
                try:
                    data, (host, _) = s.recvfrom(4000)
                    answer = json.loads(data.decode("utf-8"))
                    game = clean(answer)
                    which = str(answer.get("id") or (host, answer["port"]))[:60]
                    if self.game and game["game"] != self.game:
                        continue
                except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
                    continue
                old = self.seen.get(which)                   # one game may answer from several addresses: stay with one
                if old and clock() - old[1] < 4 and not old[0].startswith("127."):
                    host = old[0]
                if old or len(self.seen) < 200:
                    self.seen = {**self.seen, which: (host, clock(), game)}
        for s in socks.values():
            s.close()


# ------------------------------------------------------------------------------------ the way in from the internet
class Shut(Exception):
    """Nobody can come in. reason: "shared" if the provider shares one address between several homes, else "no"."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class Router:
    """open() asks the router and waits, start() does the same in the background. state: "idle", "asking", "open" (then
    `address` is what friends type), "shared" or "no", see Shut."""
    KINDS = ("WANIPConnection", "WANPPPConnection")
    TROUBLE = (OSError, ValueError, http.client.HTTPException)

    def __init__(self, port=PORT, ssdp=SSDP):
        self.port, self.name, self.ssdp = port, "Claudio Party", ssdp                      # name: how the router lists it
        self.state, self.ip, self.outside, self.control, self.thread = "idle", "", port, None, None

    @property
    def address(self):
        return shown(self.ip, self.outside) if self.state == "open" else ""

    def start(self):
        def run():
            try:
                self.open()
            except Shut:
                pass
        self.state = "asking"
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def open(self):
        """Returns the public address and the port outside, which may be another one. Takes some seconds. Raises Shut."""
        self.state, reason = "asking", "no"
        for control in self._routers():
            try:
                self.control = control
                ip = re.search(r"<NewExternalIPAddress>\s*([\d.]+)\s*<", self._order("GetExternalIPAddress"))
                if not ip:
                    continue
                if not is_public(ip.group(1)):
                    reason = "shared"
                    continue
                for outside in range(self.port, self.port + 5):          # another PC at home may be using the first ones
                    if self._map(outside):
                        self.ip, self.outside, self.state = ip.group(1), outside, "open"
                        return self.ip, self.outside
            except self.TROUBLE:
                continue
        self.state = reason
        raise Shut(reason)

    def close(self):
        """Nobody else can come in from now on. Waits for the router."""
        if self.thread:
            self.thread.join(10)
        if self.state == "open":
            try:
                self._order("DeletePortMapping", NewRemoteHost="", NewExternalPort=self.outside, NewProtocol="TCP")
            except self.TROUBLE:
                pass
        self.state = "idle"

    def close_later(self):
        """The same in the background. Not a daemon: the way in must not stay open because the game ends. Returns the thread."""
        job = threading.Thread(target=self.close)
        job.start()
        return job

    def _routers(self):
        """Yields (where to send orders, kind of service, address of this PC towards it)."""
        tried, until, asked = set(), clock() + 4, -9.0
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(0.4)
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
            while clock() < until:
                if clock() - asked > 1.5:
                    asked = clock()
                    for kind in ("device:InternetGatewayDevice:1", "device:InternetGatewayDevice:2", "service:WANIPConnection:1"):
                        try:
                            s.sendto(("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 1\r\n"
                                      "ST: urn:schemas-upnp-org:%s\r\n\r\n" % kind).encode(), self.ssdp)
                        except OSError:
                            pass
                try:
                    data, (sender, _) = s.recvfrom(4096)
                except OSError:
                    continue
                place = re.search(r"^location:\s*(http://\S+)", data.decode("latin-1"), re.I | re.M)
                place = place.group(1) if place else ""
                # Only the device itself may answer, and only one at home
                if not place or place in tried or urllib.parse.urlsplit(place).hostname != sender or is_public(sender):
                    continue
                tried.add(place)
                try:
                    yield from self._services(place)
                except self.TROUBLE:
                    continue

    def _services(self, place):
        home = urllib.parse.urlsplit(place)
        with self._web().open(place, timeout=4) as answer:
            text = answer.read(300_000).decode("utf-8", "replace")
        base = re.search(r"<URLBase>\s*(http://.*?)\s*</URLBase>", text, re.S)
        with socket.create_connection((home.hostname, home.port or 80), timeout=4) as probe:
            inside = probe.getsockname()[0]
        for kind in self.KINDS:
            for block in re.findall(r"<service>(.*?)</service>", text, re.S):
                service = re.search(r"<serviceType>\s*(urn:[\w.:-]*:%s:\d+)\s*</serviceType>" % kind, block)
                way = re.search(r"<controlURL>\s*(.*?)\s*</controlURL>", block, re.S)
                if service and way:
                    control = urllib.parse.urljoin(base.group(1) if base else place, html.unescape(way.group(1)))
                    if urllib.parse.urlsplit(control).hostname == home.hostname:
                        yield control, service.group(1), inside

    def _map(self, outside):
        for lease in (21600, 0):                 # for six hours, or, if the router knows no hours, until the game closes it
            try:
                self._order("AddPortMapping", NewRemoteHost="", NewExternalPort=outside, NewProtocol="TCP", NewInternalPort=self.port,
                            NewInternalClient=self.control[2], NewEnabled=1, NewPortMappingDescription=self.name, NewLeaseDuration=lease)
                return True
            except self.TROUBLE:
                continue
        return False

    def _order(self, action, **values):
        """Returns the answer. Raises one of TROUBLE if the router says no."""
        control, service, _ = self.control
        inner = "".join("<%s>%s</%s>" % (k, html.escape(str(v)), k) for k, v in values.items())
        body = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
                '<s:Body><u:%s xmlns:u="%s">%s</u:%s></s:Body></s:Envelope>' % (action, service, inner, action))
        order = urllib.request.Request(control, body.encode("utf-8"), {"Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": '"%s#%s"' % (service, action)})
        with self._web().open(order, timeout=4) as answer:
            return answer.read(100_000).decode("utf-8", "replace")

    @staticmethod
    def _web():
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))           # never through a proxy: it is next door


# ------------------------------------------------------------------------------------ one JSON message per line
def packed(message):
    return (json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


class Lines:
    """The client's side of a connection that carries one JSON message per line. `for message in lines` waits for them."""

    def __init__(self, host, port, timeout=8, quiet=None):
        """quiet: seconds without a word until the connection counts as lost. Raises OSError if nobody answers."""
        self.sock = socket.create_connection((host, port), timeout)
        self.sock.settimeout(quiet)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        self._turn = threading.Lock()

    def __iter__(self):
        """Ends when the other side closes. Raises OSError or ValueError if the connection breaks or says nonsense."""
        with self.sock.makefile("rb") as lines:
            for line in lines:
                yield json.loads(line)

    def send(self, message):
        """False if the connection is gone."""
        try:
            with self._turn:
                self.sock.sendall(packed(message))
            return True
        except OSError:
            return False

    def close(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()
