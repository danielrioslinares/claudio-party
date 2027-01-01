"""Makes a song ready, as a program of its own so that the screen stays quick:

    python -m claudio.prepare FILE FOLDER

It prints one line of JSON for each step. guitar.flac, other.flac and rest.flac together are the whole song again.
"""
import json
import pathlib
import sys

import numpy as np

from . import listen, tab
from .paths import write

RATE = 44100


def tell(share, text, **more):
    print(json.dumps({"share": round(share, 3), "text": text, **more}), flush=True)


def load(path):
    """(2, samples) of float32 at 44.1 kHz."""
    import soundfile
    x, rate = soundfile.read(str(path), dtype="float32", always_2d=True)
    x = x.T[:2] if x.shape[1] > 1 else np.repeat(x.T, 2, 0)
    if rate != RATE:
        try:
            import julius
            import torch
            x = julius.resample_frac(torch.from_numpy(np.ascontiguousarray(x)), rate, RATE).numpy()
        except ImportError:
            at = np.arange(int(x.shape[1] * RATE / rate)) * rate / RATE
            x = np.stack([np.interp(at, np.arange(x.shape[1]), c) for c in x]).astype(np.float32)
    return x


def separate(x):
    """{"drums", "bass", "other", "vocals", "guitar", "piano"}, each like x."""
    import torch
    from demucs_infer.api import Separator
    long = x.shape[1]

    def step(info):
        if info["state"] == "end":
            tell(0.08 + 0.77 * min(1.0, (info["segment_offset"] + 5.8 * RATE) / long), "Taking the guitar out")

    tell(0.03, "Fetching the separation model, only the first time (about 55 MB)")
    engine = Separator("htdemucs_6s", shifts=0, callback=step)
    tell(0.08, "Taking the guitar out")
    _, parts = engine.separate_tensor(torch.from_numpy(np.ascontiguousarray(x)), RATE)
    return {name: part.cpu().numpy().astype(np.float32) for name, part in parts.items()}


def prepare(path, folder):
    import soundfile
    path, folder = pathlib.Path(path), pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    tell(0.01, "Reading the file")
    x = load(path)
    if x.shape[1] < RATE * 2:
        raise ValueError("This file is too short")
    problem = ""
    try:
        parts = separate(x)
    except Exception as e:                                       # without separation the rest still works
        parts, problem = None, f"The guitar could not be taken out: {e}"
    tell(0.86, "Writing the tracks")
    if parts:
        tracks = {"guitar": parts["guitar"], "other": parts["other"]}
        tracks["rest"] = x - tracks["guitar"] - tracks["other"]
    else:
        tracks = {"rest": x}
    peak = max(1.0, *(float(np.abs(t).max()) for t in tracks.values())) / 0.99
    for name, t in tracks.items():
        soundfile.write(str(folder / f"{name}.flac"), (t.T / peak * 32767).astype(np.int16), RATE)
    tell(0.89, "Listening to the guitar")
    find, mono = listen.NoteFinder(), lambda t: t.mean(0)
    if parts:
        heard = {"Guitar": find(mono(parts["guitar"]))}
        tell(0.92, "Listening to the guitar")
        heard["Guitar and similar"] = find(mono(parts["guitar"] + parts["other"]))
        tell(0.95, "Finding the beat")
        band = {"drums": listen.drums(mono(parts["drums"])), "bass": [n[:4] for n in find(mono(parts["bass"]), 28, 60, 0.45)]}
    else:
        heard = {"Guitar": find(mono(x))}
        tell(0.95, "Finding the beat")
        band = {"drums": listen.drums(mono(x))}
    band["guitar"] = [n[:4] for n in heard["Guitar"] if n[4] >= 0.5]
    seconds = x.shape[1] / RATE
    found = listen.beat(band, seconds)
    song = {"v": 1, "title": path.stem, "seconds": round(seconds, 3), "separated": bool(parts), "problem": problem, "heard": heard,
            "beats": found["beats"], "meter": found.get("meter", 4), "first": 0, "options": dict(tab.START)}
    if found["bars"]:
        song["first"] = int(np.argmin(np.abs(np.array(song["beats"]) - found["bars"][0]))) % song["meter"]
    if parts and len(heard["Guitar"]) < 12 < len(heard["Guitar and similar"]):
        song["options"]["source"] = "Guitar and similar"         # the guitar went to the wrong track
    tab.write(song)
    write(folder / "song.json", song)
    tell(1.0, "Ready", done=True, problem=problem)


if __name__ == "__main__":
    try:
        prepare(sys.argv[1], sys.argv[2])
    except Exception as e:
        tell(1.0, str(e) or type(e).__name__, failed=True)
        raise
