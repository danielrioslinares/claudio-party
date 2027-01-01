"""Client side of the connection: a reader thread that fills a queue."""
import queue
import threading
import time

from common.net import Lines, shown


class Client:
    def __init__(self, host, port, hello):
        self.inbox = queue.Queue()
        self.alive = True
        self.error = None
        self.line = None
        self.last_ping = time.monotonic()
        threading.Thread(target=self._run, args=(host, port, hello), daemon=True).start()

    def _run(self, host, port, hello):
        try:
            self.line = Lines(host, port, quiet=20)
            self.send(hello)
            for message in self.line:
                self.inbox.put(message)
            self.error = "The host closed the game."
        except (OSError, ValueError) as e:
            if self.line:
                self.error = "Connection lost."
            else:
                why = "it did not answer" if isinstance(e, TimeoutError) else (getattr(e, "strerror", None) or str(e))
                self.error = "Can't reach %s (%s)." % (shown(host, port), why)
        self.alive = False

    def send(self, msg):
        if self.line and not self.line.send(msg):
            self.close()

    def poll(self):
        now = time.monotonic()
        if self.alive and now - self.last_ping > 5:
            self.last_ping = now
            self.send({"t": "ping"})
        out = []
        while True:
            try:
                out.append(self.inbox.get_nowait())
            except queue.Empty:
                return out

    def close(self):
        if self.line:
            self.line.close()
