"""Games on several PCs: three copies of the game, each with its own folder and its own chance for sets and dictionaries,
play whole songs together in real time over the network of this PC. Then people who leave, and what strangers may send.

    python tests/check_online.py [folder for pictures]
"""
import collections
import hashlib
import json
import os
import pathlib
import random
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())
sys.path.insert(0, str(ROOT))
LENGTH = 46.0


def role(name, place, plan):
    """One PC. plan: a list of dictionaries, one for each song."""
    from beatit import chart, game, online, paths, sdl, vector, wire
    from beatit.crew import Seat
    from beatit.sdl import Event, Key
    from common import profile, voice
    place, me = pathlib.Path(place), int(name[1])

    class Talk:                                                  # the voice chat without a sound card: tests/check_voice.py has the rest
        mic, sound, heard = "on", True, []

        def __init__(self, send):
            self.send = send

        def hear(self, who, text):
            Talk.heard.append([who, text])

        def talking(self):
            return {who for who, _ in Talk.heard} | {voice.ME}

        def key(self, name): ...
        def close(self): ...
    voice.Voice = Talk
    for who in (("Ana",), ("Leo", "Eva"), ())[me]:
        profile.make(who)
    host = me == 0
    sdl.start("ClaudioSurf check")
    app = game.App(canvas=vector.Canvas("ClaudioSurf check", 1280, 720, driver=b"software"))
    app.settings.update(delay=0, background=0, voice=True)
    app.crew.seats[:] = [Seat(False, 10 * me + n) for n in range(2 if me == 1 else 1)]
    for n, seat in enumerate(app.crew.seats):
        seat.name, seat.character = (("Ana",), ("Leo", "Eva"), ("",))[me][n], (me * 2 + n) % 6
    out = {"songs": [], "said": []}
    last = [time.perf_counter()]

    def frame(events=()):
        now = time.perf_counter()
        app.frame(events, min(0.1, now - last[0]))
        last[0] = now
        app.c.show()
        if app.message and app.message not in out["said"]:
            out["said"].append(app.message)
        time.sleep(0.004)

    def until(true, seconds=60, what=""):
        end = time.perf_counter() + seconds
        while not true():
            if time.perf_counter() > end:
                raise SystemExit(f"{name}: waited too long for {what}, on {type(app.screen).__name__}, {app.message} {getattr(app.screen, 'problem', '')} {[(p.number, p.loaded, p.ready, p.share) for p in app.net.pcs.values()] if app.net else ''} {vars(app.screen.shared) if getattr(app.screen, 'shared', None) else ''}"[:900])
            frame()

    key = lambda k: frame([Event("key", 1, key=k)])
    if host:
        app.screen.handle(Event("key", 1, key=Key.F3))
        app.screen.host()
        (place / "port.new").write_text(str(app.net.door.port))
        os.replace(place / "port.new", place / "port")
        until(lambda: len(app.net.pcs) == 3 and all(pc.number == 0 or pc.link.delay is not None for pc in app.net.pcs.values()), 60, "the others")
    else:
        until((place / "port").exists, 60, "the address")
        port = int((place / "port").read_text())
        app.go(game.Online(app))
        if me == 1:
            app.screen.address = ""
            frame([Event("text", 1, path=f"127.0.0.1:{port} ")])
            key(Key.ENTER)
        else:
            until(lambda: any(p == port for _, p in app.screen.search.found) and (place / "first").exists(), 40, "a game in the network")
            app.screen.join(*next(at for at in app.screen.search.found if at[1] == port))
        until(lambda: app.net and app.net.pcs, 20, "the way in")
        (place / "first").write_text("")
    until(lambda: len(app.net.pcs) == 3 and app.net.talk, 60, "somebody to talk to")
    began = time.perf_counter()
    until(lambda: time.perf_counter() - began > 0.5, 5)
    for n in range(20):
        app.net.talk.send(f"AAAA{me}{n:03}")
    if not host:
        app.net.talk.send("x" * 9000)                            # no voice: the host passes it to nobody
    until(lambda: len(Talk.heard) >= 40, 10, "the voices of the others")

    for number, song in enumerate(plan):
        if not app.net:
            break
        luck, skill = random.Random(100 * number + me), {}
        if host:
            app.versus, app.style, app.potato, app.iron, app.lanes = song["versus"], song["style"], song["potato"], False, 4
            entry = next(iter(app.shelf.entries.values()))
            app.go(game.Join(app, entry))
            until(lambda: not app.net.missing(), 60, "ready guests")
            key(Key.ENTER)
        else:
            until(lambda: isinstance(app.screen, game.Join) and (app.net.mode["versus"], app.net.mode["style"]) == (song["versus"], song["style"]) and app.net.arriving and app.net.arriving.here, 60, "the song")
            app.crew.seats[0].level = 3
            for _ in range(3):
                frame()
            key(Key.ENTER)
        until(lambda: isinstance(app.screen, game.Play), 60, "the start")
        p = app.screen
        common = [p.parts[p.shared.place[g]] for g in range(len(p.parts))]
        print_of = hashlib.sha1(json.dumps([[(round(b.time, 4), round(b.hold, 4), b.track, b.column, b.half, b.path.kind if b.path else "", b.gift or "") for b in part.boxes] for part in common]).encode()).hexdigest()
        until(lambda: p.band, 60, "the beginning")
        clocks, shown, owned, bombs, paused, quit_at = [], [], [], 0, False, song.get("quits", {}).get(str(me))
        while app.screen is p:
            for k, seat in enumerate(p.seats[:p.own]):
                box = next((b for b in p.parts[k].boxes[p.first[k]:p.first[k] + 8] if b.state in ("coming", "holding") and b.time + b.hold > p.now - 0.03 and not (b.mate and b.mate.column < b.column)), None)
                if box:
                    if id(box) not in skill:
                        skill[id(box)] = box.track in chart.SPECIAL or luck.random() < 0.8
                    seat.x = (box.path.at(max(p.now, box.time)) if box.path else box.x) if skill[id(box)] else (box.x + 0.4) % 0.9 + 0.05
            if p.band and -1.5 < p.now < 0.5 and not p.paused and not p.over and not p.slow.bends:
                clocks.append(p.now - (p.shared.session.now() - p.shared.at - 3))
            # (only at the start: SDL's made-up sound card runs 4% too fast)
            if p.potato and p.potato.player is not None:
                bombs += 1
                owned.append(p.shared.order[p.potato.player])
            if song.get("pause") == me and p.now > 12 and not paused:
                paused = True
                at = p.now
                key(Key.P)
                until(lambda: p.paused, 5, "the pause")
                began = time.perf_counter()
                until(lambda: time.perf_counter() - began > 1, 5)
                assert p.paused and abs(p.now - at) < 0.3
                key(Key.ENTER)
                until(lambda: not p.paused, 5, "the end of the pause")
            if quit_at and p.now > quit_at:
                key(Key.ESCAPE)
                until(lambda: p.paused, 5, "the pause")
                key(Key.ESCAPE)
                break
            if song.get("dies") == me and p.now > 15:
                os._exit(7)                                      # like a power cut
            for at, picture in song.get("shots", {}).get(str(me), []):
                if p.now > at and picture not in shown:
                    shown.append(picture)
                    if len(sys.argv) > 5 and sys.argv[5]:
                        from PIL import Image
                        Image.fromarray(sdl.screenshot(app.c.renderer)[:, :, :3]).save(pathlib.Path(sys.argv[5]) / f"{picture}.png")
            frame()
        seen = [[int(t.score), int(sum(b.units for pile in p.wall.piles(k) for b in pile))] for k, t in enumerate(p.tallies)]
        out["songs"].append({"print": print_of, "clock": sorted(clocks)[len(clocks) // 2] if clocks else None, "clocks": [min(clocks), max(clocks)] if clocks else None, "order": p.shared.order,
                             "seen": {p.shared.order[k]: v for k, v in enumerate(seen)}, "bends": sorted({(b.speed, round(b.block or 0, 2)) for b in p.slow.bends}),
                             "boss": [round(p.boss.health), p.boss.beaten] if p.boss else None, "owned": owned[::20], "bombs": bombs, "screen": type(app.screen).__name__,
                             "states": {p.shared.order[k]: dict(collections.Counter(b.state for b in part.boxes)) for k, part in enumerate(p.parts)}})
        for _ in range(60):
            frame()
        if len(sys.argv) > 5 and sys.argv[5] and number == 0 and isinstance(app.screen, game.Results):
            app.screen.turn()
            frame()
    began = time.perf_counter()
    while time.perf_counter() - began < 1.5:
        frame()
    app.save()
    out["history"] = app.history.games
    out["heard"] = Talk.heard
    out["matches"] = {p.name: p.matches() for p in profile.everybody()}
    out["elo"] = {p.name: p.ratings("claudiosurf") for p in profile.everybody()}
    out["high"] = {k: [r["name"] for r in v] for k, v in app.scores.runs.items()}
    out["mode"] = json.loads(paths.settings().read_text())["versus"]
    out["library"] = len(app.shelf.entries)
    (place / f"{name}.json").write_text(json.dumps(out))
    if app.net:
        app.net.close()
    time.sleep(0.5)


def cropped(source, target):
    """The first part of a real song."""
    import soundfile
    song = json.loads((source / "song.json").read_text("utf-8"))
    target.mkdir(parents=True)
    song["seconds"] = LENGTH
    song["bars"], song["beats"] = [b for b in song["bars"] if b < LENGTH], [b for b in song.get("beats", []) if b < LENGTH]
    for track in song["tracks"].values():
        sound, rate = soundfile.read(str(source / track["file"]), dtype="float32")
        soundfile.write(str(target / track["file"]), sound[:int(LENGTH * rate)], rate, format="OGG", subtype="VORBIS")
        track["notes"] = [n for n in track["notes"] if n[0] + n[1] < LENGTH - 0.5]
    (target / "song.json").write_text(json.dumps(song), "utf-8")


def play(plan, pictures=""):
    work = pathlib.Path(tempfile.mkdtemp(prefix="online "))
    homes = [work / f"home {n}" for n in range(3)]
    for home in homes:
        (home / "songs").mkdir(parents=True)
    songs = pathlib.Path(os.environ["BEATIT_HOME"]) / "songs"
    source = max((s for s in songs.iterdir() if (s / "song.json").exists()), key=lambda s: sum(len(t["notes"]) >= 40 for t in json.loads((s / "song.json").read_text("utf-8"))["tracks"].values()))
    cropped(source, homes[0] / "songs" / "Cropped-song-1234")
    (homes[2] / "settings.json").write_text(json.dumps({"versus": False, "delay": 0}))
    pcs = [subprocess.Popen([sys.executable, __file__, "role", f"p{n}", str(work), json.dumps(plan), pictures], env={**os.environ, "BEATIT_HOME": str(homes[n]), "PYTHONHASHSEED": str(n + 1), "CLAUDIO_PROFILES": str(homes[n] / "profiles"), "CLAUDIO_HISTORY": str(homes[n] / "copy")}) for n in range(3)]
    try:
        codes = [pc.wait(400) for pc in pcs]
    finally:
        for pc in pcs:
            pc.kill()
    assert codes == [7 if any(song.get("dies") == n for song in plan) else 0 for n in range(3)], codes
    found = [json.loads((work / f"p{n}.json").read_text()) if codes[n] == 0 else None for n in range(3)]
    kept = [[json.loads(line) for line in (home / "history.jsonl").read_text("utf-8").splitlines()] if (home / "history.jsonl").exists() else [] for home in homes]
    left = [sorted(p.name for p in (home / "online").iterdir()) if (home / "online").exists() else [] for home in homes]
    shutil.rmtree(work, ignore_errors=True)
    return found, kept, left


def strangers():
    """What somebody with bad intentions gets."""
    import queue
    from beatit import online, wire
    from common import net
    inbox = queue.Queue()
    door = wire.Door(inbox, lambda port: net.about("claudiosurf", "1", "Ana", 2, port=port))
    began = time.perf_counter()
    for first in (b"GET / HTTP/1.1\r\n\r\n", struct.pack(">IB", 2, 0) + b"[]", struct.pack(">IB", 50, 0) + json.dumps({"key": "00000000"}).ljust(50).encode(), struct.pack(">IB", 4_000_000_000, 0)):
        with socket.create_connection(("127.0.0.1", door.port)) as sock:
            sock.sendall(first)
            sock.settimeout(8)
            try:
                assert sock.recv(10) == b""
            except ConnectionError:
                pass
    assert inbox.empty() and time.perf_counter() - began < 12
    link = wire.connect("127.0.0.1", door.port, "1", queue.Queue())
    _, hello = inbox.get(timeout=3)
    assert hello["t"] == "hello"
    assert net.ask("127.0.0.1", door.port)["name"] == "Ana"
    link.close()
    door.close()
    good = {"name": "Ana", "character": 1, "level": 4, "keyboard": False, "pad": False, "bundle": ["bass", "drums"]}
    assert online.clean_seat({**good, "name": "x" * 99 + "\n"})["name"] == "x" * 12 and online.clean_seat({**good, "bundle": ["../a", "drums"]})["bundle"] == ["drums"]
    for bad in ({"level": 9}, {"character": -1}, {"character": "x"}, {"bundle": None}):
        try:
            online.clean_seat({**good, **bad})
        except (ValueError, TypeError, KeyError):
            continue
        raise AssertionError(bad)
    # A song with a name that tries to leave its folder
    song = {"format": online.FORMAT, "title": "a", "artist": "b", "file": "c.mp3", "seconds": 10.0, "tempo": 100.0, "bars": [0, 2], "tracks": {"drums": {"file": "../../evil.exe", "notes": [], "loudness": 1}}}
    shelf = type("Shelf", (), {"entries": {}})()
    data = b"12345"
    about = {"folder": "../../evil", "song": song, "files": [{"track": "drums", "size": 5, "sum": hashlib.sha256(data).hexdigest()}]}
    coming = online.Arriving(about, shelf)
    assert coming.place == online.folder() / "evil" and coming.entry.song["tracks"]["drums"]["file"] == "drums.ogg"
    coming.take(b"\x00123")
    coming.take(b"\x0045")
    assert coming.here and (coming.place / "drums.ogg").read_bytes() == data and online.Arriving(about, shelf).here
    shutil.rmtree(coming.place)
    broken = online.Arriving(about, shelf)
    broken.take(b"\x0012346")
    assert broken.error and not broken.here and not any(p.name.startswith(".") for p in online.folder().iterdir())
    for bad in ({"files": [{"track": "../x", "size": 5, "sum": ""}]}, {"folder": ".."}, {"files": []}):
        try:
            online.Arriving({**about, **bad}, shelf)
        except (ValueError, TypeError, KeyError):
            continue
        raise AssertionError(bad)


def router():
    """A made-up router: the way in is opened with the right address, and closed again."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from beatit import wire
    from common import net
    asked, public = [], ["83.45.1.2"]

    class Web(BaseHTTPRequestHandler):
        def log_message(self, *a): ...
        def answer(self, text, code=200):
            self.send_response(code)
            self.send_header("Content-Length", str(len(text)))
            self.end_headers()
            self.wfile.write(text.encode())
        def do_GET(self):
            self.answer("<root><service><serviceType>urn:schemas-upnp-org:service:WANIPConnection:1</serviceType><controlURL>/ctl</controlURL></service></root>")
        def do_POST(self):
            text = self.rfile.read(int(self.headers["Content-Length"])).decode()
            asked.append((self.headers["SOAPAction"].split("#")[1].strip('"'), text))
            if "<NewLeaseDuration>21600" in text:
                return self.answer("<e>725</e>", 500)            # some routers know no hours
            self.answer(f"<NewExternalIPAddress>{public[0]}</NewExternalIPAddress>")

    web = HTTPServer(("127.0.0.1", 0), Web)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    ear = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    ear.bind(("127.0.0.1", 0))

    def listen():
        while True:
            _, sender = ear.recvfrom(1000)
            ear.sendto(b"HTTP/1.1 200 OK\r\nLOCATION: http://10.9.9.9/evil\r\n\r\n", sender)
            ear.sendto(f"HTTP/1.1 200 OK\r\nLOCATION: http://127.0.0.1:{web.server_port}/desc.xml\r\n\r\n".encode(), sender)
    threading.Thread(target=listen, daemon=True).start()
    way = wire.Router(47800, ear.getsockname())
    assert way.open() == ("83.45.1.2", 47800)
    way.close()
    assert [a for a, _ in asked] == ["GetExternalIPAddress", "AddPortMapping", "AddPortMapping", "DeletePortMapping"]
    assert "<NewInternalClient>127.0.0.1<" in asked[2][1] and "<NewExternalPort>47800<" in asked[2][1]
    public[0] = "100.70.1.2"
    try:
        wire.Router(47800, ear.getsockname()).open()
        raise AssertionError
    except wire.Refused as problem:
        assert "shares one address" in str(problem)
    # A PC in the same network finds the game by itself, and only once although it answers from several addresses
    import queue
    door, search = wire.Door(queue.Queue(), lambda port: net.about("claudiosurf", "1", "Ana", 2, port=port)), wire.Search()
    until = time.time() + 5
    while not search.found and time.time() < until:
        time.sleep(0.05)
    time.sleep(1.5)
    (place, game), = search.found.items()
    assert place[1] == door.port and game["name"] == "Ana", search.found
    door.close()
    search.close()


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "role":
    role(sys.argv[2], sys.argv[3], json.loads(sys.argv[4]))
elif __name__ == "__main__":
    strangers()
    router()
    pictures = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] != "leaving" else ""
    versus, band = {"versus": True, "style": "Band", "potato": False}, {"versus": False, "style": "Band", "potato": False}
    if "leaving" not in sys.argv:
        plan = [{**versus, "potato": True, "shots": {"0": [[20, "host"]], "1": [[20, "guest"]]}}, {**versus, "pause": 1}, {**band, "style": "Boss"}]
        found, kept, left = play(plan, pictures)
        for me, f in enumerate(found):
            assert sorted(f["heard"]) == sorted([who, f"AAAA{who}{n:03}"] for who in range(3) if who != me for n in range(20)), "everybody hears the two others, and knows who it is"
        for n in range(3):
            songs = [f["songs"][n] for f in found]
            assert len({s["print"] for s in songs}) == 1, "every PC builds the same game"
            clocks = [s["clock"] for s in songs]                 # what counts is that all hear the same moment
            assert max(clocks) - min(clocks) < 0.1 and max(map(abs, clocks)) < 0.3, clocks
            assert songs[0]["bends"] == songs[1]["bends"] == songs[2]["bends"], [s["bends"] for s in songs]
            assert all(s["screen"] == "Results" for s in songs)
            games = [k[n] for k in kept]
            assert games[0] == games[1] == games[2] and len(games[0]["players"]) == 4 and not games[0]["cut"], "everybody keeps the same line"
            assert [p["name"] for p in games[0]["players"]] == ["Ana", "Leo", "Eva", "P4"] and [p["pc"] for p in games[0]["players"]] == [0, 1, 1, 2] and games[0]["mode"] == ("Hot potato", "Versus", "Boss")[n]
            for g in range(4):                                       # what the others saw is what happened there
                owner = (0, 1, 1, 2)[g]
                states = [f["songs"][n]["states"][str(g)] for f in found]
                caught = [s.get("caught", 0) for s in states]
                assert max(caught) - min(caught) <= 3 and caught[owner] > 20, (n, g, states)
        boss = [f["songs"][2]["boss"] for f in found]
        assert max(b[0] for b in boss) - min(b[0] for b in boss) <= 4 and len({b[1] for b in boss}) == 1, boss
        first = found[0]["songs"][0]
        assert first["bombs"] > 100 and len(set(first["owned"])) >= 3, "the bomb goes round"
        assert left == [[], ["Cropped-song-1234"], ["Cropped-song-1234"]] and found[2]["mode"] is False and found[1]["library"] == 0
        assert set(found[1]["high"]["Cropped-song-1234"]) >= {"Ana", "Leo"}
        kept = {name: m for f in found for name, m in f["matches"].items()}                # in the profiles of Claudio Party
        assert sorted(kept) == ["Ana", "Eva", "Leo"] and len({tuple(m["id"] for m in k) for k in kept.values()}) == 1, kept
        assert [(m["mode"], m["ranked"], m["online"], [p["name"] for p in m["players"]]) for m in kept["Eva"]] == [(n, r, True, ["Ana", "Leo", "Eva", "P4"]) for n, r in (("Hot potato", True), ("Versus", True), ("Boss", False))]
        elo = [line for f in found for line in f["elo"].values()]
        assert all(len(line) == 3 for line in elo) and abs(sum(line[-1] for line in elo) - 3000) < 1, elo
        print(f"three PCs, four players, three songs: the same blocks everywhere, clocks within {1000 * max(max(f['songs'][n]['clock'] for f in found) - min(f['songs'][n]['clock'] for f in found) for n in range(3)):.0f} ms, the same history on each. Speed changes: {[found[0]['songs'][n]['bends'] for n in range(3)]}")
    # A guest leaves in the middle of the first song, the host in the second one
    found, kept, left = play([{**versus, "potato": True, "quits": {"1": 15.0}}, {**band, "quits": {"0": 15.0}}])
    assert [len(k) for k in kept] == [1, 0, 1] and [p["name"] for p in kept[0][0]["players"]] == ["Ana", "P4"] and kept[0][0]["cut"] and kept[0] == kept[2]
    assert "The host stopped the song" in found[1]["said"] + found[2]["said"], found[1]["said"] + found[2]["said"]
    # The host's PC stops in the middle: the others play on, each keeps the own players
    found, kept, left = play([{**versus, "potato": True, "dies": 0}])
    assert [[p["name"] for g in k for p in g["players"]] for k in kept] == [[], ["Leo", "Eva"], ["P4"]] and kept[1][0]["cut"] and kept[1][0]["id"] == kept[2][0]["id"]
    print("who leaves is no trouble for the others, and strangers get nothing")
