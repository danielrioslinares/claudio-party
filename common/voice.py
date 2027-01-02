"""Talking to each other while playing. The same for all games in Python; ClaudioWars has its own in src/voice.gd.

Every PC records its microphone, packs the voice with Opus (common/opus.dll, about 3 KB a second) and hands it to the game,
which sends it through the connection it has anyway. The host passes it on, so nobody needs another port.

    talk = voice.Voice(send)        send(text): called from a thread of its own, 25 times a second while somebody speaks here
    talk.hear(who, text)            what came from another PC. who: anything that tells people apart
    talk.talking()                  who is heard at this moment, and ME if the own microphone sends
    talk.key("f4")                  F4: microphone on or off, F5: the voices of the others. Returns True if it was one of them
    talk.clicked()                  a button of the mouse went down or up. Only for a game that takes its clicks out of the voice:
                                    Voice(send, mouse=True), then talk.key("clicks") turns that on and off, and talk.clicks says if it is on
    talk.close()

A host only checks and passes on: fits(text), and one Limit for each person. That needs no sound card and no library.
The microphone is only open while there is a Voice and it is switched on. Nothing is recorded or kept anywhere.
"""
import array
import base64
import binascii
import collections
import ctypes as C
import ctypes.util
import math
import operator
import pathlib
import queue
import sys
import threading
import time

from .files import read_json, user_folder, write_json

ME = "me"
RATE, FRAME = 24000, 960                         # samples a second, and in one packet: 40 ms
LONGEST = 400                                    # bytes in one packet
BUFFER, LATE = 0.06, 0.4                         # seconds kept ready against gaps, and the most that may pile up
HOLD, BEFORE = 10, 2                             # packets that still go out after the last word, and from just before the first
LOUD, MOST = -20.0, 14.0                         # dB: how loud a voice should be, and how much a quiet one is raised at most
clock = time.monotonic


# ------------------------------------------------------------------------------------ for the host
def fits(text):
    """Is this a packet of voice, as far as one can tell without playing it?"""
    return isinstance(text, str) and 4 <= len(text) <= LONGEST * 4 // 3 + 4 and text.isascii()


class Limit:
    """Nobody can flood the others. One for each person who talks."""

    def __init__(self, each_second=32, at_once=50):
        self.rate, self.most, self.left, self.at = each_second, at_once, at_once, clock()

    def ok(self):
        now = clock()
        self.left = min(self.most, self.left + (now - self.at) * self.rate)
        self.at = now
        if self.left < 1:
            return False
        self.left -= 1
        return True


# ------------------------------------------------------------------------------------ Opus
def _opus():
    for name in (str(pathlib.Path(__file__).with_name("opus.dll")) if sys.platform == "win32" else None, C.util.find_library("opus"), "libopus.so.0"):
        if name:
            try:
                found = C.CDLL(name)
                break
            except OSError:
                continue
    else:
        raise OSError("Opus was not found")
    for name, result, *takes in (("opus_encoder_create", C.c_void_p, C.c_int, C.c_int, C.c_int, C.POINTER(C.c_int)),
                                 ("opus_encode", C.c_int, C.c_void_p, C.c_char_p, C.c_int, C.c_char_p, C.c_int),
                                 ("opus_encoder_destroy", None, C.c_void_p),
                                 ("opus_decoder_create", C.c_void_p, C.c_int, C.c_int, C.POINTER(C.c_int)),
                                 ("opus_decode", C.c_int, C.c_void_p, C.c_char_p, C.c_int, C.c_void_p, C.c_int, C.c_int),
                                 ("opus_decoder_destroy", None, C.c_void_p)):
        function = getattr(found, name)
        function.restype, function.argtypes = result, takes
    found.opus_encoder_ctl.restype = C.c_int                 # takes a changing number of arguments, so no types here
    return found


class Encoder:
    def __init__(self, library):
        self.library, wrong = library, C.c_int()
        self.place = library.opus_encoder_create(RATE, 1, 2048, C.byref(wrong))              # 2048: for voices
        if not self.place:
            raise OSError("Opus could not start")
        for what, value in ((4002, 24000), (4010, 5), (4024, 3001)):                         # bits a second, effort, "this is a voice"
            library.opus_encoder_ctl(C.c_void_p(self.place), C.c_int(what), C.c_int(value))
        self.out = C.create_string_buffer(LONGEST)

    def pack(self, sound):
        size = self.library.opus_encode(self.place, sound, FRAME, self.out, LONGEST)
        return base64.b64encode(self.out.raw[:size]).decode("ascii") if size > 0 else ""

    def close(self):
        self.library.opus_encoder_destroy(self.place)


class Decoder:
    ROOM = RATE * 120 // 1000                                # the longest packet that Opus knows

    def __init__(self, library):
        self.library, wrong = library, C.c_int()
        self.place = library.opus_decoder_create(RATE, 1, C.byref(wrong))
        if not self.place:
            raise OSError("Opus could not start")
        self.out = (C.c_int16 * self.ROOM)()

    def unpack(self, text):
        """The sound as bytes. Nothing if it is no voice."""
        try:
            data = base64.b64decode(text, validate=True)
        except (binascii.Error, ValueError):
            return b""
        if not 0 < len(data) <= LONGEST:
            return b""
        count = self.library.opus_decode(self.place, data, len(data), self.out, self.ROOM, 0)
        return C.string_at(self.out, count * 2) if count > 0 else b""

    def close(self):
        self.library.opus_decoder_destroy(self.place)


# ------------------------------------------------------------------------------------ is somebody speaking?
def level(sound):
    """How loud it is, in dB below the loudest possible."""
    samples = array.array("h", sound)
    return 10 * math.log10(sum(map(operator.mul, samples, samples)) / max(1, len(samples)) / 32768 ** 2 + 1e-10)


class Gate:
    """Opens when somebody speaks, and stays shut for the hum of the room. It learns how loud the room is."""

    def __init__(self):
        self.floor, self.hold, self.gain = -60.0, 0, 0.0     # gain: dB that this voice is raised by

    def open(self, loud, others=False, voice=True):
        """loud: dB of this packet. others: somebody else is heard now, and may come out of the loudspeakers into the microphone.
        voice: whether it sounds like one, if that is known."""
        self.floor = min(loud, self.floor + 0.05) if loud > -95 else self.floor
        if voice and loud > min(-26.0, max(-52.0, self.floor + 10)) + (6 if others else 0):
            self.hold = HOLD
            self.gain += max(-0.5, min(0.3, max(-10.0, min(MOST, LOUD - loud)) - self.gain))
        else:
            self.hold = max(0, self.hold - 1)
        return self.hold > 0


# ------------------------------------------------------------------------------------ the mouse is not a voice
class Clicks:
    """Takes the clicks of the mouse out of what the microphone hears. In Cluno they would tell everybody who is cheating.

    Two things: only what sounds like a voice may open the gate, and a click close to words is made as quiet as what is around
    it. That second part only works in the moment after a button of the mouse moved (the game says so), so words stay as they are.
    It has to see what comes next, so everything leaves one packet (40 ms) later."""
    PART = FRAME // 16                                       # 2.5 ms, a click is a few of them
    SPLIT = 1 - math.exp(-2 * math.pi * 900 / RATE)          # below 900 Hz is most of a voice, above it most of a click
    SOON = 0.35                                              # a click is heard at most so many seconds after the game knows of it

    def __init__(self):
        self.low = self.slow = self.hum = 0.0
        self.sure = False
        self.past, self.next, self.tail = [[], []], None, array.array("f")

    def voiced(self, sound):
        """Does it swing as regularly as a voice, 80 to 400 times a second? From 0 to 1."""
        few = array.array("h", sound)
        few = array.array("f", map(operator.add, few[::6], few[3::6]))                 # 4000 a second are enough for that
        for i, v in enumerate(few):                          # without the hum of the mains, which is as regular
            self.hum += 0.25 * (v - self.hum)
            few[i] = v - self.hum
        both = self.tail + few if len(self.tail) else few
        self.tail = few
        mean = sum(both) / len(both)
        both = [v - mean for v in both]
        whole, best = sum(map(operator.mul, both, both)), 0.0
        if whole < len(both) * 400:
            return 0.0
        for lag in range(10, 51):
            a, b = both[lag:], both[:-lag]
            size = sum(map(operator.mul, a, a)) * sum(map(operator.mul, b, b))
            best = max(best, sum(map(operator.mul, a, b)) / math.sqrt(size)) if size > 0 else best
        return best

    def split(self, sound):
        """The low and the high half of a packet, and how strong each of them is, part by part."""
        low, high, a, b, split = [], [], self.low, self.slow, self.SPLIT
        for v in array.array("h", sound):
            a += split * (v - a)
            b += split * (a - b)
            low.append(b)
            high.append(v - b)
        self.low, self.slow = a, b
        power = [[sum(map(operator.mul, q, q)) / self.PART + 1 for q in (half[i:i + self.PART] for i in range(0, FRAME, self.PART))] for half in (low, high)]
        return low, high, power

    def __call__(self, sound, clicked):
        """One packet goes in, and the one before comes out: (sound, is it a voice?, how loud it was). Nothing for
        the first one.
        clicked: a button of the mouse has just moved."""
        power_of_all = self.split(sound)
        parts = sorted(map(operator.add, *power_of_all[2]))
        even = parts[3] * 250 > parts[-1]                    # a click is loud and then gone, a voice stays
        sure, self.sure = self.sure, even and self.voiced(sound) > 0.6
        voice = self.sure and (sure or not clicked)          # a knock on the table swings too, but not for long
        now, self.next = self.next, (*power_of_all, voice, clicked, level(sound))
        if now is None:
            return None
        low, high, power, voice, clicked, loud = now
        clicked = clicked or self.next[4]
        if clicked:
            halves = []
            for which, half in enumerate((low, high)):
                if which == 0 and (voice or self.next[3]):   # the low half of a word stays, a click hardly has one
                    halves.append(half)
                    continue
                around = sorted(self.past[which] + power[which] + self.next[2][which])
                usual = around[len(around) // (2 if voice else 4)]
                gains = [min(1.0, math.sqrt(usual * 2 / p)) for p in power[which]]
                gains = [min(gains[max(0, i - 1):i + 2]) for i in range(16)]
                out = []
                for i, gain in enumerate(gains):
                    out.extend(v * gain for v in half[i * self.PART:(i + 1) * self.PART])
                halves.append(out)
            low, high = halves
        self.past = [(self.past[w] + power[w])[-32:] for w in (0, 1)]
        return array.array("h", (max(-32768, min(32767, int(a + b))) for a, b in zip(low, high))).tobytes(), voice, loud


# ------------------------------------------------------------------------------------ the sound card
class _Cards:
    """The parts of SDL3 that are needed: a microphone, and one line to the loudspeakers for each person."""
    SPEAKERS, MICROPHONE, AUDIO, S16 = 0xFFFFFFFF, 0xFFFFFFFE, 0x10, 0x8010

    def __init__(self):
        from . import sdl3
        link, ptr, u32 = sdl3.link, C.c_void_p, C.c_uint32
        spec = C.POINTER(sdl3.AudioSpec)
        self.start = link("InitSubSystem", C.c_bool, u32)
        self.end = link("QuitSubSystem", None, u32)
        self.open = link("OpenAudioDevice", u32, u32, spec)
        self.close = link("CloseAudioDevice", None, u32)
        self.create = link("CreateAudioStream", ptr, spec, spec)
        self.destroy = link("DestroyAudioStream", None, ptr)
        self.bind = link("BindAudioStream", C.c_bool, u32, ptr)
        self.put = link("PutAudioStreamData", C.c_bool, ptr, ptr, C.c_int)
        self.get = link("GetAudioStreamData", C.c_int, ptr, ptr, C.c_int)
        self.ready = link("GetAudioStreamAvailable", C.c_int, ptr)
        self.queued = link("GetAudioStreamQueued", C.c_int, ptr)
        self.clear = link("ClearAudioStream", C.c_bool, ptr)
        self.gain = link("SetAudioStreamGain", C.c_bool, ptr, C.c_float)
        self.spec = sdl3.AudioSpec(self.S16, 1, RATE)

    def stream(self, device):
        stream = self.create(C.byref(self.spec), C.byref(self.spec))
        if stream and not self.bind(device, stream):         # SDL now sets the side of the sound card by itself
            self.destroy(stream)
            return None
        return stream


class _Person:
    """Somebody who talks at another PC."""

    def __init__(self, decoder, stream):
        self.decoder, self.stream, self.until = decoder, stream, 0.0


# ------------------------------------------------------------------------------------ what the games use
def _settings():
    return user_folder("ClaudioParty") / "voice.json"


class Voice:
    """mic: "on", "off", or "none" if there is no microphone or Windows does not let the game use it. sound: whether the
    others are heard. Both are remembered, for all games together, and so is clicks: whether those of the mouse are taken out."""

    def __init__(self, send, mouse=False):
        kept = read_json(_settings(), {})
        self.send, self.wanted, self.sound = send, kept.get("mic") is not False, kept.get("sound") is not False
        self.clicks, self.mouse, self._clicked = kept.get("clicks") is not False, mouse, -99.0
        self.missing, self.alive, self._speaking = False, True, 0.0
        self._inbox, self._people = queue.Queue(400), {}
        self.cards = self.library = self.thread = None
        try:
            self.cards, self.library = _Cards(), _opus()
            if not self.cards.start(_Cards.AUDIO):
                raise OSError("no sound")
        except (OSError, AttributeError):                    # no library or no sound card: the game goes on without voices
            self.cards, self.missing = None, True
            return
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    @property
    def mic(self):
        return "off" if not self.wanted else "none" if self.missing else "on"

    def hear(self, who, text, loud=1.0):
        """loud: from 0 to 1."""
        if self.cards and self.alive and self.sound and fits(text):
            try:
                self._inbox.put_nowait((who, text, loud))
            except queue.Full:
                pass

    def clicked(self):
        self._clicked = clock()

    def talking(self):
        now = clock()
        found = {who for who, p in list(self._people.items()) if p.until > now}
        return found | {ME} if self._speaking > now else found

    def key(self, name):
        if name.lower() == "f4":
            self.wanted = not self.wanted
        elif name.lower() == "f5":
            self.sound = not self.sound
        elif name == "clicks":
            self.clicks = not self.clicks
        else:
            return False
        try:
            write_json(_settings(), {"mic": self.wanted, "sound": self.sound, "clicks": self.clicks})
        except OSError:
            pass
        return True

    def close(self):
        self.alive = False
        if self.thread:
            self.thread.join(3)
            self.thread = None

    # ---- the thread
    def _run(self):
        cards, mic, line, speakers = self.cards, 0, None, 0
        encoder, gate, before = Encoder(self.library), Gate(), collections.deque(maxlen=BEFORE + 1)
        clicks = None
        room, size, tried = C.create_string_buffer(FRAME * 2), FRAME * 2, -99.0
        try:
            while self.alive:
                now = clock()
                if self.wanted and not mic and now - tried > 4:                  # it may be plugged in later
                    tried = now
                    mic = cards.open(_Cards.MICROPHONE, None)
                    line = cards.stream(mic) if mic else None
                    if mic and not line:
                        cards.close(mic)
                        mic = 0
                    self.missing = not mic
                    if line:
                        cards.gain(line, 10 ** (gate.gain / 20))
                elif mic and not self.wanted:                                    # switched off means closed, so Windows shows it too
                    cards.destroy(line)
                    cards.close(mic)
                    mic, line, gate.hold, self._speaking, tried = 0, None, 0, 0.0, -99.0
                    before.clear()
                    clicks = None
                while line and cards.ready(line) >= size:
                    if cards.ready(line) > RATE * 2:                             # the PC was busy or asleep: that is the past
                        cards.clear(line)
                        break
                    got = cards.get(line, room, size)
                    if got < size:
                        if got < 0:                                              # the microphone is gone
                            cards.destroy(line)
                            cards.close(mic)
                            mic, line, self.missing = 0, None, True
                        break
                    was, heard = gate.gain, any(p.until > now for p in self._people.values())
                    if self.mouse and self.clicks:
                        clicks = clicks or Clicks()
                        found = clicks(room.raw, now - self._clicked < Clicks.SOON)
                        if not found:
                            continue
                        said, is_voice, loud = found
                    else:
                        clicks, said, is_voice, loud = None, room.raw, True, level(room.raw)
                        while len(before) > BEFORE:          # one more only with the filter, which is sure of a voice a bit later
                            before.popleft()
                    if gate.open(loud - was, heard, is_voice):
                        for sound in (*before, said):
                            packet = encoder.pack(sound)
                            if packet:
                                self.send(packet)
                        before.clear()
                        self._speaking = now + 0.2
                    else:
                        before.append(said)
                    if gate.gain != was:
                        cards.gain(line, 10 ** (gate.gain / 20))
                try:
                    who, text, loud = self._inbox.get(timeout=0.01)
                except queue.Empty:
                    continue
                if not speakers:
                    speakers = cards.open(_Cards.SPEAKERS, None)
                if speakers and self.sound:
                    self._play(speakers, who, text, loud)
        finally:
            for person in self._people.values():
                cards.destroy(person.stream)
                person.decoder.close()
            self._people = {}
            if line:
                cards.destroy(line)
            for device in (mic, speakers):
                if device:
                    cards.close(device)
            encoder.close()
            cards.end(_Cards.AUDIO)

    def _play(self, speakers, who, text, loud):
        cards, person = self.cards, self._people.get(who)
        if not person:
            if len(self._people) >= 64:
                return
            stream = cards.stream(speakers)
            if not stream:
                return
            person = self._people[who] = _Person(Decoder(self.library), stream)
        sound = person.decoder.unpack(text)
        if not sound:
            return
        waiting = cards.queued(person.stream) / 2 / RATE
        if waiting > LATE:                                   # after a hiccup of the network: rather lose a word than stay behind
            cards.clear(person.stream)
            waiting = 0.0
        if waiting < 0.005:
            quiet = bytes(int(BUFFER * RATE) * 2)
            cards.put(person.stream, quiet, len(quiet))
            waiting = BUFFER
        cards.gain(person.stream, max(0.0, min(1.0, loud)))
        cards.put(person.stream, sound, len(sound))
        person.until = clock() + waiting + len(sound) / 2 / RATE + 0.1
