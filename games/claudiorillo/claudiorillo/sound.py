"""Short synthetic sounds, and the computer's own voice for the reveal."""
import hashlib, json, os, shutil, subprocess, sys, tempfile, threading
import numpy as np
import pygame as pg

NOTES = {"ok": [(660, .08), (880, .14)], "tick": [(1000, .03)], "start": [(440, .08), (550, .08), (660, .14)], "end": [(520, .1), (390, .18)],
         "join": [(520, .06), (700, .08)], "win": [(523, .1), (659, .1), (784, .1), (1047, .3)]}


# Windows: one hidden process turns every sentence into a sound file. Texts travel as data, never as part of the command.
SCRIPT = " ".join("""
Add-Type -AssemblyName System.Speech;
$items = ConvertFrom-Json $env:CLAUDIO_ITEMS;
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;
$voices = $s.GetInstalledVoices();
foreach ($i in $items) {
  try {
    $v = $voices | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq $i.lang } | Select-Object -First 1;
    if ($v) { $s.SelectVoice($v.VoiceInfo.Name) };
    $s.SetOutputToWaveFile($i.out + '.tmp');
    $s.Speak([string]$i.text);
    $s.SetOutputToNull();
    Move-Item -LiteralPath ($i.out + '.tmp') -Destination $i.out -Force
  } catch { }
}
""".split())


class Sound:
    """Voices are recorded to files beforehand, so a sentence can sound at the exact moment it appears."""

    def __init__(self):
        self.on, self.voice = True, True
        self.s, self.job, self.proc = {}, None, None
        self.tmp = tempfile.TemporaryDirectory(prefix="claudiorillo_", ignore_cleanup_errors=True)
        try:
            pg.mixer.init(44100, -16, 2, 512)
            for k, ns in NOTES.items():
                parts = []
                for f, d in ns:
                    t = np.arange(int(44100 * d)) / 44100
                    parts.append((np.sin(t * f * 6.283) + .3 * np.sin(t * f * 12.566)) * np.exp(-t * 5 / d) * np.minimum(1, t * 400))
                a = (np.concatenate(parts) * 6000).astype(np.int16)
                self.s[k] = pg.sndarray.make_sound(np.repeat(a[:, None], 2, 1).copy(order="C"))
            pg.mixer.set_reserved(1)
        except (pg.error, ValueError):
            pass                 # no sound card: play in silence

    def play(self, k):
        if self.on and k in self.s:
            self.s[k].play()

    # ------------------------------------------------------------ voice
    def file(self, text, lang):
        return os.path.join(self.tmp.name, hashlib.md5(f"{lang}|{text}".encode()).hexdigest() + ".wav")

    def prepare(self, items):
        """Record these [text, language] pairs in the background."""
        if not self.voice or not pg.mixer.get_init():
            return
        todo = [dict(text=x, lang=l, out=self.file(x, l)) for x, l in items if x and not os.path.exists(self.file(x, l))]
        if todo:
            before = self.job
            self.job = threading.Thread(target=self._record, args=(todo, before), daemon=True)
            self.job.start()

    def _record(self, todo, before):
        if before:
            before.join()
        try:
            if sys.platform == "win32":
                self._call(["powershell", "-NoProfile", "-NonInteractive", "-Command", SCRIPT],
                           env={**os.environ, "CLAUDIO_ITEMS": json.dumps(todo)}, creationflags=0x08000000)
                return
            for i in todo:
                if sys.platform == "darwin":
                    cmd = ["say", "-v", "Mónica" if i["lang"] == "es" else "Samantha", "--data-format=LEI16@22050", "-o", i["out"] + ".tmp.wav", "--", i["text"]]
                else:
                    exe = shutil.which("espeak-ng") or shutil.which("espeak")
                    if not exe:
                        return
                    cmd = [exe, "-v", i["lang"], "-w", i["out"] + ".tmp.wav", "--", i["text"]]
                self._call(cmd)
                if os.path.exists(i["out"] + ".tmp.wav"):
                    os.replace(i["out"] + ".tmp.wav", i["out"])
        except OSError:
            pass

    def _call(self, cmd, **kw):
        self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        self.proc.wait()

    def waiting(self, text, lang):
        """True while the recording of this sentence is still on its way."""
        return bool(self.voice and text and self.job and self.job.is_alive() and not os.path.exists(self.file(text, lang)))

    def speak(self, text, lang):
        """Starts the voice. Returns how many seconds it talks, or 0 if there is none."""
        p = self.file(text, lang)
        if self.voice and text and pg.mixer.get_init() and os.path.exists(p):
            try:
                s = pg.mixer.Sound(p)
                pg.mixer.Channel(0).play(s)
                loud = np.flatnonzero(np.abs(pg.sndarray.array(s).astype(np.int32)).max(1) > 300)      # recordings end in silence
                return s.get_length() * (loud[-1] + 1) / len(pg.sndarray.array(s)) if len(loud) else 0
            except (pg.error, ValueError):
                pass
        return 0

    def hush(self):
        if pg.mixer.get_init():
            pg.mixer.Channel(0).stop()

    def close(self):
        self.hush()
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
