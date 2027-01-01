"""Which notes each separated instrument plays: one at a time, the one a listener would hum.

Drum hits, the beat and the ear itself (Basic Pitch) are in common/listen.py. Times are in seconds from the start of the song.
A note is (start, length, pitch, strength), where pitch is a MIDI number.
"""
import numpy as np

from common.listen import HOP, KEYS_RATE, Keys, beat, drums, halve, sharpen


class NoteFinder(Keys):
    def __call__(self, x44, role):
        x = halve(x44)
        loud = np.sqrt(np.mean(x ** 2)) if len(x) else 0
        if loud < 1e-4:
            return []
        note, onset = self.rolls(x)
        low, high = {"bass": (28, 60), "vocals": (40, 88), "piano": (33, 100), "other": (33, 96)}[role]
        a, b = low - 21, high - 21
        note, onset = note[:, a:b], onset[:, a:b].copy()
        heard = onset.copy()                          # before starts are inferred from sudden jumps
        jump = np.minimum(note[1:] - note[:-1], note[1:] - np.concatenate([note[:1], note[:-2]]))
        jump[jump < 0] = 0
        if jump.max() > 0:
            onset[1:] = np.maximum(onset[1:], jump * onset.max() / jump.max())
        threshold = {"bass": 0.45, "vocals": 0.4, "piano": 0.5, "other": 0.5}[role]
        peak = np.zeros_like(onset, bool)
        peak[1:-1] = (onset[1:-1] > onset[:-2]) & (onset[1:-1] >= onset[2:]) & (onset[1:-1] > threshold)
        found = []
        for i, p in zip(*np.nonzero(peak)):
            quiet = 0
            j = i + 1
            while j < len(note) and quiet < 9:
                quiet = quiet + 1 if note[j, p] < 0.3 else 0
                j += 1
            end = j - quiet
            if end - i >= 6:
                found.append((i, end, p + low, float(note[i:end, p].mean()), float(heard[max(0, i - 2):i + 3, p].max())))
        return self._simplify(found, x, role)

    @staticmethod
    def _simplify(found, x, role):
        """One note at a time: the one a listener would hum."""
        if not found:
            return []
        found.sort()
        step = HOP / KEYS_RATE
        # A low note smears in time, so the model hears several starts around the real one. Where
        # starts of one pitch crowd together, keep those at which the sound really gets louder.
        fine = np.sqrt(np.convolve(x ** 2, np.ones(110) / 110, "same")[::22] + 1e-12)      # every millisecond
        top = np.percentile(fine, 95)

        def attack(frame):
            at = int(frame * HOP / 22)
            now, past = fine[max(0, at - 10):at + 40], fine[max(0, at - 60):max(1, at - 4)]
            return max(0.0, float(now.max() - past.min())) / top if len(now) and len(past) else 0.0

        by_pitch = {}
        for item in found:
            by_pitch.setdefault(item[2], []).append((item, attack(item[0])))
        found = []
        for items in by_pitch.values():
            for item, force in items:
                rivals = [(f, o[4], o[0]) for o, f in items if o is not item and abs(o[0] - item[0]) <= 17]
                best = max((f for f, _, _ in rivals), default=0.0)
                if force >= max(0.12, 0.5 * best) or all((force + 0.3 * item[4], -item[0]) > (f + 0.3 * h, -t) for f, h, t in rivals):
                    found.append(item)
        found.sort()
        level = np.sqrt(np.convolve(x ** 2, np.ones(1024) / 1024, "same")[::HOP] + 1e-12)
        loud = np.percentile(level, 95)
        events, i = [], 0
        while i < len(found):
            j = i + 1
            while j < len(found) and found[j][0] - found[i][0] <= 5:
                j += 1
            group = found[i:j]
            best = max(g[3] for g in group)
            solid = [g for g in group if g[3] >= 0.6 * best]
            if role != "bass":                    # overtones sit an octave or more above a stronger note
                solid = [g for g in solid if not any(g[2] - h[2] in (12, 19, 24, 28, 31) and g[3] < 1.15 * h[3] for h in solid)] or solid
            pick = min(solid, key=lambda g: g[2]) if role == "bass" else (
                max(solid, key=lambda g: g[3]) if role == "vocals" else max(solid, key=lambda g: g[2]))
            start, end, pitch, sure, hit = pick
            here = level[start:start + 12].max() if start < len(level) else 0
            if here > loud * 0.03:
                strength = min(1.0, here / loud) * (0.5 + 0.5 * sure) * (1 + 0.15 * (len(solid) - 1))
                events.append([start * step, (end - start) * step, int(pitch), float(min(1, strength)), hit])
            i = j
        # The same pitch again without a fresh attack is still the same note
        joined = []
        for event in events:
            if joined:
                past = joined[-1]
                gap = event[0] - (past[0] + past[1])
                close = abs(event[2] - past[2]) <= (1 if role == "vocals" else 0)
                if close and gap < 0.05 and event[4] < 0.55 and event[0] - past[0] < 4:
                    past[1] = max(past[1], event[0] + event[1] - past[0])
                    past[3] = max(past[3], event[3])
                    continue
                if gap < 0:
                    past[1] = event[0] - past[0]
            joined.append(event)
        starts = sharpen(x, KEYS_RATE, [e[0] for e in joined], 0.035)
        return [(float(t), float(max(0.06, e[1] - (t - e[0]))), e[2], e[3]) for t, e in zip(starts, joined)]
