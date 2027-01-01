"""Finds what is played in a recording: drum hits, the beat, and how likely every key of a piano is sounding.

Times are in seconds from the start of the song. A note is (start, length, pitch, strength): pitch is a MIDI number for
notes, and 0 kick, 1 snare, 2 hi-hat or cymbal for drum hits. What to make of the piano keys is up to each game: ClaudioSurf
wants one note at a time, Claudio Hero the whole chord.
"""
import pathlib

import numpy as np

RATE = 44100
KICK, SNARE, HAT = 0, 1, 2


# ------------------------------------------------------------------------------------ helpers
def halve(x):
    """44.1 kHz to 22.05 kHz, with a filter so that high notes do not fold back."""
    n = np.arange(-31, 32)
    taps = np.sinc(n * 0.47) * 0.47 * np.blackman(63)
    return np.convolve(x, (taps / taps.sum()).astype(np.float32), "same")[::2]


def _spectra(x, size, hop):
    """Yields blocks of magnitude spectra, centred on multiples of `hop`."""
    x = np.pad(x, (size // 2, size))
    window = np.hanning(size + 1)[:-1].astype(np.float32)
    count = (len(x) - size) // hop + 1
    frames = np.lib.stride_tricks.sliding_window_view(x, size)[::hop][:count]
    for first in range(0, count, 2048):
        yield np.abs(np.fft.rfft(frames[first:first + 2048] * window, axis=1)).astype(np.float32)


def _running(values, width, reduce):
    padded = np.pad(values, (width // 2, width - 1 - width // 2), mode="edge")
    return reduce(np.lib.stride_tricks.sliding_window_view(padded, width), axis=1)


def _peaks(curve, reach, threshold):
    """Positions that are the largest within `reach` on both sides and above `threshold`."""
    top = _running(curve, 2 * reach + 1, np.max)
    found = np.flatnonzero((curve >= top) & (curve > threshold))
    keep = []
    for i in found:
        if not keep or i - keep[-1] > reach:
            keep.append(i)
    return np.array(keep, int)


def sharpen(x, rate, times, reach=0.03):
    """Moves each start to where the sound rises most steeply, within `reach` seconds."""
    hop = max(1, int(rate * 0.001))
    per_second = rate / hop
    if len(x) < 20 * hop:
        return np.array(times, float)
    level = np.add.reduceat(x * x, np.arange(0, len(x) // hop * hop, hop))
    level = np.sqrt(np.convolve(level, np.ones(5) / 5, "same") / hop)
    rise = np.zeros_like(level)
    rise[4:-4] = level[8:] - level[:-8]           # change over 8 ms, centred
    out = []
    for t in times:
        a, b = max(0, int((t - reach) * per_second)), int((t + reach) * per_second) + 1
        part = rise[a:b]
        if len(part) == 0 or part.max() <= 0.02 * level[a:b + 40].max():
            out.append(t)                         # a soft start: trust the note finder
        else:
            steep = np.flatnonzero(part >= 0.7 * part.max())[0]
            out.append(max(0.0, (a + steep) / per_second))
    return np.array(out)


# ------------------------------------------------------------------------------------ drums
def drums(x):
    """Kicks are low, snares are in the middle with a burst of noise, hi-hats are high."""
    hop = 220
    edges = {"low": (30, 110), "body": (150, 420), "noise": (1800, 6500), "high": (8000, 16000)}
    freq = np.fft.rfftfreq(2048, 1 / RATE)
    picks = {k: (freq >= a) & (freq < b) for k, (a, b) in edges.items()}
    steps = np.geomspace(32, 16000, 33)
    cuts = np.unique(np.searchsorted(freq, steps))
    rows, bands = [], {k: [] for k in edges}
    for block in _spectra(x, 2048, hop):
        power = block ** 2
        for k, pick in picks.items():
            bands[k].append(power[:, pick].sum(axis=1))
        rows.append(np.add.reduceat(power, cuts, axis=1)[:, :-1])
    rows = np.concatenate(rows)
    rows = np.log1p(rows / (np.percentile(rows, 99, axis=0) * 0.002 + 1e-9))
    flux = np.zeros(len(rows))
    flux[3:] = np.maximum(0, rows[3:] - np.maximum(rows[:-3], rows[1:-2])).mean(axis=1)
    bands = {k: np.concatenate(v) for k, v in bands.items()}
    if len(flux) < 100 or flux.max() <= 1e-4:
        return []
    level = np.percentile(flux, 99.5)
    at = _peaks(flux, 7, np.maximum(_running(flux, 101, np.median) * 1.6 + 0.08 * level, 0.12 * level))
    if len(at) == 0:
        return []
    after = {k: np.array([v[i:i + 9].max() for i in at]) for k, v in bands.items()}
    before = {k: np.array([v[max(0, i - 14):max(1, i - 5)].min() for i in at]) for k, v in bands.items()}
    jump = {k: np.sqrt(np.maximum(0, after[k] - before[k])) for k in bands}
    scale = {k: max(np.percentile(jump[k], 95), 1e-9) for k in bands}
    low, body, noise, high = (jump[k] / scale[k] for k in ("low", "body", "noise", "high"))
    snare = np.sqrt(body * noise)
    kinds = np.where((low > 0.28) & (low > 0.9 * snare), KICK, np.where(snare > 0.22, SNARE, HAT))
    power = np.where(kinds == KICK, low, np.where(kinds == SNARE, snare, 0.55 * np.maximum(high, 0.6 * noise)))
    starts = sharpen(x, RATE, at * hop / RATE, 0.025)
    return [(float(t), 0.08, int(k), float(min(1, p))) for t, k, p in zip(starts, kinds, power) if p > 0.06]


# ------------------------------------------------------------------------------------ notes
FRAMES, OVERLAP, HOP, WINDOW, KEYS_RATE = 172, 30, 256, 43844, 22050
KEEP = 141                                      # frames used from each window, so windows line up exactly


class Keys:
    """Spotify's Basic Pitch, run through ONNX Runtime."""

    def __init__(self, threads=0):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.log_severity_level = 3
        path = pathlib.Path(__file__).parent / "data" / "basic_pitch.onnx"
        self.session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])

    def rolls(self, x):
        """How likely each of the 88 piano keys is sounding and starting, 86 times a second."""
        lead = OVERLAP // 2 * HOP
        x = np.concatenate([np.zeros(lead, np.float32), x.astype(np.float32)])
        windows = max(1, int(np.ceil((len(x) - lead) / (KEEP * HOP))))
        x = np.pad(x, (0, windows * KEEP * HOP + WINDOW - len(x)))
        note, onset = [], []
        for first in range(0, windows, 8):
            batch = np.stack([x[w * KEEP * HOP:][:WINDOW] for w in range(first, min(first + 8, windows))])
            got = self.session.run(["StatefulPartitionedCall:1", "StatefulPartitionedCall:2"],
                                   {"serving_default_input_2:0": batch[:, :, None]})
            for roll, parts in ((note, got[0]), (onset, got[1])):
                roll.append(parts[:, OVERLAP // 2:OVERLAP // 2 + KEEP].reshape(-1, 88))
        return np.concatenate(note), np.concatenate(onset)


# ------------------------------------------------------------------------------------ beat
def beat(tracks, seconds):
    """Beats and the starts of bars, from everything that was found. tracks: {name: notes}."""
    fps = 100
    size = int(seconds * fps) + 1
    curve = np.zeros(size + 20)
    for name, notes in tracks.items():
        weight = {"drums": 1.6, "bass": 1.0, "piano": 0.8, "other": 0.8, "vocals": 0.4, "guitar": 0.9}[name]
        for t, _, pitch, strength in notes:
            extra = 1.0 if name != "drums" else (1.2, 1.2, 0.6)[pitch]
            curve[min(size, int(round(t * fps)))] += weight * extra * (0.3 + strength)
    if curve.sum() == 0:
        step = 0.5
        times = np.arange(0, seconds, step)
        return {"tempo": 120.0, "beats": times.tolist(), "bars": times[::4].tolist()}
    kernel = np.exp(-0.5 * (np.arange(-6, 7) / 2.0) ** 2)
    curve = np.convolve(np.minimum(curve, 4), kernel, "same")
    centred = curve - curve.mean()
    spectrum = np.fft.rfft(centred, 2 * len(centred))
    match = np.fft.irfft(np.abs(spectrum) ** 2)[:400]
    lags = np.arange(27, 150)                                     # 40 to 222 beats a minute
    comb = match[lags] + 0.5 * match[2 * lags] + 0.25 * np.interp(3 * lags, np.arange(400), match, right=0)
    prior = np.exp(-0.5 * (np.log2(60 * fps / lags / 118) / 0.75) ** 2)
    lag = int(lags[np.argmax(np.maximum(comb, 0) * prior)])
    # Dynamic programming: the best chain of beats, each about one lag after the previous one
    score, back = curve.copy(), np.full(len(curve), -1)
    reach = np.arange(-2 * lag, -lag // 2)
    cost = -6 * np.log(-reach / lag) ** 2 * curve.std() * 2
    for t in range(len(curve)):
        previous = t + reach
        ok = previous >= 0
        if ok.any():
            options = score[previous[ok]] + cost[ok]
            k = int(np.argmax(options))
            if options[k] > 0:
                score[t] += options[k]
                back[t] = previous[ok][k]
    t = len(curve) - lag + int(np.argmax(score[-lag:]))
    chain = []
    while t >= 0:
        chain.append(t)
        t = back[t]
    beats = np.array(chain[::-1]) / fps
    if len(beats) < 8:
        beats = np.arange(beats[0] if len(beats) else 0, seconds, lag / fps)
    period = float((beats[-1] - beats[0]) / (len(beats) - 1))
    while beats[0] - period > 0.02:
        beats = np.insert(beats, 0, beats[0] - period)
    while beats[-1] + period < seconds:
        beats = np.append(beats, beats[-1] + period)
    # Which beat starts the bar: kicks and new bass notes fall there, snares do not
    accent = np.zeros(len(beats))
    for name, notes in tracks.items():
        for t, length, pitch, strength in notes:
            k = int(np.argmin(np.abs(beats - t)))
            if abs(beats[k] - t) < 0.18 * period:
                if name == "drums":
                    accent[k] += strength * (1.0, -0.9, 0.0)[pitch]
                else:
                    accent[k] += strength * min(1.5, length) * (0.8 if name == "bass" else 0.35)
    centred = accent - accent.mean()
    similar = {m: float((centred[m:] * centred[:-m]).mean()) for m in (3, 4)} if len(beats) > 24 else {3: 0, 4: 1}
    meter = 3 if similar[3] > 1.3 * max(similar[4], 1e-9) and similar[3] > 0.1 * centred.var() else 4
    phase = max(range(meter), key=lambda p: accent[p::meter].mean() + (0.4 * accent[p + 2::4].mean() if meter == 4 and len(beats) > p + 2 else 0))
    return {"tempo": round(60 / period, 1), "beats": beats.round(4).tolist(), "bars": beats[phase::meter].round(4).tolist(), "meter": meter}
