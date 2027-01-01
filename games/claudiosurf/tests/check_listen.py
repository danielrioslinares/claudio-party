"""Measures the analysis on a made-up song with known notes: once on clean tracks, once after the split."""
import pathlib
import sys
import time

import numpy as np

sys.path.insert(0, str(next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from beatit import listen, split
from synth import song

mix, clean, truth, true_beats = song()


def compare(found, real, window=0.05):
    found, used, errors, right = sorted(found), set(), [], 0
    for t, _, pitch, _ in real:
        near = [(abs(f[0] - t), k) for k, f in enumerate(found) if k not in used and abs(f[0] - t) < window]
        if near:
            _, k = min(near)
            used.add(k)
            errors.append(found[k][0] - t)
            right += found[k][2] == pitch
    hit = len(errors)
    precision, recall = hit / max(1, len(found)), hit / max(1, len(real))
    errors = np.array(errors or [0]) * 1000
    return (f"{len(real):3} real, {len(found):3} found | found of real {recall:4.0%}, real of found {precision:4.0%}, right pitch {right / max(1, hit):4.0%}"
            f" | timing {np.median(errors):+5.1f} ms middle, {np.percentile(np.abs(errors), 90):4.1f} ms for 90 %")


finder = listen.NoteFinder(2)
for label, tracks in (("clean tracks", clean), ("after the split", None)):
    if tracks is None:
        parts = split.Splitter(2)(mix)
        tracks = {k: v.astype(np.float32) / 32767 for k, v in parts.items()}
    print(label)
    notes = {}
    for name, x in tracks.items():
        begin = time.time()
        mono = x.mean(axis=1)
        notes[name] = listen.drums(mono) if name == "drums" else finder(mono, name)
        if name in truth:
            print(f"  {name:7} {compare(notes[name], truth[name])}  ({time.time() - begin:.1f} s)")
        else:
            print(f"  {name:7} nothing should be here: {len(notes[name])} found")
    result = listen.beat(notes, len(mix) / 44100)
    beats = np.array(result["beats"])
    off = np.array([beats[np.argmin(np.abs(beats - b))] - b for b in true_beats]) * 1000
    first = np.array(result["bars"])
    bar_ok = np.mean([np.abs(first - b).min() < 0.06 for b in true_beats[::4]])
    print(f"  beat    tempo {result['tempo']} (really 112), beats off by {np.median(np.abs(off)):.0f} ms, bar starts right {bar_ok:.0%}")
