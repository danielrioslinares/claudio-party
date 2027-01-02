"""Network: one JSON message per line over TCP. common/net.py finds rooms in the same network and opens the router."""
import asyncio, base64, hmac, json, queue, socket, threading, time, zlib
from common import net, voice
from common.net import PORT
from common.net import packed as pack
from .room import Room

VERSION = 6
LIMIT = 600_000


def travel(m):
    """A message as it goes through the wire. A finished drawing goes to everybody, so it is made smaller, and only once."""
    if m["k"] != "sheet":
        return pack(m)
    if m.raw is None:
        m.raw = pack({"k": "zip", "d": base64.b85encode(zlib.compress(pack(m), 6)).decode("ascii")})
    return m.raw


def unpacked(m):
    """What comes out of a "zip" message. Raises ValueError if it is nonsense."""
    if m.get("k") != "zip":
        return m
    d = zlib.decompressobj()
    try:
        return json.loads(d.decompress(base64.b85decode(m["d"]), 60_000_000))
    except (zlib.error, KeyError, TypeError) as e:
        raise ValueError("zip") from e


class Server:
    """Runs a room in its own thread. start() returns None, or the reason it could not start."""

    def __init__(self, room, port=PORT):
        self.room, self.port = room, port
        self.ready, self.error, self.loop = threading.Event(), None, None
        self.busy = 0

    def start(self):
        self.thread = threading.Thread(target=self._thread, daemon=True)
        self.thread.start()
        self.ready.wait(8)
        return self.error

    def stop(self):
        if self.loop and self.loop.is_running():
            self.loop.call_soon_threadsafe(self.end.set)
            self.thread.join(3)

    def _thread(self):
        try:
            asyncio.run(self._main())
        except OSError as e:
            self.error = e.strerror or str(e)
        self.ready.set()

    async def _main(self):
        self.loop, self.end = asyncio.get_running_loop(), asyncio.Event()
        self.writers = set()
        srv = await asyncio.start_server(self._client, sock=net.listening(self.port), limit=LIMIT)
        self.port = srv.sockets[0].getsockname()[1]
        beacon = net.Beacon(self.about)
        self.ready.set()
        while not self.end.is_set():
            self.room.tick()
            await asyncio.sleep(.05)
        srv.close()
        beacon.stop()
        for w in list(self.writers):
            w.close()
        await asyncio.sleep(.1)

    def about(self):
        """What everybody who looks for a game gets to know."""
        r = self.room
        return net.about("claudiorillo", VERSION, r.name, len(r.online), r.maxp, self.port, mode=r.cfg["mode"], locked=bool(r.password))

    async def _client(self, rd, wr):
        if self.busy > 40:
            wr.close()
            return
        self.busy += 1
        self.writers.add(wr)
        wr.get_extra_info("socket").setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        p, talk = None, voice.Limit()

        def send(m):
            if wr.is_closing():
                return
            if m is None or wr.transport.get_write_buffer_size() > 20_000_000:
                wr.close()
            elif m["k"] != "voice" or wr.transport.get_write_buffer_size() < 30_000:       # who is behind needs the game, not the words
                wr.write(travel(m))
        try:
            line = await asyncio.wait_for(rd.readline(), 10)
            if line.strip() == net.QUESTION:        # somebody only wants to know which game this is
                send(self.about())
                await wr.drain()
                return
            h = json.loads(line)
            err = self._check(h)
            if err:
                if err == "password":
                    await asyncio.sleep(1)
                send({"k": "error", "e": err})
                await wr.drain()
                return
            r = self.room.join(h["token"], h["nick"].strip()[:14] or "?", h["color"], h["lang"], send, h.get("card"))
            if isinstance(r, str):
                send({"k": "error", "e": r})
                await wr.drain()
                return
            p = r
            while line := await rd.readline():
                m = json.loads(line)
                if not isinstance(m, dict) or p.send is not send:
                    continue
                if m.get("k") != "voice":
                    self.room.on(p, m)
                elif voice.fits(m.get("v")) and talk.ok():
                    self.room.all({"k": "voice", "i": p.id, "v": m["v"]}, p)
        except (ValueError, OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, RecursionError):
            pass
        finally:
            self.busy -= 1
            self.writers.discard(wr)
            if p:
                self.room.leave(p, send)
            wr.close()

    def _check(self, h):
        if not isinstance(h, dict) or h.get("k") != "hello":
            return "bad"
        if h.get("v") != VERSION:
            return "version"
        ok = (isinstance(h.get("token"), str) and 8 <= len(h["token"]) <= 64 and isinstance(h.get("nick"), str)
              and h.get("color") in range(8) and h.get("lang") in ("es", "en"))
        if not ok:
            return "bad"
        if self.room.password and not hmac.compare_digest(str(h.get("pw", "")).encode(), self.room.password.encode()):
            return "password"
        return None


class Finder(net.Finder):
    """The rooms on this network."""

    def __init__(self):
        super().__init__("claudiorillo")

    def rooms(self):
        return [dict(r, ip=ip, mode=r.get("mode"), locked=bool(r.get("locked"))) for ip, r in self.found() if r["version"] == str(VERSION)]


class Client:
    """Connection to a room. Messages arrive in .inbox; 'net' messages say how the connection is doing."""

    def __init__(self, host, port, hello, retry=60):
        self.host, self.port, self.hello, self.retry = host, port, hello, retry
        self.inbox, self.line, self.closed = queue.Queue(), None, False
        threading.Thread(target=self._run, daemon=True).start()

    def send(self, m):
        line = self.line
        if line:
            line.send(m)

    def close(self):
        self.closed = True
        line = self.line
        if line:
            line.close()

    def _run(self):
        been_in, lost = False, None
        while not self.closed:
            try:
                line = net.Lines(self.host, self.port, 6)
                self.line = line
                if self.closed:              # somebody pressed "leave" in the meantime
                    line.close()
                    return
                line.send(self.hello)
                for m in map(unpacked, line):
                    if m.get("k") == "error":
                        self.closed = True
                    elif m.get("k") == "state":
                        been_in, lost = True, None
                    self.inbox.put(m)
            except (OSError, ValueError):
                pass
            if self.line:
                self.line.close()
            self.line = None
            if self.closed:
                return
            lost = lost or time.monotonic()
            if not been_in or time.monotonic() - lost > self.retry:
                self.inbox.put({"k": "error", "e": "lost" if been_in else "unreachable"})
                return
            self.inbox.put({"k": "net", "lost": True})
            time.sleep(1.5)


def local_ips():
    """The addresses to share with people at home. 169.254... only exists when a network has gone wrong."""
    return sorted(a for a in net.addresses() if not a.startswith("169.254."))


def main():
    """Server without a window: python -m claudiorillo.net """
    import argparse
    a = argparse.ArgumentParser(description="Claudiorillo server")
    a.add_argument("--port", type=int, default=PORT)
    a.add_argument("--name", default="Claudiorillo")
    a.add_argument("--password", default="")
    a.add_argument("--max", type=int, default=10)
    a = a.parse_args()
    s = Server(Room(a.name, maxp=a.max, password=a.password), a.port)
    err = s.start()
    if err:
        raise SystemExit(f"Port {a.port}: {err}")
    print(f"Claudiorillo: {', '.join(local_ips())}  port {s.port}  (Ctrl+C to stop)")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        s.stop()


if __name__ == "__main__":
    main()
