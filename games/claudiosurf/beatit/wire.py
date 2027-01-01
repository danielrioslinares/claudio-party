"""What games on several PCs talk through. Nothing here knows the game itself.

One PC is the host, the others connect to it over TCP. A message is a small dictionary, sent as JSON, never anything that
could run as a program. Pieces of files go behind the messages, so that they never hold one up. Friends join with the
address of the host. Looking for games and opening the router are in common/net.py, the same for all games of Claudio Party.
"""
import collections
import json
import socket
import struct
import threading
import time

from common import net
from common.net import PORT

MOST, PIECE = 8_000_000, 32 * 1024               # bytes in one message at most, and in one piece of a file
QUIET = 12.0                                     # seconds without a word until a connection counts as lost
clock = time.perf_counter


class Refused(Exception):
    """Something that the person in front of the screen has to know."""


def own_addresses():
    """The addresses of this PC in its networks, the one that leads to the internet first."""
    return net.addresses() or ["127.0.0.1"]


# ------------------------------------------------------------------------------------ one connection
class Link:
    """One connection. What arrives goes into `inbox` as (link, message); None as the message: the connection is gone."""

    def __init__(self, sock, inbox, hello=None):
        """hello: goes out before anything else."""
        self.sock, self.inbox, self.alive = sock, inbox, True
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.settimeout(QUIET)
        self._first, self._later, self._more = collections.deque(), None, threading.Condition()
        self.offset, self.delay = 0.0, None                  # the other clock minus this one, and the time there and back, in seconds
        self._times = collections.deque(maxlen=24)
        if hello:
            self._first.append((0, json.dumps(hello).encode("utf-8")))
        self.sent = 0                                        # bytes of files
        threading.Thread(target=self._listen, daemon=True).start()
        threading.Thread(target=self._talk, daemon=True).start()

    def send(self, message, spare=False):
        """spare: it may be left out if the other side is behind, like words that would only come late."""
        if self.alive and not (spare and len(self._first) > 30):
            data = json.dumps(message, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            with self._more:
                self._first.append((0, data))
                if len(self._first) > 4000:                  # it does not listen any more
                    self.close()
                self._more.notify()

    def stream(self, pieces):
        """pieces: an iterator of bytes, sent whenever there is no message to send. Replaces the one before. None: nothing."""
        with self._more:
            self._later, self.sent = pieces, 0
            self._more.notify()

    def close(self):
        """What was sent just before still goes out."""
        with self._more:
            self._first.append(None)
            self._more.notify()

    def _lost(self):
        if self.alive:
            self.alive = False
            self.inbox.put((self, None))
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()
        with self._more:
            self._more.notify()

    def _talk(self):
        asked = clock()
        try:
            while self.alive:
                with self._more:
                    if not self._first and self._later is None:
                        self._more.wait(0.25)
                    first = self._first.popleft() if self._first else False
                    later = self._later if first is False else None
                if first is None:
                    break
                if clock() - asked > (0.1 if len(self._times) < 12 else 1.0):
                    asked = clock()
                    self._write(0, json.dumps({"t": "ping", "at": asked}).encode())
                if first:
                    self._write(*first)
                elif later is not None:
                    piece = next(later, None)
                    if piece is None:
                        with self._more:
                            self._later = None if self._later is later else self._later
                    else:
                        self._write(1, piece)
                        self.sent += len(piece)
        except (OSError, ValueError):
            pass
        self._lost()

    def _write(self, kind, data):
        self.sock.sendall(struct.pack(">IB", len(data), kind) + data)

    def _exactly(self, count):
        data = bytearray()
        while len(data) < count:
            piece = self.sock.recv(min(65536, count - len(data)))
            if not piece:
                raise OSError("closed")
            data += piece
        return bytes(data)

    def _listen(self):
        try:
            while self.alive:
                length, kind = struct.unpack(">IB", self._exactly(5))
                if length > MOST or kind > 1:
                    break
                data = self._exactly(length)
                if kind == 1:
                    self.inbox.put((self, data))
                    continue
                message = json.loads(data.decode("utf-8"))
                if not isinstance(message, dict):
                    break
                if message.get("t") == "ping":
                    self.send({"t": "pong", "at": message.get("at"), "here": clock()})
                elif message.get("t") == "pong":
                    self._measure(float(message["at"]), float(message["here"]), clock())
                else:
                    self.inbox.put((self, message))
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            pass
        self._lost()

    def _measure(self, asked, there, now):
        """How the other clock runs: the fastest answers of the last ones tell it best."""
        self._times.append((now - asked, there - (asked + now) / 2))
        best = sorted(self._times)[:3]
        self.delay, self.offset = best[0][0], sum(o for _, o in best) / len(best)


# ------------------------------------------------------------------------------------ host and guest
class Door:
    """The host's side: lets others in. They go into `inbox` as (link, their first message)."""

    def __init__(self, inbox, about, port=PORT):
        """about(port): what a PC that looks for games gets to know, see net.about."""
        self.inbox, self.about, self.open, self.waiting = inbox, about, True, 0
        try:
            self.sock = net.listening(port)
        except OSError:
            raise Refused(f"Windows does not let the game open port {PORT}")
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._wait, daemon=True).start()
        self.beacon = net.Beacon(lambda: self.about(self.port))

    def close(self):
        self.open = False
        self.beacon.stop()
        self.sock.close()

    def _wait(self):
        while self.open:
            try:
                sock, _ = self.sock.accept()
            except OSError:
                if not self.open:
                    return
                time.sleep(0.05)
                continue
            if self.waiting >= 8:                            # too many at once that have not said who they are
                sock.close()
                continue
            self.waiting += 1
            threading.Thread(target=self._greet, args=(sock,), daemon=True).start()

    def _greet(self, sock):
        try:
            sock.settimeout(5)
            head = b""
            while len(head) < 5:
                piece = sock.recv(5 - len(head))
                if not piece:
                    return sock.close()
                head += piece
            if head == net.QUESTION[:5]:                     # somebody only wants to know which game this is
                sock.sendall(net.packed(self.about(self.port)))
                return sock.close()
            length, kind = struct.unpack(">IB", head)
            if length > 2000 or kind:
                return sock.close()
            data = b""
            while len(data) < length:
                piece = sock.recv(length - len(data))
                if not piece:
                    return sock.close()
                data += piece
            hello = json.loads(data.decode("utf-8"))
            if hello.get("t") != "hello":
                return sock.close()
            self.inbox.put((Link(sock, self.inbox), hello))
        except (OSError, ValueError, AttributeError, RecursionError):
            sock.close()
        finally:
            self.waiting -= 1


def connect(address, port, version, inbox, name=""):
    """Goes to a host. name: of who sits at this PC. Returns the link. It can take seconds, so call it in a thread."""
    try:
        sock = socket.create_connection((address, port), timeout=8)
    except OSError:
        raise Refused(f"No answer from {address}. Is the host's game still open? A firewall or router may be in the way")
    return Link(sock, inbox, {"t": "hello", "version": version, "name": name})


class Search:
    """Looks for games in the same network, as long as it is open. found: {(address, port): answer}."""

    def __init__(self):
        self._finder = net.Finder("claudiosurf")

    @property
    def found(self):
        return {(address, game["port"]): game for address, game in self._finder.found()}

    def close(self):
        self._finder.stop()


class Router(net.Router):
    """Asks the router to let the game in from the internet, and takes that back at the end."""
    WHY = {"shared": "The internet provider shares one address between several homes, so nobody can get in from outside",
           "no": "The router does not open the way by itself"}

    def open(self):
        """Returns the public address and port, or raises Refused with what to do instead."""
        try:
            return super().open()
        except net.Shut as shut:
            raise Refused(self.WHY[shut.reason])
