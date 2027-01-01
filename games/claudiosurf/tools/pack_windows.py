"""Puts the Windows package together: a folder that runs without installing anything.

    python tools/pack_windows.py --python DIR --wheels DIR --sdl ZIP --out DIR

--python: Python 3.12 for Windows, unpacked from conda-forge (micromamba create --platform win-64)
--wheels: the win_amd64 wheels of numpy, onnxruntime, soundfile, cffi, pycparser and typing_extensions
--sdl:    SDL3-x.y.z-win32-x64.zip from SDL's releases on GitHub
"""
import argparse
import pathlib
import shutil
import zipfile

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "beatit").is_dir())
COMMON = next(p / "common" for p in (ROOT, *ROOT.parents) if (p / "common" / "__init__.py").is_file())
LIBRARIES = ("ffi-8.dll", "libcrypto-3-x64.dll", "libssl-3-x64.dll", "libbz2.dll", "liblzma.dll", "zlib.dll", "libexpat.dll",
             "msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll")
UNUSED = {"test", "tests", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "site-packages", "__pycache__", "venv", "pydoc_data",
          "sqlite3", "curses", "dbm", "wsgiref", "distutils"}
SKIP = ("onnxruntime/capi/onnxruntime.dll", "onnxruntime/tools/", "onnxruntime/transformers/", "onnxruntime/quantization/",
        "onnxruntime/datasets/", "numpy/f2py/", "/tests/", ".pyi", ".lib", "numpy/_core/include/")

PLAY = """@echo off
cd /d "%~dp0"
if not exist "python\\pythonw.exe" (
  echo Please extract the whole zip file into a folder first, then start this again from there.
  pause
  exit /b
)
start "" "python\\pythonw.exe" -E -s -X utf8 -m {module}
"""


def copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def main():
    parser = argparse.ArgumentParser()
    for name in ("python", "wheels", "sdl", "out"):
        parser.add_argument("--" + name, type=pathlib.Path, required=True)
    parser.add_argument("--runtime", type=pathlib.Path, help="common/runtime, for the packed Python that the .pyw files use (then run common/runtime/pack.py and raise VERSION in common/start.py)")
    given = parser.parse_args()
    out, python = given.out, given.out / "python"
    if out.exists():
        raise SystemExit(f"{out} exists already. Give a new folder")

    # Python itself, without the parts a game does not need
    for name in ("python.exe", "pythonw.exe", "python3.dll", "python312.dll"):
        copy(given.python / name, python / name)
    for file in (given.python / "DLLs").glob("*"):
        if file.suffix in (".pyd", ".dll") and not file.stem.startswith(("_test", "_ctypes_test", "_tkinter", "_sqlite3", "tcl", "tk", "xx", "_msi", "winsound")):
            copy(file, python / "DLLs" / file.name)
    for file in (given.python / "Lib").rglob("*"):
        parts = file.relative_to(given.python / "Lib").parts
        if file.is_file() and not UNUSED & set(parts) and file.suffix not in (".pyc", ".pyo", ".lib", ".pdb"):
            copy(file, python / "Lib" / pathlib.Path(*parts))
    for name in LIBRARIES:
        found = next((p for p in (given.python / name, given.python / "Library" / "bin" / name) if p.exists()), None)
        if found:
            copy(found, python / name)
        else:
            print("not found, left out:", name)
    copy(given.python / "Library" / "ssl" / "cacert.pem", python / "cacert.pem")

    # Libraries
    site = python / "Lib" / "site-packages"
    for wheel in sorted(given.wheels.glob("*.whl")):
        with zipfile.ZipFile(wheel) as pack:
            for name in pack.namelist():
                if not name.endswith("/") and not any(name.endswith(s) if s.startswith(".") else s in name for s in SKIP):
                    target = site / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(pack.read(name))

    if given.runtime:                                             # for the folder that starts from ClaudioSurf.pyw
        given.runtime.mkdir(parents=True, exist_ok=True)
        heavy = site / "onnxruntime"                              # two files, each small enough to copy around
        for name, chosen in (("python-windows-1.zip", False), ("python-windows-2.zip", True)):
            with zipfile.ZipFile(given.runtime / name, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as pack:
                for file in sorted(python.rglob("*")):
                    if file.is_file() and (heavy in file.parents) == chosen:
                        pack.write(file, file.relative_to(python))

    # The game
    for folder in (ROOT / "beatit", COMMON):
        for file in folder.rglob("*"):
            if file.is_file() and not {"__pycache__", "runtime"} & set(file.parts):
                copy(file, out / file.relative_to(folder.parent))
    with zipfile.ZipFile(given.sdl) as pack:
        (out / "common" / "SDL3.dll").write_bytes(pack.read("SDL3.dll"))
    here = pathlib.Path(__file__).resolve().parents[1]             # also works from inside a finished package
    for folder in ("tests", "tools"):
        for file in (here / folder).glob("*.py"):
            copy(file, out / "developer" / folder / file.name)
    for name, module in (("Play ClaudioSurf.bat", "beatit"),):
        (out / name).write_bytes(PLAY.format(module=module).replace("\n", "\r\n").encode("ascii"))
    texts = ROOT / "package" if (ROOT / "package").is_dir() else ROOT
    for file in (texts / "README.txt", *(texts / "licences").glob("*.txt")):
        target = out / file.relative_to(texts)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(file.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    print(f"{out}: {size / 1e6:.0f} MB in {sum(1 for f in out.rglob('*') if f.is_file())} files")


if __name__ == "__main__":
    main()
