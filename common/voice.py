"""Talking to each other while playing. The same for all games in Python; ClaudioWars has its own in src/voice.gd.

Every PC records its microphone, packs the voice with Opus (common/opus.dll, about 3 KB a second) and hands it to the game,
which sends it through the connection it has anyway. The host passes it on, so nobody needs another port.

    talk = voice.Voice(send)        send(text): called from a thread of its own, 25 times a second while somebody speaks here
    talk.hear(who, text)            what came from another PC. who: anything that tells people apart
    talk.talking()                  who is heard at this moment, and ME if the own microphone sends
    talk.key("f4")                  F4: microphone on or off, F5: the voices of the others. Returns True if it was one of them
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

    def open(self, loud, others=False):
        """loud: dB of this packet. others: somebody else is heard now, and may come out of the loudspeakers into the microphone."""
        self.floor = min(loud, self.floor + 0.05) if loud > -95 else self.floor
        if loud > min(-26.0, max(-52.0, self.floor + 10)) + (6 if others else 0):
            self.hold = HOLD
            self.gain += max(-0.5, min(0.3, max(-10.0, min(MOST, LOUD - loud)) - self.gain))
        else:
            self.hold = max(0, self.hold - 1)
        return self.hold > 0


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
    others are heard. Both are remembered, for all games together."""

    def __init__(self, send):
        kept = read_json(_settings(), {})
        self.send, self.wanted, self.sound = send, kept.get("mic") is not False, kept.get("sound") is not False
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

    def talking(self):
        now = clock()
        found = {who for who, p in list(self._people.items()) if p.until > now}
        return found | {ME} if self._speaking > now else found

    def key(self, name):
        if name.lower() == "f4":
            self.wanted = not self.wanted
        elif name.lower() == "f5":
            self.sound = not self.sound
        else:
            return False
        try:
            write_json(_settings(), {"mic": self.wanted, "sound": self.sound})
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
        encoder, gate, before = Encoder(self.library), Gate(), collections.deque(maxlen=BEFORE)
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
                    if gate.open(level(room.raw) - was, heard):
                        for sound in (*before, room.raw):
                            packet = encoder.pack(sound)
                            if packet:
                                self.send(packet)
                        before.clear()
                        self._speaking = now + 0.2
                    else:
                        before.append(room.raw)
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
