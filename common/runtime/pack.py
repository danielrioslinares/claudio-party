"""Packs the third part of the Python for Windows: pygame-ce, PySDL2 and SQLite, for Claudiorillo, Cluno and the menu.

    python pack.py --python DIR --wheels DIR

--python: Python 3.12 for Windows, unpacked from conda-forge (micromamba create --platform win-64 python=3.12)
--wheels: pygame_ce for cp312 win_amd64, PySDL2, and pysdl2_dll for win_amd64 (pip download --platform win_amd64 --python-version 312)

Parts 1 and 2 (Python itself, NumPy, soundfile, ONNX Runtime) come from games/claudiosurf/tools/pack_windows.py --runtime.
Raise VERSION in common/start.py when one of them changes. No file may be larger than 25 MB, or Claude can't copy it to the PC.
"""
import argparse
import pathlib
import zipfile

SKIP = ("/examples/", "/tests/", "/test/", "/docs/", ".pyi", "/__pyinstaller/", "pygame/threads/", "sdl2/ext/", "entry_points.txt",
        "sdl2dll/dll/SDL2_image", "sdl2dll/dll/SDL2_mixer", "sdl2dll/dll/SDL2_gfx", "sdl2dll/dll/lib")
KEEP = ("sdl2dll/dll/libfreetype",)

parser = argparse.ArgumentParser()
parser.add_argument("--python", type=pathlib.Path, required=True)
parser.add_argument("--wheels", type=pathlib.Path, required=True)
given = parser.parse_args()
target = pathlib.Path(__file__).with_name("python-windows-3.zip")
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as out:
    for name in ("pygame_ce", "PySDL2", "pysdl2_dll"):
        wheel, = given.wheels.glob(name + "-*.whl")
        with zipfile.ZipFile(wheel) as pack:
            for file in sorted(pack.namelist()):
                if file.endswith("/") or any(s in file for s in SKIP) and not any(k in file for k in KEEP):
                    continue
                place = file.split(".data/purelib/")[-1].split(".data/platlib/")[-1]
                if ".data/" not in place:
                    out.writestr("Lib/site-packages/" + place, pack.read(file))
    out.write(given.python / "DLLs" / "_sqlite3.pyd", "DLLs/_sqlite3.pyd")
    out.write(given.python / "Library" / "bin" / "sqlite3.dll", "sqlite3.dll")
    for file in sorted((given.python / "Lib" / "sqlite3").glob("*.py")):
        out.write(file, "Lib/sqlite3/" + file.name)
print(target, round(target.stat().st_size / 1e6, 1), "MB")
