"""The Python for Windows that all games use, and how a program starts with it.

It is packed in runtime/, with the libraries the games need (NumPy, ONNX Runtime, soundfile, pygame-ce, PySDL2), so nothing is
installed into the Python of this PC. The first start unpacks it into %LOCALAPPDATA%\\ClaudioParty. Only the standard library
here, for Python 3.8 and newer: this file runs with whatever Python opened the .pyw.
"""
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import time
import zipfile

from .files import user_folder

VERSION = "1"                                    # raise it when the files in runtime/ change
PACKS = 3
HERE = pathlib.Path(__file__).resolve().parent
HOME = user_folder("ClaudioParty")
PYTHON = HOME / ("python-" + VERSION)


def complain(title, text):
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x10)
    else:
        print(title + ": " + text, file=sys.stderr)


def unpack(progress=None):
    """progress: a list whose first entry tells how much is done, from 0 to 1."""
    progress = progress if progress is not None else [0.0]
    HOME.mkdir(parents=True, exist_ok=True)
    half = HOME / "python-{}.{}".format(VERSION, os.getpid())
    try:
        packs = sorted((HERE / "runtime").glob("python-windows-*.zip"))
        if len(packs) < PACKS:
            raise OSError("files are missing in the folder {}".format(HERE / "runtime"))
        for k, file in enumerate(packs):
            with zipfile.ZipFile(str(file)) as pack:
                names = pack.namelist()
                for n, name in enumerate(names):
                    pack.extract(name, str(half))
                    progress[0] = (k + (n + 1) / len(names)) / len(packs)
        for attempt in range(40):                # a virus scanner may hold new files for a moment
            try:
                os.rename(str(half), str(PYTHON))
                break
            except OSError:
                if (PYTHON / "pythonw.exe").exists():
                    break
                if attempt == 39:
                    raise
                time.sleep(0.25)
    finally:
        shutil.rmtree(str(half), ignore_errors=True)


def ready(title):
    """Unpacks the Python if this is the first time, with a window that tells so. Raises OSError if that does not work."""
    if (PYTHON / "pythonw.exe").exists():
        return
    progress, problem = [0.0], []

    def work():
        try:
            unpack(progress)
        except Exception as error:
            problem.append(error)

    job = threading.Thread(target=work)
    job.start()
    try:
        import tkinter
        from tkinter import ttk
        window = tkinter.Tk()
        window.title(title)
        window.resizable(False, False)
        tkinter.Label(window, text="Preparing {}. Only the first time.".format(title)).pack(padx=40, pady=(24, 10))
        bar = ttk.Progressbar(window, length=320, maximum=1.0)
        bar.pack(padx=40, pady=(0, 26))
        window.protocol("WM_DELETE_WINDOW", lambda: None)

        def look():
            bar["value"] = progress[0]
            window.after(60, look) if job.is_alive() else window.destroy()

        look()
        window.mainloop()
    except Exception:                            # a Python without tkinter: wait without a window
        pass
    job.join()
    if problem:
        raise problem[0]


def run(folder, arguments, log, more={}, python=None):
    """Starts a program of Python in this folder. What it says goes into the file `log`. python: another one than the one that
    is unpacked here. Returns the process."""
    log = pathlib.Path(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    python = [str(python or PYTHON / "pythonw.exe"), "-E", "-s"] if os.name == "nt" else [sys.executable]
    with open(str(log), "wb") as out:
        return subprocess.Popen(python + ["-X", "utf8", "-X", "pycache_prefix=" + str(HOME / "cache")] + [str(a) for a in arguments],
                                cwd=str(folder), env=dict(os.environ, **more), stdin=subprocess.DEVNULL, stdout=out, stderr=out)


def single():
    """Whether this is the .exe of one game, without the launcher around it. tools/portable.py leaves a mark there."""
    return (HERE.parent / "launcher" / "single.txt").exists()


def last_words(log):
    """The end of what a program said before it stopped."""
    try:
        return pathlib.Path(log).read_text("utf-8", "replace")[-900:].strip()
    except OSError:
        return ""


def start(title, folder, arguments, log, more={}, told=None):
    """For a .pyw: starts the program, and stays long enough to notice if it did not start at all.
    told: a file that the program writes when it has shown a message of its own."""
    try:
        ready(title)
        began = time.time()
        program = run(folder, arguments, log, more)
        try:
            code = program.wait(15)
        except subprocess.TimeoutExpired:
            return
        if code and not (told and told.exists() and told.stat().st_mtime >= began - 2):
            complain(title, "{} could not start.\n\n{}".format(title, last_words(log)))
    except Exception as error:
        complain(title, "{} could not start: {}".format(title, error))
