"""Double-click to start Claudio Hero. The first time it installs what it needs, in its own folder outside OneDrive:
%LOCALAPPDATA%\\ClaudioHero. Nothing else on the computer changes. Only the standard library here.
The parts it needs exist for Python 3.10 to 3.14. With any other version, or with the Python of Claudio Party's .exe, which cannot
install anything, it fetches its own Python 3.12, into that same folder."""
import importlib.util
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
from claudio.paths import BASE                                                  # noqa: E402

ENV, DONE = BASE / "env", BASE / "env" / "ready.txt"
NEEDS = ["numpy", "soundfile>=0.12.1", "onnxruntime"]
SEPARATION = ["torch", "demucs-infer==4.4.0"]                                   # removes the guitar
MARK = " ".join(NEEDS + SEPARATION)
WHOLE = importlib.util.find_spec("ensurepip") is not None                       # the packed Python of Claudio Party has no pip
FITS = WHOLE and (3, 10) <= sys.version_info[:2] <= (3, 14)
UV = {"url": "https://files.pythonhosted.org/packages/bf/58/06a44d31faa6c149eb8ff52b5f8788a1a7ab49a99600d648c49c96d0f53d/uv-0.14.0-py3-none-win_amd64.whl",
      "size": 15904029, "digest": "bf2aa77b0798ddc74520593c4a89f37deca603761eec08a792587a934f42ecb3"}
HIDDEN = {"creationflags": 0x08000000} if os.name == "nt" else {}


def python(windowed=False):
    folder = ENV / ("Scripts" if os.name == "nt" else "bin")
    name = ("pythonw.exe" if windowed else "python.exe") if os.name == "nt" else "python"
    return os.path.realpath(folder) + os.sep + name


def ready():
    """Whether everything is installed, and the Python that it stands on is still there."""
    try:
        base = next(line.split("=", 1)[1].strip() for line in (ENV / "pyvenv.cfg").read_text("utf-8").splitlines() if line.split("=")[0].strip() == "home")
        return DONE.read_text("utf-8").startswith(MARK) and os.path.exists(python(True)) and os.path.isdir(base)
    except (OSError, StopIteration, ValueError):
        return False


def launch():
    surroundings = dict(os.environ, PYTHONPATH=str(HERE), PYTHONPYCACHEPREFIX=str(BASE / "cache"))
    game = subprocess.Popen([python(True), "-m", "claudio", *sys.argv[1:]], cwd=str(BASE), env=surroundings, **HIDDEN)
    if os.environ.get("CLAUDIO_PARTY"):                                         # the menu wants to know when it ends
        game.wait()


def install(tell):
    """tell(text) shows a line. Raises RuntimeError with the reason if it does not work."""
    log = open(BASE / "install.log", "w", encoding="utf-8")
    log.write(f"Python {sys.version}\n")
    own = dict(os.environ, UV_PYTHON_INSTALL_DIR=str(BASE / "python"), UV_CACHE_DIR=str(BASE / "downloads"),
               UV_PYTHON_INSTALL_BIN="0", UV_PYTHON_INSTALL_REGISTRY="0", UV_LINK_MODE="copy")

    def run(*command):
        job = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=own, text=True, encoding="utf-8", errors="replace", **HIDDEN)
        last = ""
        for line in job.stdout:
            log.write(line)
            log.flush()
            if line.strip():
                last = line.strip()
                tell(last)
        if job.wait():
            raise RuntimeError(last)

    tell("Making a place for it")
    me = sys.executable.replace("pythonw.exe", "python.exe")
    quiet = ("--disable-pip-version-check", "install", "--progress-bar", "off", "--prefer-binary")
    if FITS:
        run(me, "-m", "venv", "--clear", str(ENV))
        pip = (python(), "-m", "pip", *quiet)
    else:                                                                       # uv brings a Python that fits
        helper = BASE / "helper"
        if WHOLE:
            run(me, "-m", "venv", "--clear", str(helper))
            inside = str(helper / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
            run(inside, "-m", "pip", *quiet, "uv")
            uv = (inside, "-m", "uv")
        else:
            from common import fetch
            wheel = fetch.get(UV["url"], helper / "uv.whl", UV["size"], UV["digest"], lambda done, size: tell(f"Getting uv, {done / 1e6:.0f} of {size / 1e6:.0f} MB"))
            with zipfile.ZipFile(wheel) as box:
                name = next(n for n in box.namelist() if n.endswith("/uv.exe"))
                (helper / "uv.exe").write_bytes(box.read(name))
            uv = (str(helper / "uv.exe"),)
        tell("Getting Python 3.12 for Claudio Hero")
        run(*uv, "venv", "--clear", "--managed-python", "--python", "3.12", str(ENV))
        pip = (*uv, "pip", "install", "--python", python())
    run(*pip, *NEEDS)
    run(*pip, *SEPARATION)
    DONE.write_text(MARK, "utf-8")
    for done_with in ("downloads", "helper"):                                   # several hundred MB
        shutil.rmtree(BASE / done_with, ignore_errors=True)


def setup():
    from claudio import sdl
    window = sdl.Canvas("Claudio Hero", 720, 240)
    state = {"text": "Starting", "end": None}

    def work():
        try:
            install(lambda text: state.update(text=text))
            state["end"] = "ok"
        except Exception as problem:
            state["end"] = f"It could not be installed:\n{problem}\n\nThe whole story is in {BASE / 'install.log'}"

    threading.Thread(target=work, daemon=True).start()
    closed = False
    while state["end"] is None and not closed:
        closed = any(e.type == sdl.QUIT for e in window.events())
        window.fill((22, 24, 28))
        window.text("Setting up Claudio Hero, only this once", 360, 50, 17, side="middle", bold=True)
        window.text("It downloads about 250 MB. This can take some minutes.", 360, 90, 13, (165, 172, 184), "middle")
        window.text(state["text"][-64:], 360, 150, 12, (120, 220, 150), "middle")
        window.present()
        sdl.Delay(100)
    window.close()
    if state["end"] not in (None, "ok"):
        sdl.complain("Claudio Hero", state["end"])
    return state["end"] == "ok"


def main():
    try:
        if ready() or setup():
            launch()
    except Exception as problem:
        from common.start import complain                                       # without SDL: Windows itself has to say it
        complain("Claudio Hero", f"Claudio Hero could not start: {problem}")


if __name__ == "__main__":
    main()
