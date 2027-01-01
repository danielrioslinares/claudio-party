"""Getting a file from the internet once. It goes on where it broke off, and only exactly the right file counts.

Only the standard library here: the launcher, ClaudioSurf and the installation of Claudio Hero use it.
"""
import hashlib
import http.client
import os
import pathlib
import ssl
import sys
import time
import urllib.error
import urllib.request

BLOCK, TRIES, WAIT = 1 << 18, 5, 2.0              # bytes at once, and how many seconds longer it waits before each new try


class Stopped(Exception):
    """The player does not want it any more."""


def safe():
    """How to recognise the real servers. Windows only knows the certificates that it met before, so the packed Python brings a list."""
    context = ssl.create_default_context()
    extra = pathlib.Path(sys.executable).parent / "cacert.pem"
    if extra.exists():
        context.load_verify_locations(str(extra))
    return context


def near(name):
    """The file, if it lies next to the .exe that was double-clicked: then nobody needs the internet. Else None."""
    exe = os.environ.get("CLAUDIO_EXE")
    file = pathlib.Path(exe).parent / name if exe else None
    return file if file and file.is_file() else None


def right(file, digest):
    """Whether a file has this SHA-256 or SHA-512."""
    what = hashlib.new("sha512" if len(digest) == 128 else "sha256")
    with open(str(file), "rb") as data:
        for block in iter(lambda: data.read(1 << 20), b""):
            what.update(block)
    return what.hexdigest() == digest


def get(url, target, size, digest, tell=lambda done, size: None, stop=lambda: False):
    """Downloads url into the file `target`. tell(done, size) in bytes, often. stop(): true as soon as it should end, which
    raises Stopped. Raises OSError, in words for people, if it does not work."""
    target = pathlib.Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    half, problem = target.with_name(target.name + ".part"), "no answer"
    for attempt in range(TRIES):
        until = time.time() + WAIT * attempt
        while time.time() < until:
            if stop():
                raise Stopped
            time.sleep(0.05)
        have = half.stat().st_size if half.exists() else 0
        if have > size:
            have = 0
        try:
            if have < size:
                head = {"User-Agent": "Claudio Party"}
                if have:
                    head["Range"] = "bytes={}-".format(have)
                with urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=30, context=safe()) as answer:
                    if answer.status != 206:                     # it begins at the beginning again
                        have = 0
                    with open(str(half), "ab" if have else "wb") as out:
                        while have < size:
                            if stop():
                                raise Stopped
                            block = answer.read(min(BLOCK, size - have))
                            if not block:
                                break
                            out.write(block)
                            have += len(block)
                            tell(have, size)
                if have < size:
                    problem = "the connection broke off"
                    continue
            if right(half, digest):
                os.replace(str(half), str(target))
                return target
            problem = "the file arrived damaged"
            half.unlink()
        except urllib.error.HTTPError as error:
            if error.code == 416:                                # what is there does not fit to it
                half.unlink()
            elif error.code < 500 and error.code != 429:
                raise OSError("It is not there (error {}):\n{}".format(error.code, url)) from error
            problem = "the server answered with error {}".format(error.code)
        except (OSError, http.client.HTTPException) as error:
            if isinstance(error, OSError) and getattr(error, "errno", None) == 28:
                raise OSError("There is not enough room on the disk.") from error
            problem = str(getattr(error, "reason", error)) or type(error).__name__
    raise OSError("The download did not work: {}.\nIs this PC connected to the internet? What has arrived is kept, so the next try goes on from there.".format(problem))
