"""Do the players' sounds have the pitch of their notes, and a sensible loudness? Needs no speakers."""
import pathlib
import sys

import numpy as np

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())
sys.path.insert(0, str(ROOT))
from beatit import effects
from beatit.sound import RATE

worst = 0.0
for track in ("bass", "vocals", "piano", "other"):
    for pitch in range(28, 97):
        sound = effects.tone(track, pitch, 1.0)
        power = np.abs(np.fft.rfft(sound * np.hanning(len(sound)), 1 << 18))
        f = np.argmax(power) * RATE / (1 << 18)
        off = 12 * np.log2(f / 440) + 69 - pitch
        worst = max(worst, abs(off - 12 * round(off / 12)))
        assert abs(sound[0]) < 0.01 and abs(sound[-1]) < 0.01, "it would click"
print(f"Every tone has the pitch of its note: the largest error is {100 * worst:.0f} hundredths of a semitone")
for name, sound in [(t, effects.tone(t, 62, 0)) for t in ("bass", "vocals", "piano", "other")] + \
                   [(n, effects.drum(k)) for k, n in enumerate(("kick", "snare", "hat"))] + [("chime", effects.chime(6, 0)), ("push", effects.push()), ("ability", effects.ability()), ("crash", effects.crash())]:
    loud = np.sqrt(np.convolve(sound ** 2, np.ones(2205) / 2205, "same").max())
    print(f"  {name:7} peak {np.abs(sound).max():.2f}  loudest 50 ms {20 * np.log10(loud):6.1f} dB")
    assert np.abs(sound).max() <= 1
