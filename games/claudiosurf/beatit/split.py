"""Splits a song into five instruments with Deezer's Spleeter, run through ONNX Runtime.

The wiring of the network ships with the game (data/spleeter5.onnx). Its weights are fetched
once from Deezer's own release on GitHub, checked, and rearranged next to a copy of the wiring.
"""
import contextlib
import hashlib
import io
import json
import os
import pathlib
import shutil
import tarfile

import numpy as np

from common import fetch
from . import paths
from .tfbundle import read_array, read_index

RATE = 44100
MODEL_URL = "https://github.com/deezer/spleeter/releases/download/v1.4.0/5stems.tar.gz"
MODEL_SIZE = 182803368
MODEL_SHA256 = "25a1e87eb5f75cc72a4d2d5467a0a50ac75f05611f877c278793742513cc7218"
FRAME, STEP = 4096, 1024          # sound window and hop, in samples
CHUNK, BINS = 512, 1536           # what the network looks at in one go
WINDOW = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(FRAME) / FRAME)).astype(np.float32)


def model_ready():
    return (paths.models() / "spleeter5.ok").exists()


def fetch_model(on_progress=lambda share, text: None, archive=None):
    """Downloads Spleeter's weights and prepares them. A copy of 5stems.tar.gz in the game folder skips the download."""
    folder = paths.models()
    folder.mkdir(parents=True, exist_ok=True)
    if model_ready():
        return
    own = paths.BASE / "5stems.tar.gz"
    archive = archive or (own if own.exists() else None)
    if archive is None:
        whole = folder / f"5stems.{os.getpid()}.tar.gz"                  # several songs may be analysed at once
        try:
            _download(whole, on_progress)
            _prepare(whole, folder, on_progress)
        finally:
            for file in (whole, folder / (whole.name + ".part")):
                with contextlib.suppress(OSError):
                    file.unlink(missing_ok=True)
    else:
        _prepare(archive, folder, on_progress)


def _download(target, on_progress):
    def tell(done, total):
        on_progress(0.9 * done / total, f"Getting Spleeter, only this once: {done / 1e6:.0f} of {total / 1e6:.0f} MB")
    try:
        fetch.get(MODEL_URL, target, MODEL_SIZE, MODEL_SHA256, tell)
    except OSError as problem:
        raise RuntimeError(f"Spleeter could not be downloaded. {problem}") from problem


def _prepare(archive, folder, on_progress):
    on_progress(0.92, "Checking Spleeter")
    digest = hashlib.sha256()
    with open(archive, "rb") as file:
        while block := file.read(1 << 20):
            digest.update(block)
    if digest.hexdigest() != MODEL_SHA256:
        raise RuntimeError("Spleeter's file is damaged. Add the song again to retry")
    on_progress(0.94, "Preparing Spleeter")
    data = pathlib.Path(__file__).parent / "data"
    plan = json.loads((data / "spleeter5.json").read_text())
    with tarfile.open(archive) as tar:
        members = {pathlib.PurePosixPath(m.name).name: m for m in tar.getmembers() if m.isfile()}
        index = read_index(tar.extractfile(members["model.index"]).read())
        source = io.BytesIO(tar.extractfile(members["model.data-00000-of-00001"]).read())
    temporary = folder / f"spleeter5.{os.getpid()}.bin"
    with open(temporary, "wb") as out:
        for item in plan["weights"]:
            array = read_array(source, index[item["name"]])
            if item["order"]:
                array = array.transpose(item["order"])
            assert out.tell() == item["offset"]
            out.write(np.ascontiguousarray(array).tobytes())
    shutil.copyfile(data / "spleeter5.onnx", folder / "spleeter5.onnx")
    paths.move(temporary, folder / "spleeter5.bin")
    (folder / "spleeter5.ok").write_text(MODEL_SHA256)
    on_progress(1.0, "Spleeter is ready")


class Splitter:
    def __init__(self, threads=0):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.log_severity_level = 3
        self.session = ort.InferenceSession(str(paths.models() / "spleeter5.onnx"), options, providers=["CPUExecutionProvider"])
        self.names = json.loads((pathlib.Path(__file__).parent / "data" / "spleeter5.json").read_text())["instruments"]

    def __call__(self, mix, on_progress=lambda share: None):
        """mix: (samples, 2) float32 at 44.1 kHz. Returns {instrument: (samples, 2) int16}."""
        total = len(mix)
        padded = np.concatenate([np.zeros((FRAME, 2), np.float32), mix, np.zeros((FRAME + STEP, 2), np.float32)])
        frames = 1 + (len(padded) - FRAME) // STEP
        out = {name: np.zeros((total, 2), np.int16) for name in self.names}
        tail = np.zeros((len(self.names), 2, FRAME - STEP), np.float32)   # overlap carried between chunks
        at = np.arange(FRAME)[None, :] + STEP * np.arange(CHUNK)[:, None]
        for first in range(0, frames, CHUNK):
            count = min(CHUNK, frames - first)
            pieces = padded[at[:count] + first * STEP].transpose(2, 0, 1)          # (2, frames, samples)
            spectrum = np.fft.rfft(pieces * WINDOW, axis=2).astype(np.complex64)   # (2, frames, 2049)
            loud = np.zeros((1, 2, CHUNK, BINS), np.float32)
            loud[0, :, :count] = np.abs(spectrum[:, :, :BINS])
            masks = self.session.run(["masks"], {"mix": loud})[0][0][:, :, :count]
            power = (masks * loud[0, :, :count]) ** 2
            power = (power + 2e-11) / (power.sum(axis=0) + 1e-10)
            top = power[..., BINS - 256:].mean(axis=3, keepdims=True)              # above 16.5 kHz: as just below
            for k, name in enumerate(self.names):
                mask = np.concatenate([power[k], np.broadcast_to(top[k], (2, count, FRAME // 2 + 1 - BINS))], axis=2)
                waves = np.fft.irfft(spectrum * mask, n=FRAME, axis=2).astype(np.float32) * (WINDOW / 1.5)
                line = np.zeros((2, count * STEP + FRAME - STEP), np.float32)
                line[:, :FRAME - STEP] = tail[k]
                quarter = FRAME // STEP
                for q in range(quarter):   # every fourth window fits end to end, so add them in four passes
                    group = waves[:, q::quarter]
                    if group.shape[1]:
                        line[:, q * STEP:q * STEP + group.shape[1] * FRAME] += group.reshape(2, -1)
                tail[k] = line[:, count * STEP:]
                start = first * STEP - FRAME
                a, b = max(0, start), min(total, start + count * STEP)
                if b > a:
                    out[name][a:b] = np.clip(line[:, a - start:b - start].T * 32767, -32768, 32767)
            on_progress(min(1.0, (first + count) / frames))
        return out
