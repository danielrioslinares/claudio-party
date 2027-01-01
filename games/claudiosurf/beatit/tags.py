"""Title and artist of an .mp3, from its ID3 tag, or from the file name when there is none."""
import pathlib
import re


def _text(data):
    if not data:
        return ""
    kind, body = data[0], data[1:]
    codec = {0: "latin-1", 1: "utf-16", 2: "utf-16-be", 3: "utf-8"}.get(kind, "latin-1")
    return body.decode(codec, "replace").replace("\ufeff", "").split("\0")[0].strip()


def _size(b):
    return (b[0] & 127) << 21 | (b[1] & 127) << 14 | (b[2] & 127) << 7 | b[3] & 127


def _id3(path):
    found = {}
    with open(path, "rb") as file:
        head = file.read(10)
        if head[:3] == b"ID3":
            version, body = head[3], file.read(min(_size(head[6:10]), 4 << 20))
            pos, name, step = 0, 4 if version > 2 else 3, 10 if version > 2 else 6
            while pos + step < len(body) and body[pos] not in (0,):
                key = body[pos:pos + name].decode("latin-1")
                raw = body[pos + name:pos + 2 * name]
                size = _size(raw) if version == 4 else int.from_bytes(raw, "big")
                if size <= 0 or not key.isalnum():
                    break
                if key in ("TIT2", "TT2", "TPE1", "TP1"):
                    found["title" if key.startswith("TI") or key == "TT2" else "artist"] = _text(body[pos + step:pos + step + size])
                pos += step + size
        if "title" not in found:
            file.seek(0, 2)
            if file.tell() > 128:
                file.seek(-128, 2)
                tail = file.read(128)
                if tail[:3] == b"TAG":
                    clean = lambda b: b.split(b"\0")[0].decode("latin-1").strip()
                    found = {"title": clean(tail[3:33]), "artist": clean(tail[33:63]), **{k: v for k, v in found.items() if v}}
    return found


def read(path):
    path = pathlib.Path(path)
    try:
        found = _id3(path)
    except (OSError, IndexError, LookupError):
        found = {}
    title, artist = found.get("title", ""), found.get("artist", "")
    if not title:
        name = re.sub(r"\s+", " ", re.sub(r"[_]+", " ", path.stem)).strip()
        name = re.sub(r"^\d{1,3}\s*[-.)]\s*", "", name) or path.stem
        parts = re.split(r"\s+-\s+", name, maxsplit=1)
        artist, title = (artist or parts[0], parts[1]) if len(parts) == 2 else (artist, name)
    return title, artist
