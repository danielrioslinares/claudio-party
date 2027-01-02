"""Where Cluno starts on Android. build.py puts it beside the folders cluno, common and sdl2."""
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))


def libraries():
    """The folder where Android has put SDL2. The Java side has loaded it already, so this process knows."""
    with open("/proc/self/maps") as maps:
        for line in maps:
            name = line.split(None, 5)[-1].strip()
            if name.endswith("/libSDL2.so"):
                return os.path.dirname(name)
    return os.environ.get("LD_LIBRARY_PATH", "")


def complain(text):
    """Nobody sees a console on a phone: the mistake goes into a window, the log and a file."""
    print(text)
    try:
        with open(os.path.join(os.environ["HOME"], "mistake.txt"), "w") as out:
            out.write(text)
    except OSError:
        pass
    import sdl2
    sdl2.SDL_Init(sdl2.SDL_INIT_VIDEO)
    window = sdl2.SDL_CreateWindow(b"Cluno", 0, 0, 800, 600, sdl2.SDL_WINDOW_FULLSCREEN)
    sdl2.SDL_ShowSimpleMessageBox(sdl2.SDL_MESSAGEBOX_ERROR, b"Cluno stopped. Please send a picture of this.", text[-1500:].encode("utf-8", "replace"), window)


def main():
    os.environ["HOME"] = os.environ.get("ANDROID_PRIVATE") or HERE       # where the game may write, see common/files.py
    os.environ["PYSDL2_DLL_PATH"] = libraries()
    sys.path.insert(0, HERE)
    try:
        from cluno.app import App
        App().run()
    except Exception:
        complain(traceback.format_exc())


main()
sys.exit(0)
