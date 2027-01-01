"""Makes the three words of the deep voice, beatit/data/voices/*.ogg. Only needed to change them.

It needs   pip install kokoro-onnx soundfile scipy
and, in the current folder, kokoro-v1.0.onnx and voices-v1.0.bin from
https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0 (the model and its voices: Apache 2.0)
"""
import pathlib

import numpy as np
import soundfile
from kokoro_onnx import Kokoro
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt

RATE = 44100
WORDS = {"nice": ("nˈaɪs.", 0.85, 5), "sweet": ("swˈiːt.", 0.95, 4), "excellent": ("ˈɛksələnt.", 0.85, 5)}        # how it is said, speed, semitones down
OUT = pathlib.Path(__file__).resolve().parents[1] / "beatit" / "data" / "voices"


def say(model, sounds, speed, down):
    voice, rate = model.create(sounds, voice="bm_lewis", speed=speed, is_phonemes=True)
    voice = np.trim_zeros(np.where(np.abs(voice) < 0.004, 0, voice))
    voice = resample_poly(voice, round(RATE * 2 ** (down / 12) / 100), rate // 100)          # played slower, it gets deeper
    return voice / np.abs(voice).max()


def hall(voice, wet=0.30, length=1.9, tail=1.4):
    """Reverb: noise that dies away, without the lowest and the highest tones."""
    count = int(length * 2.2 * RATE)
    t = np.arange(count) / RATE
    room = np.random.default_rng(5).normal(0, 1, count) * 10 ** (-3 * t / length)
    room[:int(0.028 * RATE)] = 0
    room = sosfilt(butter(2, [180, 3800], "band", fs=RATE, output="sos"), room)
    room /= np.sqrt((room ** 2).sum())
    voice = np.concatenate([voice, np.zeros(int(tail * RATE))])
    voice = voice + 0.18 * sosfilt(butter(2, 180, fs=RATE, output="sos"), voice)
    echo = fftconvolve(voice, room)[:len(voice)]
    sound = voice + 2 * wet * echo * np.sqrt((voice ** 2).mean() / (echo ** 2).mean())
    end = int(0.4 * RATE)
    sound[-end:] *= np.linspace(1, 0, end) ** 2
    return (0.92 * sound / np.abs(sound).max()).astype("float32")


if __name__ == "__main__":
    model = Kokoro("kokoro-v1.0.onnx", "voices-v1.0.bin")
    OUT.mkdir(parents=True, exist_ok=True)
    for word, how in WORDS.items():
        soundfile.write(OUT / f"{word}.ogg", hall(say(model, *how)), RATE, format="OGG", subtype="VORBIS")
