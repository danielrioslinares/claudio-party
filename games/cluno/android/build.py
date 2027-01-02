"""Makes the .apk of Cluno with python-for-android. GitHub runs it (.github/workflows/cluno-android.yml), on Linux:

    python build.py --sdk ... --ndk ...        needs the SDK and the NDK of Android, Java 17 and the packages of the workflow
    python build.py --only-collect             only puts together what goes into the app, in out/app. Works anywhere

It needs no account and no key. An app for Google Play needs an own key and the format .aab. That comes later.
"""
import argparse
import pathlib
import re
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
GAME, ROOT = HERE.parent, HERE.parents[2]
OUT = HERE / "out"
SDL = "PySDL2==0.9.17"                                      # only Python: SDL2 itself is built by python-for-android
COMMON = ("__init__", "files", "net", "profile", "sdl3", "voice")          # sdl3 only to say that it is not there
API, OLDEST = 36, 24                                        # Android 16, which Google asks for, and Android 7


def version():
    return re.search(r'VERSION = "([\d.]+)"', (GAME / "cluno" / "__init__.py").read_text("utf-8")).group(1)


def number(text):
    """0.14 -> 1400: Android only installs a higher number over a lower one."""
    major, minor, patch = (text.split(".") + ["0", "0"])[:3]
    return int(major) * 1000000 + int(minor) * 100 + int(patch)


def collect():
    app = OUT / "app"
    shutil.rmtree(str(app), ignore_errors=True)
    (app / "common").mkdir(parents=True)
    shutil.copy(str(HERE / "main.py"), str(app))
    shutil.copytree(str(GAME / "cluno"), str(app / "cluno"), ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in COMMON:
        shutil.copy(str(ROOT / "common" / (name + ".py")), str(app / "common"))
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--no-deps", "--no-compile", "--target", str(app), SDL], check=True)
    for extra in ("sdl2/test", "sdl2/examples", "sdl2/ext", "bin", "share"):
        shutil.rmtree(str(app / extra), ignore_errors=True)
    return app


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--sdk")
    a.add_argument("--ndk")
    a.add_argument("--arch", action="append", help="arm64-v8a (usual), armeabi-v7a (old phones), x86_64 (emulator)")
    a.add_argument("--only-collect", action="store_true")
    a = a.parse_args()
    app = collect()
    if a.only_collect:
        return
    arches = [x for arch in a.arch or ["arm64-v8a"] for x in ("--arch", arch)]
    subprocess.run(["p4a", "apk", "--private", str(app), "--name", "Cluno", "--package", "com.claudioparty.cluno", "--version", version(),
                    "--numeric-version", str(number(version())), "--dist-name", "cluno", "--bootstrap", "sdl2", "--requirements", "python3,sdl2",
                    *arches, "--sdk-dir", a.sdk, "--ndk-dir", a.ndk, "--android-api", str(API), "--ndk-api", str(OLDEST), "--storage-dir", str(OUT / "p4a"),
                    "--orientation", "landscape", "--orientation", "landscape-reverse", "--manifest-orientation", "sensorLandscape",
                    "--icon", str(HERE / "icon.png"), "--icon-fg", str(HERE / "icon-front.png"), "--icon-bg", str(HERE / "icon-back.png"),
                    "--presplash", str(HERE / "start.png"), "--presplash-color", "#F7FAFD",
                    "--permission", "android.permission.INTERNET", "--permission", "android.permission.ACCESS_NETWORK_STATE"], cwd=str(OUT), check=True)
    made = sorted(OUT.glob("*.apk"), key=lambda f: f.stat().st_mtime)[-1]
    made.replace(OUT / "Cluno-{}-android.apk".format(version()))


if __name__ == "__main__":
    main()
