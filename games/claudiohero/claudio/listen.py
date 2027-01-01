"""Which notes a guitar plays: all notes of a chord stay.

Drum hits, the beat and the ear itself (Basic Pitch) are in common/listen.py. Times are in seconds from the start of the song.
"""
import numpy as np

from common.listen import HOP, KEYS_RATE, Keys, beat, drums, halve, sharpen


class NoteFinder(Keys):
    def __call__(self, x44, low=38, high=88, sure=0.35):
        """[start, length, pitch, strength, sure] of every note. x44: one channel at 44.1 kHz."""
        x = halve(x44)
        if not len(x) or np.sqrt(np.mean(x ** 2)) < 1e-4:
            return []
        note, onset = self.rolls(x)
        a, b = low - 21, high - 21 + 1
        note, onset = note[:, a:b], onset[:, a:b]
        peak = np.zeros_like(onset, bool)
        peak[1:-1] = (onset[1:-1] > onset[:-2]) & (onset[1:-1] >= onset[2:]) & (onset[1:-1] > sure)
        found, step = [], HOP / KEYS_RATE
        level = np.sqrt(np.convolve(x ** 2, np.ones(1024) / 1024, "same")[::HOP] + 1e-12)
        loud = np.percentile(level, 95)
        for p in range(peak.shape[1]):
            starts = np.flatnonzero(peak[:, p])
            for k, i in enumerate(starts):
                stop = starts[k + 1] if k + 1 < len(starts) else len(note)     # the same note again ends this one
                j, quiet = i + 1, 0
                while j < stop and quiet < 11:
                    quiet = quiet + 1 if note[j, p] < 0.3 else 0
                    j += 1
                end = j - quiet
                here = level[i:i + 12].max() if i < len(level) else 0
                if end - i >= 6 and here > 0.04 * loud:
                    force = float(note[i:end, p].mean()) * (0.4 + 0.6 * min(1.0, here / loud))
                    found.append([i * step, (end - i) * step, p + low, force, float(onset[i, p])])
        found.sort()
        # Overtones: much weaker than a lower note that starts with them
        kept = [n for k, n in enumerate(found) if not any(n[2] - m[2] in (12, 19, 24, 28) and abs(n[0] - m[0]) < 0.05 and n[3] < 0.35 * m[3] for m in found[max(0, k - 12):k + 12])]
        # A note that rings on seems to start again for a moment when another one starts: that is still the first one
        last, real = {}, []
        for k, n in enumerate(kept):
            past = last.get(n[2])
            if past and n[1] < 0.17 and n[0] - (past[0] + past[1]) < 0.07 and any(m is not n and m[2] != n[2] and abs(m[0] - n[0]) < 0.06 and m[1] > n[1] for m in kept[max(0, k - 10):k + 10]):
                past[1] = max(past[1], n[0] + n[1] - past[0])
                continue
            last[n[2]] = n
            real.append(n)
        kept = real
        exact = sharpen(x, KEYS_RATE, [n[0] for n in kept], 0.03)
        return [[round(float(t), 4), round(max(0.06, n[1] - (float(t) - n[0])), 4), n[2], round(n[3], 3), round(n[4], 3)] for t, n in zip(exact, kept)]
