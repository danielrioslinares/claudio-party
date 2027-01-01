"""The code that the games share: saving, addresses, finding each other, the router, lines of JSON, profiles and ELO, the packed Python.

    python tests/check_common.py

Then the tests of the games that use it, see NOTES.md. Needs nothing but Python (and NumPy and ONNX Runtime for the last part).
"""
import base64
import http.server
import json
import os
import pathlib
import socket
import sys
import tempfile
import threading
import time
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from common import files, net, profile, start


def wait(what, seconds=6):
    until = time.time() + seconds
    while time.time() < until:
        found = what()
        if found:
            return found
        time.sleep(0.02)
    raise AssertionError("nothing happened")


def saving():
    with tempfile.TemporaryDirectory() as place:
        file = pathlib.Path(place) / "Año nuevo.json"
        assert files.read_json(file, {"a": 1}) == {"a": 1}
        for data in ({"name": "Ñandú", "n": [1, 2.5, None]}, {}):
            files.write_json(file, data)
            assert files.read_json(file, {"other": 1}) == data
        files.write_json(file, {"a": [1]}, indent=1)
        assert files.read_json(file, []) == [], "a dictionary where a list is expected"
        file.write_text('{"half', "utf-8")
        assert files.read_json(file, {}) == {}
        assert [p.name for p in pathlib.Path(place).iterdir()] == [file.name], "nothing half finished stays"
        try:
            files.write_json(place, {})
            raise AssertionError("a folder is no file")
        except OSError:
            pass
        keep, real, tries = os.replace, os.replace, []

        def held(a, b):                                      # a virus scanner looks at the new file
            tries.append(a)
            if len(tries) < 4:
                raise PermissionError(a)
            real(a, b)
        os.replace = held
        try:
            files.write_json(file, {"b": 2})
        finally:
            os.replace = keep
        assert len(tries) == 4 and files.read_json(file, {}) == {"b": 2}
    print("saving: nothing gets lost, not even while a virus scanner holds the file")


def meeting():
    """An address is all that a friend needs."""
    assert net.split(" 83.45.1.2 ") == ("83.45.1.2", 47800) and net.split("83.45.1.2:47803") == ("83.45.1.2", 47803)
    assert net.split("daniel.duckdns.org") == ("daniel.duckdns.org", 47800)
    assert net.split("[2001:db8::1]:5000") == ("2001:db8::1", 5000) and net.split("2001:db8::1") == ("2001:db8::1", 47800)
    for rubbish in ("", "a b", "1.2.3.4:x", "1.2.3.4:0", "1.2.3.4:99999", "http://x/"):
        try:
            net.split(rubbish)
            raise AssertionError(rubbish)
        except ValueError:
            pass
    for address in ("83.45.1.2", "83.45.1.2:47803", "[2001:db8::1]:5000"):
        assert net.shown(*net.split(address)) == address
    for text, want in (("host", ("host", None)), ("join 1.2.3.4", ("join", ("1.2.3.4", 47800))), ("join ?", (None, None)), ("", (None, None))):
        os.environ["CLAUDIO_GO"] = text
        assert net.wish() == want and net.wish() == (None, None), "only once"
    first = net.listening(0)
    port = first.getsockname()[1]
    second = net.listening(port)
    assert second.getsockname()[1] == port + 1, "a port that is taken: the next one"
    answer = net.about("cluno", 1.2, "Ana", 2, 10, port)

    def door():
        for reply in (json.dumps(answer) + "\n", '{"game": "../evil", "port": 1}\n', "rubbish\n", ""):
            sock, _ = first.accept()
            with sock:
                assert sock.recv(100) == net.QUESTION + b"\n"
                sock.sendall(reply.encode())
    threading.Thread(target=door, daemon=True).start()
    there = net.ask("127.0.0.1", port)
    assert (there["game"], there["version"], there["name"], there["players"], there["most"], there["port"]) == ("cluno", "1.2", "Ana", 2, 10, port)
    for _ in range(3):
        try:
            net.ask("127.0.0.1", port)
            raise AssertionError
        except ValueError:
            pass
    second.close(), first.close()
    print("meeting: addresses are understood, and a host says which game is open there")


def finding():
    ears = net.Beacon(lambda: net.about("cluno", 1, "Ana", 1), 0)
    broken = net.Beacon(lambda: {"name": "no port"}, 0)
    assert not hasattr(net.Beacon(dict, ears.port), "port"), "the port is taken: the first one answers"
    all_games, own, wrong, nonsense = net.Finder(None, ears.port), net.Finder("cluno", ears.port), net.Finder("claudiosurf", ears.port), net.Finder(None, broken.port)
    (_, game), = wait(all_games.found)
    time.sleep(1.2)
    assert game["name"] == "Ana" and len(all_games.found()) == len(own.found()) == 1, "once, although it answers from several addresses"
    assert not wrong.found() and not nonsense.found(), "other games and nonsense do not count"
    ears.stop()
    wait(lambda: not all_games.found(), 9)
    for f in (all_games, own, wrong, nonsense, broken):
        f.stop()
    for a in net.addresses():
        assert not a.startswith("127.")
    assert net.is_public("85.12.34.56") and not any(map(net.is_public, ("192.168.1.2", "10.0.0.1", "100.70.1.2", "172.20.0.1", "x", "")))
    quiet = net.Finder(None, 9, [])                          # asking one by one
    asked = []
    quiet.stop(), time.sleep(0.5)
    quiet.addresses, quiet.on, quiet._ask = ["192.168.77.5"], True, lambda s, to: asked.append(to)
    quiet._open = lambda: {"192.168.77.5": ear}
    ear = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    ear.bind(("127.0.0.1", 0)), ear.setblocking(False)
    quiet.search_harder()
    threading.Thread(target=quiet._run, daemon=True).start()
    wait(lambda: "192.168.77.254" in asked, 9)
    quiet.stop()
    assert set("192.168.77.%d" % i for i in range(1, 255)) <= set(asked)
    print("finding: games are found, once, and forgotten when they are gone. Networks that block the question are asked one by one")


class Web(http.server.BaseHTTPRequestHandler):
    """A router. ip: what it says its public address is. taken: ports that another PC uses. hours: does it know how long?"""
    ip, taken, hours, orders = "85.12.34.56", (), False, []
    page = ("<root><URLBase>http://127.0.0.1:{port}/</URLBase><service><serviceType>urn:schemas-upnp-org:service:Layer3Forwarding:1</serviceType>"
            "<controlURL>/no</controlURL></service><service><serviceType>urn:schemas-upnp-org:service:WANIPConnection:2</serviceType>"
            "<controlURL> ctl?a=1&amp;b=2 </controlURL></service></root>")

    def log_message(self, *a): ...

    def answer(self, text, code=200):
        self.send_response(code)
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        self.wfile.write(text.encode())

    def do_GET(self):
        self.answer(self.page.format(port=self.server.server_port))

    def do_POST(self):
        text = self.rfile.read(int(self.headers["Content-Length"])).decode()
        action = self.headers["SOAPAction"].split("#")[1].strip('"')
        assert self.path == "/ctl?a=1&b=2" and "WANIPConnection:2" in text, self.path
        self.orders.append((action, text))
        if action == "AddPortMapping" and (any("<NewExternalPort>%d<" % p in text for p in self.taken) or not self.hours and "<NewLeaseDuration>0<" not in text):
            return self.answer("<e>718</e>", 500)
        self.answer("<e><NewExternalIPAddress>%s</NewExternalIPAddress></e>" % self.ip)


def router():
    web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Web)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    ear = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    ear.bind(("127.0.0.1", 0))

    def listen():
        while True:
            _, sender = ear.recvfrom(1000)
            ear.sendto(b"HTTP/1.1 200 OK\r\nLOCATION: http://10.9.9.9/evil\r\n\r\n", sender)          # not the one that answers
            ear.sendto(b"HTTP/1.1 200 OK\r\nLocation: http://127.0.0.1:%d/desc.xml\r\n\r\n" % web.server_port, sender)
    threading.Thread(target=listen, daemon=True).start()
    way = net.Router(5000, ear.getsockname())
    way.name = "A & B"
    assert way.state == "idle" and way.address == ""
    Web.taken = (5000, 5001)
    assert way.open() == ("85.12.34.56", 5002) and way.address == "85.12.34.56:5002" and way.state == "open"
    assert "<NewInternalPort>5000<" in Web.orders[-1][1] and "<NewInternalClient>127.0.0.1<" in Web.orders[-1][1] and "A &amp; B" in Web.orders[-1][1]
    way.close_later().join()
    assert Web.orders[-1][0] == "DeletePortMapping" and "5002" in Web.orders[-1][1] and way.state == "idle"
    Web.orders.clear()
    Web.taken, Web.hours, Web.ip = (), True, "100.70.1.2"
    way = net.Router(5000, ear.getsockname())
    way.start()
    assert way.state == "asking"
    wait(lambda: way.state != "asking", 10)
    assert way.state == "shared" and {a for a, _ in Web.orders} == {"GetExternalIPAddress"}, "no port is opened for nothing"
    nobody = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    nobody.bind(("127.0.0.1", 0))
    try:
        net.Router(5000, nobody.getsockname()).open()
        raise AssertionError
    except net.Shut as shut:
        assert shut.reason == "no"
    print("router: opens another port if the first ones are taken, closes it again, and says why if nobody can come in")


def lines():
    server = socket.create_server(("127.0.0.1", 0))
    got = []

    def serve():
        sock, _ = server.accept()
        with sock, sock.makefile("rb") as come:
            for line in come:
                got.append(json.loads(line))
                sock.sendall(net.packed({"echo": got[-1]}))
                if got[-1].get("bye"):
                    return
    threading.Thread(target=serve, daemon=True).start()
    line = net.Lines("127.0.0.1", server.getsockname()[1])
    jobs = [threading.Thread(target=lambda n=n: [line.send({"n": n, "text": "ñ\n" * 200}) for _ in range(50)]) for n in range(6)]
    for j in jobs:
        j.start()
    for j in jobs:
        j.join()
    line.send({"bye": True})
    assert len(list(line)) == 301 and len(got) == 301, "whole messages, although six threads send at once"
    line.close()
    assert line.send({}) is False
    server.close()
    print("lines: 300 messages from six threads at once arrive whole")


def profiles():
    with tempfile.TemporaryDirectory() as place:
        os.environ.update(CLAUDIO_PROFILES=place + "/p", CLAUDIO_HISTORY=place + "/h")
        os.environ.pop("CLAUDIO_PROFILE", None)
        assert profile.current() is None and profile.everybody() == [] and profile.card("cluno", "Zoe")["name"] == "Zoe"
        face = base64.b64encode(bytes(3 * profile.SIDE ** 2)).decode()
        ana, leo = profile.make(" Ana\n", face), profile.make("Leonardo da Vinci")
        assert (ana.name, leo.name) == ("Ana", "Leonardo da") and profile.find("ana").id == ana.id and profile.find("") is None
        for bad in ("", "  ", "ANA"):
            try:
                profile.make(bad)
                raise AssertionError(bad)
            except ValueError:
                pass
        profile.sign_in(ana)
        assert profile.current().id == ana.id
        os.environ["CLAUDIO_PROFILE"] = leo.id               # what the launcher says counts more
        assert profile.current().id == leo.id
        del os.environ["CLAUDIO_PROFILE"]
        card = profile.card("cluno")
        assert card == profile.clean(json.loads(json.dumps(card))) and (card["elo"], card["rated"], card["face"]) == (1000, 0, face)
        for rubbish in (None, [], {"id": "../../x", "name": "x" * 99, "elo": "much", "face": "AAAA"}, {"id": ana.id, "elo": float("nan"), "rated": True, "face": 7}):
            clean = profile.clean(rubbish)
            assert clean["id"] in ("", ana.id) and len(clean["name"]) <= 12 and clean["face"] == "" and clean["elo"] in (None, 1000) and clean["rated"] == 0
        assert profile.admit(card, [card], "Ana 2")["id"] == "", "the same profile in a second window is nobody else"

        # ELO
        assert abs(profile.expected(1000, 1000) - 0.5) < 1e-9 and abs(profile.expected(1400, 1000) - 10 / 11) < 1e-9

        def play(places, began=time.time() - 600, ranked=True, weight=1, game="cluno", stats=({}, {}, {})):
            cards = [profile.card(game, n) for n in ("Ana", "Leonardo da", "Guest")]
            people = [profile.player(c, p, 10 - p, **s) for c, p, s in zip(cards, places, stats)]
            return profile.match(game, "1", "Normal", began, people, ranked, weight), cards
        one, cards = play((1, 2))
        assert {p.name for p in profile.keep(one, cards)} == {"Ana", "Leonardo da"} and not profile.keep(one, cards), "once"
        assert ana.ratings("cluno") == [1000, 1020] and leo.ratings("cluno") == [1000, 980] and ana.ratings("claudiosurf") == [1000]
        two, cards = play((2, 1))
        assert two["players"][0]["elo"] == 1020
        profile.keep(two, cards)
        assert ana.ratings("cluno")[-1] < 1000 < leo.ratings("cluno")[-1], "who wins against the better one gets more"
        assert abs(ana.ratings("cluno")[-1] + leo.ratings("cluno")[-1] - 2000) < 0.1
        before = ana.ratings("cluno")
        for m, cards in (play((1, 2), ranked=False), play((1,)), play((2, 3, 1))[:1] + ([],), play((1, 1), weight=0)):
            profile.keep(m, cards)
        assert len(ana.ratings("cluno")) == len(before) + 2, "alone and together do not count"
        assert profile.change(1000, 0, play((1, 2))[0], 0) > profile.change(1000, 10, play((1, 2))[0], 0) > profile.change(1000, 10, play((1, 2), weight=0.5)[0], 0) > 0
        assert profile.change(1000, 0, play((1, 1), stats=({}, {}))[0], 0) < 1
        assert files.read_json(ana.folder / "profile.json", {})["elo"]["cluno"]["rated"] == len(ana.ratings("cluno")) - 1, "ClaudioWars reads it there"

        # what other PCs send, and lines that were cut off
        good = json.loads(json.dumps(one))
        assert profile.clean_match(good)["players"][0]["name"] == "Ana"
        odd = lambda **more: [dict(good["players"][0], **more)]
        for key, value in (("id", "x"), ("game", "chess"), ("players", []), ("players", [1]), ("when", "x"), ("when", float("inf")), ("weight", None), ("about", 3),
                           ("players", odd(score=float("nan"))), ("players", odd(stats=[1])), ("players", odd(place=float("inf")))):
            try:
                profile.clean_match(dict(good, **{key: value}))
                raise AssertionError(key)
            except profile.WRONG:
                pass
        kept = profile.clean_match(dict(good, when=10 ** 30, seconds=float("nan"), players=odd(stats={"a": float("nan"), "b": [1], "c" * 99: 2, "d": "x" * 99, "e": 1.5})))
        assert kept["players"][0]["stats"] == {"c" * 40: 2, "e": 1.5} and kept["when"] < time.time() + 1e5 and kept["seconds"] == 0
        profile._add(ana.folder / "matches.jsonl", dict(good, me=0, players=odd(score=float("nan"))))
        profile._add(ana.folder / "matches.jsonl", dict(good, me=1))
        profile._add(ana.folder / "matches.jsonl", dict(good, me=7))
        files.write_json(ana.folder / "people.json", {"x": 1, "0" * 16: {"name": "Bad", "face": "%%%"}, **ana.people()})
        assert ana.people()["0" * 16] == {"name": "Bad", "face": ""} and "x" not in ana.people()
        many = len(ana.matches())
        with open(ana.folder / "matches.jsonl", "ab") as out:
            out.write(b'{"half')
        profile.keep(play((1, 2), game="claudiosurf", stats=({"Blocks (%)": 80}, {"Blocks (%)": 60}))[0])
        profile.keep(play((1, 2), game="claudiosurf", stats=({"Blocks (%)": 90}, {"Blocks (%)": 70}))[0])
        assert len(ana.matches()) == many + 2 and ana.matches("claudiosurf")[0]["me"] == 0
        assert profile.numbers(ana, "claudiosurf") == [("Blocks (%)", 85, 90, 65)]
        copy = lambda: [m["id"] for f in pathlib.Path(place, "h").iterdir() for m in profile._lines(f)]
        assert len(copy()) == len(set(copy())) >= many + 2
        from_wars = dict(play((1, 2), game="claudiowars")[0], me=0)
        profile._add(ana.folder / "matches.jsonl", from_wars)
        profile.gather(), profile.gather()
        assert copy().count(from_wars["id"]) == 1, "matches of ClaudioWars get into the copy too"

        # hours and company
        noon = time.mktime((2026, 12, 30, 12, 30, 0, 0, 0, -1))  # a Wednesday
        zoe = profile.make("Zoe")
        zoe.played("cluno", noon, 3600)
        zoe.played("cluno", noon, 0)
        m = profile.match("cluno", "1", "Normal", noon + 60, [profile.player(zoe.card("cluno"), 1), profile.player(ana.card("cluno"), 2), profile.player(None, 3, bot=True)], True)
        m["seconds"] = 300.0
        profile.keep(m, [zoe.card("cluno"), ana.card("cluno"), None])
        assert profile.hours(zoe) == 3600, "the match is inside of the session"
        profile.keep(dict(m, id="0" * 16, when=int(noon) + 86400))
        assert profile.hours(zoe) == profile.hours(zoe, "cluno") == 3900 and profile.hours(zoe, "claudiosurf") == 0
        week = profile.clockwork(zoe)
        assert week[2][12] == week[2][13] == 1800 and sum(map(sum, week)) == 3600
        friend, = profile.company(zoe)
        assert (friend["name"], friend["matches"], friend["won"], friend["lost"], friend["face"]) == ("Ana", 2, 2, 0, face), "a picture, and no computers"
        assert profile.streak(zoe)[1] == 2 and profile.won(zoe.matches()[0]) is True and profile.won(ana.matches("cluno")[-1]) is False
        zoe.played("cluno", time.time() + 60, 60)
        assert profile.everybody()[0].id == zoe.id, "who played last comes first"
    del os.environ["CLAUDIO_PROFILES"], os.environ["CLAUDIO_HISTORY"]
    print("profiles: cards, matches, ELO, hours and company add up, and rubbish from outside stays outside")


def python():
    packs = sorted((ROOT / "common" / "runtime").glob("python-windows-*.zip"))
    assert len(packs) == start.PACKS
    names = [n for p in packs for n in zipfile.ZipFile(p).namelist()]
    assert len(names) == len(set(n.lower() for n in names)), "no part overwrites another one"
    for need in ("pythonw.exe", "DLLs/_sqlite3.pyd", "Lib/sqlite3/__init__.py", "Lib/site-packages/pygame/__init__.py", "Lib/site-packages/sdl2/__init__.py",
                 "Lib/site-packages/sdl2dll/dll/SDL2.dll", "Lib/site-packages/numpy/__init__.py", "Lib/site-packages/onnxruntime/__init__.py"):
        assert need in names, need
    assert max(p.stat().st_size for p in packs) < 25_000_000
    print("python: the three parts fit together")


def listening():
    try:
        import numpy as np
        from common import listen
        keys = listen.Keys(1)
    except ImportError as problem:
        return print("listening: left out,", problem)
    t = np.arange(3 * 44100) / 44100
    x = np.zeros(len(t), np.float32)
    for n, pitch in enumerate((45, 52, 57)):                 # A, E and A on a guitar, one after the other
        at = int((0.3 + 0.8 * n) * 44100)
        tone = sum(np.sin(2 * np.pi * k * 440 * 2 ** ((pitch - 69) / 12) * t) / k ** 2 for k in range(1, 6)) * np.exp(-2.5 * t) * 0.3
        x[at:] += tone[:len(x) - at].astype(np.float32)
    note, onset = keys.rolls(listen.halve(x))
    heard = [int(note[int((0.5 + 0.8 * n) * 22050 / listen.HOP)].argmax()) + 21 for n in range(3)]
    assert heard == [45, 52, 57], heard
    print("listening: three notes of a guitar are where they belong")


if __name__ == "__main__":
    saving(), meeting(), finding(), router(), lines(), profiles(), python(), listening()
