"""Writes an animated GIF. Our own code, so the game needs no other library."""
import struct
import numpy as np
import pygame as pg


def _palette(pixels):
    """Up to 256 colours that are close to all of these (n, 3), by cutting the box of colours where it is widest."""
    key = (pixels[:, 0].astype(np.int32) >> 3 << 10) | (pixels[:, 1].astype(np.int32) >> 3 << 5) | (pixels[:, 2].astype(np.int32) >> 3)
    n = np.bincount(key, minlength=32768)
    sums = np.stack([np.bincount(key, pixels[:, c], 32768) for c in range(3)], 1)
    used = np.flatnonzero(n)
    mean, n = sums[used] / n[used, None], n[used]
    boxes = [np.arange(len(used))]
    while len(boxes) < 256:
        wide = [(np.ptp(mean[b], axis=0).max() * n[b].sum() ** .25 if len(b) > 1 else 0) for b in boxes]
        i = int(np.argmax(wide))
        if not wide[i]:
            break
        b = boxes.pop(i)
        b = b[np.argsort(mean[b][:, np.argmax(np.ptp(mean[b], axis=0))], kind="stable")]
        cut = min(len(b) - 1, max(1, int(np.searchsorted(np.cumsum(n[b]), n[b].sum() / 2))))
        boxes += [b[:cut], b[cut:]]
    pal = np.array([np.average(mean[b], axis=0, weights=n[b]) for b in boxes])
    near = np.zeros(32768, np.uint8)             # the best colour for every cell of 8 x 8 x 8
    near[used] = np.argmin(((mean[:, None] - pal[None]) ** 2).sum(2), 1)
    return np.round(pal).astype(np.uint8), near


def _lzw(data):
    """The compression that GIF uses, with 8 bits per colour."""
    out, acc, bits = bytearray(), 256, 9         # starts with "clear the table"
    size, table, last = 9, {}, 258
    cur = data[0]
    for c in data[1:]:
        k = cur << 8 | c
        if k in table:
            cur = table[k]
            continue
        acc |= cur << bits
        bits += size
        table[k] = last
        last += 1
        if last > 1 << size:
            size += 1
        if last > 4095:
            acc |= 256 << bits
            bits += min(size, 12)
            size, table, last = 9, {}, 258
        cur = c
        if bits > 4000:
            n = bits // 8
            out += (acc & (1 << n * 8) - 1).to_bytes(n, "little")
            acc >>= n * 8
            bits -= n * 8
    acc |= cur << bits
    bits += size
    if last + 1 > 1 << size and size < 12:
        size += 1
    acc |= 257 << bits
    bits += size
    return bytes(out + acc.to_bytes(bits // 8 + 1, "little"))


def write(path, frames, ms):
    """frames: surfaces of the same size. It plays for ever."""
    w, h = frames[0].get_size()
    raw = [np.frombuffer(pg.image.tobytes(f, "RGB"), np.uint8).reshape(-1, 3) for f in frames]
    pal, near = _palette(np.concatenate(raw))
    full = np.zeros((256, 3), np.uint8)
    full[:len(pal)] = pal
    with open(path, "wb") as f:
        f.write(b"GIF89a" + struct.pack("<HHBBB", w, h, 0xF7, 0, 0) + full.tobytes() + b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00")
        for p in raw:
            p = p.astype(np.int32)
            data = _lzw(near[(p[:, 0] >> 3 << 10) | (p[:, 1] >> 3 << 5) | (p[:, 2] >> 3)].tolist())
            f.write(b"\x21\xf9\x04\x04" + struct.pack("<H", round(ms / 10)) + b"\x00\x00\x2c" + struct.pack("<HHHHB", 0, 0, w, h, 0) + b"\x08")
            for i in range(0, len(data), 255):
                f.write(bytes([len(data[i:i + 255])]) + data[i:i + 255])
            f.write(b"\x00")
        f.write(b"\x3b")
