"""The voice chat: two PCs made up, with sound files in place of microphone and loudspeakers, and what strangers may send.

    python tests/check_voice.py

Needs SDL3 and Opus. SDL itself can read a file as if it were a microphone, and write what would be heard into another one.
"""
import array
import base64
import math
import os
import pathlib
import random
import struct
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from common import voice

RATE = 48000                                                 # what SDL's driver for files uses, if nobody asks for another


def host_side():
    good = base64.b64encode(bytes(60)).decode()
    assert voice.fits(good)
    for bad in (None, 5, "", "a", "ñ" * 40, "a" * 5000, [good], {"a": 1}, good.encode()):
        assert not voice.fits(bad), bad
    limit = voice.Limit(32, 50)
    assert sum(limit.ok() for _ in range(500)) == 50, "a flood is cut"
    time.sleep(0.5)
    assert 14 <= sum(limit.ok() for _ in range(500)) <= 18


def codec():
    voice._Cards()                                           # says so if SDL3 is missing here
    library = voice._opus()
    pack, unpack = voice.Encoder(library), voice.Decoder(library)
    tone = lambda k: array.array("h", (int(9000 * math.sin((k * voice.FRAME + i) * 2 * math.pi * 300 / voice.RATE)) for i in range(voice.FRAME))).tobytes()
    sizes, loud = [], []
    for k in range(50):
        text = pack.pack(tone(k))
        assert voice.fits(text)
        sizes.append(len(text))
        sound = unpack.unpack(text)
        assert len(sound) == voice.FRAME * 2
        loud.append(voice.level(sound))
    assert abs(loud[-1] - voice.level(tone(0))) < 1.5, loud[-1]
    print("   {:.1f} KB a second".format(sum(sizes) / len(sizes) * 25 / 1000))
    r = random.Random(3)
    for _ in range(3000):                                    # whatever a stranger sends, nothing breaks
        unpack.unpack(base64.b64encode(r.randbytes(r.randint(1, 400))).decode())
    for bad in ("!!!!", "abc", "", "a" * 8000):
        assert unpack.unpack(bad) == b""
    pack.close()
    unpack.close()


def gate():
    r = random.Random(1)
    for room in (-70, -50, -40):
        g = voice.Gate()
        for _ in range(1500):
            g.open(room + r.uniform(-2, 2))
        opened = sum(g.open(room + r.uniform(-2, 2)) for _ in range(250))
        assert opened == 0, "a room of {} dB stays silent, {}".format(room, opened)
        assert g.open(room + 22), "a voice in it is heard"
        assert sum(g.open(room) for _ in range(30)) == voice.HOLD - 1, "and the end of a word is not cut"
    g = voice.Gate()
    for _ in range(600):
        g.open(-42)
        g.open(-32)
    assert 10 < g.gain <= voice.MOST, "a quiet voice is raised: {}".format(g.gain)


def clicks():
    """A made up voice and a made up mouse: the words stay, the clicks go."""
    r, n = random.Random(2), voice.FRAME
    room = lambda k: [r.gauss(0, 12) for _ in range(k * n)]

    def word(k):                                             # a throat at 130 Hz, as sharp as a voice
        return [v + 500 * sum(math.sin(2 * math.pi * 130 * h * i / voice.RATE) * 4 / h for h in range(1, 20)) for i, v in enumerate(room(k))]

    def click(sound, at):
        for i in range(700):
            sound[at + i] += 9000 * math.exp(-i / 90) * r.uniform(-1, 1)

    def run(sound, known=()):
        """-> [(number of the packet, sound)] that would be sent"""
        c, g, out, before = voice.Clicks(), voice.Gate(), [], []
        for k in range(len(sound) // n):
            packet = array.array("h", map(int, sound[k * n:k * n + n])).tobytes()
            found = c(packet, any(0 <= k - a // n < voice.Clicks.SOON / 0.04 for a in known))
            if found:
                before = (before + [(k - 1, found[0])])[-voice.BEFORE - 2:]
                if g.open(found[2], False, found[1]):
                    out += before
                    before = []
        return out
    sound, at = room(200), [30 * n + k * 5000 for k in range(25)]
    for a in at:
        click(sound, a)
    assert run(sound, at) == run(sound) == [], "a mouse alone is never sent"
    plain = room(40) + word(15) + room(40)
    with_click = list(plain)
    click(with_click, 57 * n)                                # after the word, while the gate is still open
    sent, clean = dict(run(with_click, [57 * n])), dict(run(plain))
    assert set(range(40, 55)) <= set(clean) and len(clean) < 32, sorted(clean)
    assert voice.level(sent[57]) < -55 < -35 < voice.level(array.array("h", map(int, with_click[57 * n:58 * n])).tobytes()), voice.level(sent[57])
    for k in range(42, 54):
        assert abs(voice.level(clean[k]) - voice.level(array.array("h", map(int, plain[k * n:k * n + n])).tobytes())) < 0.1, "words are not touched"
    start = time.perf_counter()
    run(plain)
    print("   {:.1f} ms of work for each 40 ms".format((time.perf_counter() - start) * 1000 / 95))


TALK = r'''
import os, sys, time, threading
sys.path.insert(0, sys.argv[1])
from common import voice
out = os.fdopen(os.dup(1), "w", buffering=1)
v = voice.Voice(lambda text: out.write("SAY " + text + "\n"), mouse="mouse" in sys.argv)
def read():
    for line in sys.stdin:
        v.hear("other", line.strip())
threading.Thread(target=read, daemon=True).start()
end, seen = time.time() + float(sys.argv[2]), set()
if "off" in sys.argv: v.key("f4")
while time.time() < end:
    seen |= v.talking()
    time.sleep(.01)
state = v.mic
v.close()
out.write("END %s %s\n" % (state, ",".join(sorted(seen))))
os._exit(0)
'''


def driver():
    """One PC speaks (silence, a tone, silence, a tone), the other one hears it."""
    with tempfile.TemporaryDirectory() as place:
        place = pathlib.Path(place)
        r, sound = random.Random(5), array.array("h")
        for second in range(8):                              # two channels, as the driver delivers them
            on = second in (2, 3, 6)
            for i in range(RATE):
                v = int((6000 * math.sin(i * 2 * math.pi * 440 / RATE) if on else 0) + r.randint(-20, 20))
                sound.extend((v, v))
        (place / "mic.raw").write_bytes(sound.tobytes())
        (place / "quiet.raw").write_bytes(bytes(RATE * 4 * 20))

        def pc(mic, heard, seconds, *more):
            env = dict(os.environ, SDL_AUDIO_DRIVER="disk", SDL_AUDIO_DISK_INPUT_FILE=str(place / mic), SDL_AUDIO_DISK_OUTPUT_FILE=str(place / heard),
                       LOCALAPPDATA=str(place / (heard + " settings")), HOME=str(place / heard[:3]))
            return subprocess.Popen([sys.executable, "-c", TALK, str(ROOT), str(seconds), *more], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        ana, leo = pc("mic.raw", "ana.raw", 7.5), pc("quiet.raw", "leo.raw", 9)
        said, told = 0, ""
        for line in ana.stdout:
            if line.startswith("SAY "):
                said += 1
                leo.stdin.write(line[4:])
                leo.stdin.flush()
            else:
                told = line.strip()
        assert told == "END on me", told
        told = leo.stdout.read().strip()
        assert told == "END on other", "the one in the quiet room only hears: " + told[:60]
        assert 60 <= said <= 110, "only the words are sent, not the silence: {}".format(said)
        found = array.array("h", (place / "leo.raw").read_bytes()[:])
        step = RATE // 10 * 2
        loud = [voice.level(found[k:k + step].tobytes()) > -40 for k in range(0, len(found) - step, step)]
        share = sum(loud) / 10
        assert 2.5 <= share <= 4.2, "seconds heard: {}".format(share)
        print("   {} packets said, {:.1f} s heard".format(said, share))
        off = pc("mic.raw", "off.raw", 4, "off")
        told = off.communicate()[0].strip()
        assert told == "END off", "nothing leaves a PC whose microphone is off: " + told[:60]
        kept = list(place.rglob("voice.json"))
        assert len(kept) == 1 and '"mic":false' in kept[0].read_text(), "the microphone stays off in the next game"


def without():
    """A PC without sound: the game goes on."""
    code = "import sys; sys.path.insert(0, sys.argv[1]); from common import voice; v = voice.Voice(print); v.hear(1, 'abcd'); print(v.mic, v.talking()); v.close()"
    env = dict(os.environ, SDL_AUDIO_DRIVER="nonsense")
    done = subprocess.run([sys.executable, "-c", code, str(ROOT)], env=env, capture_output=True, text=True, timeout=20)
    assert done.stdout.strip() in ("none set()", "off set()"), done


if __name__ == "__main__":
    for check in (host_side, codec, gate, clicks, without, driver):
        print(check.__name__)
        check()
    print("all good")
