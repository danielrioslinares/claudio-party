"""A small made-up song whose notes are known exactly, to measure the analysis against."""
import numpy as np

RATE = 44100


def _env(n, attack, decay):
    t = np.arange(n) / RATE
    return np.minimum(1, t / attack) * np.exp(-t / decay)


def _tone(midi, seconds, harmonics, attack, decay, vibrato=0.0):
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    f = 440 * 2 ** ((midi - 69) / 12)
    phase = 2 * np.pi * f * t + vibrato * np.sin(2 * np.pi * 5.5 * t) * np.minimum(1, t / 0.25)
    wave = sum(a * np.sin(k * phase) for k, a in enumerate(harmonics, 1) if k * f < 16000)
    release = np.minimum(1, (n - np.arange(n)) / (0.02 * RATE))
    return wave * _env(n, attack, decay) * release


def song(bars=16, bpm=112, seed=3):
    rng = np.random.default_rng(seed)
    beat = 60 / bpm
    seconds = bars * 4 * beat + 2
    total = int(seconds * RATE)
    tracks = {k: np.zeros(total) for k in ("drums", "bass", "piano", "vocals")}
    truth = {k: [] for k in tracks}

    def put(track, time, wave, gain, pitch, length):
        time += rng.normal(0, 0.004)          # people do not play exactly on the grid
        a = max(0, int(time * RATE))
        b = min(total, a + len(wave))
        tracks[track][a:b] += gain * wave[:b - a]
        truth[track].append((a / RATE, length, pitch, gain))

    noise = lambda s: rng.normal(size=int(s * RATE))
    chords = [(45, 60, 64, 69), (41, 57, 60, 65), (48, 60, 64, 67), (43, 59, 62, 67)]
    tune = [69, 72, 74, 76, 74, 72, 71, 67]
    for bar in range(bars):
        t0 = 0.5 + bar * 4 * beat
        root, *triad = chords[bar % 4]
        for eighth in range(8):
            t = t0 + eighth * beat / 2
            if eighth in (0, 4) or (eighth == 5 and bar % 2):
                n = int(0.25 * RATE)
                f = 48 + 90 * np.exp(-np.arange(n) / RATE / 0.03)
                kick = np.sin(2 * np.pi * np.cumsum(f) / RATE) * _env(n, 0.001, 0.09)
                put("drums", t, kick, 0.9, 0, 0.1)
            if eighth in (2, 6):
                n = int(0.2 * RATE)
                hiss = np.convolve(noise(0.2), [1, -0.6], "same") * _env(n, 0.001, 0.05)
                body = np.sin(2 * np.pi * 195 * np.arange(n) / RATE) * _env(n, 0.001, 0.06)
                put("drums", t, 0.35 * hiss + 0.6 * body, 0.7, 1, 0.1)
            if eighth % 2:
                hiss = noise(0.06)
                hiss = hiss - np.convolve(hiss, np.ones(6) / 6, "same")
                put("drums", t, hiss * _env(len(hiss), 0.001, 0.015), 0.25, 2, 0.05)
            if eighth in (0, 3, 6):
                length = beat * (1.4 if eighth < 6 else 0.9)
                pitch = root - 12 + (0, 7, 12)[(eighth // 3) % 3]
                put("bass", t, _tone(pitch, length, [1, .6, .35, .2, .1], 0.004, 0.7), 0.35, pitch, length)
            if eighth in (0, 4) and bar >= 2:
                chord = sum(_tone(p, beat * 1.8, [1, .5, .3, .2, .12, .06], 0.003, 0.6) for p in triad)
                put("piano", t, chord, 0.11, max(triad), beat * 1.8)
        if bar % 8 >= 4:
            for k, (pos, length) in enumerate(((0, 1.0), (1, 0.5), (1.5, 0.5), (2, 1.8))):
                pitch = tune[(bar * 4 + k) % 8]
                wave = _tone(pitch, length * beat * 0.95, [1, .9, .8, .55, .35, .25, .15, .1], 0.03, 5, 0.35)
                put("vocals", t0 + pos * beat, wave, 0.16, pitch, length * beat * 0.95)
    stereo = {k: np.repeat(v[:, None], 2, 1).astype(np.float32) for k, v in tracks.items()}
    mix = sum(stereo.values())
    peak = np.abs(mix).max() / 0.9
    beats = [0.5 + i * beat for i in range(bars * 4)]
    return mix / peak, {k: v / peak for k, v in stereo.items()}, truth, beats
