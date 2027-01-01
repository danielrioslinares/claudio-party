"""Finds the official SDL3 library and links its functions. Only the standard library here.

ClaudioSurf and Claudio Hero build their own window on top of it, in their own sdl.py. On Windows SDL3.dll sits next to this
file. Elsewhere the system's own is used, or the one that CLAUDIO_SDL names.
"""
import ctypes as C
import ctypes.util
import os
import pathlib
import sys


def _library():
    for name in (os.environ.get("CLAUDIO_SDL"), str(pathlib.Path(__file__).with_name("SDL3.dll")) if sys.platform == "win32" else None,
                 os.path.join(sys.prefix, "lib", "libSDL3.so.0"), C.util.find_library("SDL3"), "libSDL3.so.0"):
        if name and (os.path.exists(name) or not os.path.isabs(name)):
            try:
                return C.CDLL(name)
            except OSError:
                continue
    raise OSError("SDL3 was not found")


library = _library()


def link(name, result, *arguments):
    """SDL's function of this name, with the types of what it gives and takes."""
    function = getattr(library, "SDL_" + name)
    function.restype, function.argtypes = result, arguments
    return function


class AudioSpec(C.Structure):
    _fields_ = [("format", C.c_int), ("channels", C.c_int), ("freq", C.c_int)]


class _Filter(C.Structure):
    _fields_ = [("name", C.c_char_p), ("pattern", C.c_char_p)]


_Chosen = C.CFUNCTYPE(None, C.c_void_p, C.POINTER(C.c_char_p), C.c_int)
GetError = link("GetError", C.c_char_p)
_message = link("ShowSimpleMessageBox", C.c_bool, C.c_uint32, C.c_char_p, C.c_char_p, C.c_void_p)
_open_files = link("ShowOpenFileDialog", None, _Chosen, C.c_void_p, C.c_void_p, C.POINTER(_Filter), C.c_int, C.c_char_p, C.c_bool)
_open_folder = link("ShowOpenFolderDialog", None, _Chosen, C.c_void_p, C.c_void_p, C.c_char_p, C.c_bool)
_waiting = []                                             # what has to live as long as a dialog is open


def problem():
    """What went wrong, in SDL's words."""
    return GetError().decode("utf-8", "replace")


def complain(title, text):
    """A message in a window of its own. Works without a window of the game, too."""
    _message(0x10, title.encode("utf-8"), text.encode("utf-8", "replace"), None)


def _ask(open_dialog, on_chosen):
    @_Chosen
    def chosen(_, files, __):
        names, k = [], 0
        while files and files[k]:
            names.append(files[k].decode("utf-8", "replace"))
            k += 1
        if names:
            on_chosen(names)

    _waiting.append(chosen)
    del _waiting[:-8]
    open_dialog(chosen)


def ask_files(window, kinds, on_chosen):
    """The system's own window to choose files. kinds: endings, without dots. on_chosen(list of paths), from another thread."""
    filters = (_Filter * 1)(_Filter(b"Music", ";".join(kinds).encode()))
    _waiting.append(filters)
    _ask(lambda call: _open_files(call, None, window, filters, 1, None, True), on_chosen)


def ask_folder(window, on_chosen):
    _ask(lambda call: _open_folder(call, None, window, None, False), on_chosen)
