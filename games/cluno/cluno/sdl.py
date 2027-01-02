"""The only file that talks to SDL: window, input, pictures and text.

SDL has no smooth lines, so a picture is painted bigger than needed (see `picture`) and halved until it
has its final size. Each halving averages 2 x 2 dots into one, which softens the edges."""
import ctypes
import os
import sys
import time
import warnings
from array import array

with warnings.catch_warnings():
    warnings.simplefilter("ignore")            # it only announces which SDL files it uses
    import sdl2 as S
    from sdl2 import sdlttf as T

TOUCH = "ANDROID_ARGUMENT" in os.environ or "CLAUDIO_TOUCH" in os.environ       # fingers instead of a mouse; the second one is for trying that on a PC
KEYS = {S.SDLK_BACKSPACE: "backspace", S.SDLK_TAB: "tab", S.SDLK_RETURN: "enter", S.SDLK_KP_ENTER: "enter",
        S.SDLK_ESCAPE: "escape", S.SDLK_F11: "f11", S.SDLK_F4: "f4", S.SDLK_F5: "f5", S.SDLK_F6: "f6", S.SDLK_F7: "f7", S.SDLK_AC_BACK: "back"}


class Error(Exception):
    pass


def must(result):
    """For SDL calls that give back a pointer: stop with SDL's own explanation if there is none."""
    if not result:
        raise Error(S.SDL_GetError().decode("utf-8", "replace"))
    return result


class Pic:
    """A finished picture on the graphics card. `angle` is clockwise, in degrees."""
    __slots__ = ("tex", "w", "h", "angle")

    def __init__(self, tex, w, h, angle=0.0):
        self.tex, self.w, self.h, self.angle = tex, w, h, angle


class Screen:
    def __init__(self, title, size, font):
        S.SDL_SetHint(S.SDL_HINT_WINDOWS_DPI_SCALING, b"1")       # sharp on scaled Windows screens
        S.SDL_SetHint(b"SDL_ANDROID_TRAP_BACK_BUTTON", b"1")      # the game decides what "back" means
        if S.SDL_Init(S.SDL_INIT_VIDEO):
            raise Error(S.SDL_GetError().decode("utf-8", "replace"))
        if T.TTF_Init():
            raise Error(T.TTF_GetError().decode("utf-8", "replace"))
        mid = S.SDL_WINDOWPOS_CENTERED
        self.window = must(S.SDL_CreateWindow(title.encode(), mid, mid, size[0], size[1],
                                              S.SDL_WINDOW_RESIZABLE | S.SDL_WINDOW_ALLOW_HIGHDPI | (S.SDL_WINDOW_FULLSCREEN if "ANDROID_ARGUMENT" in os.environ else 0)))
        self.ren = self._renderer()
        info = S.SDL_RendererInfo()
        S.SDL_GetRendererInfo(self.ren, ctypes.byref(info))
        self.driver = info.name.decode()
        self.biggest = min(info.max_texture_width, info.max_texture_height) or 16384
        S.SDL_SetRenderDrawBlendMode(self.ren, S.SDL_BLENDMODE_NONE)
        self.font_file, self.fonts, self.textures = font.encode("utf-8"), {}, []
        self.last = 0.0
        self.alpha = 1.0                          # of everything that is drawn from now on, for what fades away
        # Shrinking mixes colour with nothing at the edges, which needs "premultiplied" blending.
        # SDL's software renderer lacks it; there, `rim` (see `picture`) hides the difference.
        one, rest, add = S.SDL_BLENDFACTOR_ONE, S.SDL_BLENDFACTOR_ONE_MINUS_SRC_ALPHA, S.SDL_BLENDOPERATION_ADD
        self.blend = S.SDL_ComposeCustomBlendMode(one, rest, add, one, rest, add)
        self.pre = S.SDL_SetTextureBlendMode(self._target(1, 1), self.blend) == 0
        if not self.pre:
            self.blend = S.SDL_BLENDMODE_BLEND
        self.writing = None
        self.typing(not TOUCH)

    def _renderer(self):
        """The graphics card if possible, plain software if not."""
        fast = S.SDL_RENDERER_ACCELERATED | S.SDL_RENDERER_TARGETTEXTURE | S.SDL_RENDERER_PRESENTVSYNC
        tries = [(None, fast), (None, S.SDL_RENDERER_SOFTWARE | S.SDL_RENDERER_TARGETTEXTURE)]
        if sys.platform == "win32":
            tries.insert(0, (b"direct3d11", fast))     # SDL's default, Direct3D 9, forgets pictures on resize
        for driver, flags in tries:
            S.SDL_SetHintWithPriority(S.SDL_HINT_RENDER_DRIVER, driver or b"", S.SDL_HINT_DEFAULT)
            ren = S.SDL_CreateRenderer(self.window, -1, flags)
            if ren:
                return ren
        return must(None)

    def typing(self, on):
        """Whether text is wanted. A phone shows its keyboard then, and it covers half of the screen."""
        if on != self.writing:
            self.writing = on
            S.SDL_StartTextInput() if on else S.SDL_StopTextInput()

    # ---- window
    def size(self):
        """In real dots, which on a scaled display are more than the window's own units."""
        w, h = ctypes.c_int(), ctypes.c_int()
        S.SDL_GetRendererOutputSize(self.ren, ctypes.byref(w), ctypes.byref(h))
        return max(1, w.value), max(1, h.value)

    def fullscreen(self):
        full = S.SDL_GetWindowFlags(self.window) & S.SDL_WINDOW_FULLSCREEN_DESKTOP
        S.SDL_SetWindowFullscreen(self.window, 0 if full else S.SDL_WINDOW_FULLSCREEN_DESKTOP)

    def show(self):
        """Show the finished frame, and rest so that there are never more than about 70 per second."""
        S.SDL_RenderPresent(self.ren)
        time.sleep(max(0.0, 1 / 70 - (time.perf_counter() - self.last)))
        self.last = time.perf_counter()

    def close(self):
        self.free()
        for f in self.fonts.values():
            T.TTF_CloseFont(f)
        self.fonts = {}
        S.SDL_DestroyRenderer(self.ren)
        S.SDL_DestroyWindow(self.window)
        T.TTF_Quit()
        S.SDL_Quit()

    # ---- input
    def events(self):
        """-> list of ("quit",) ("lost",) ("move", x, y) ("down", button, x, y) ("up", button, x, y)
        ("text", str) ("key", name)"""
        out, e = [], S.SDL_Event()
        w, h = ctypes.c_int(), ctypes.c_int()
        S.SDL_GetWindowSize(self.window, ctypes.byref(w), ctypes.byref(h))
        real = self.size()
        sx, sy = real[0] / max(1, w.value), real[1] / max(1, h.value)
        while S.SDL_PollEvent(ctypes.byref(e)):
            if e.type in (S.SDL_QUIT, S.SDL_APP_TERMINATING):
                out.append(("quit",))
            elif e.type in (S.SDL_RENDER_TARGETS_RESET, S.SDL_RENDER_DEVICE_RESET):
                out.append(("lost",))                  # the graphics card dropped our pictures
            elif e.type == S.SDL_MOUSEMOTION:
                out.append(("move", e.motion.x * sx, e.motion.y * sy))
            elif e.type == S.SDL_MOUSEBUTTONDOWN:
                out.append(("down", e.button.button, e.button.x * sx, e.button.y * sy))
            elif e.type == S.SDL_MOUSEBUTTONUP:
                out.append(("up", e.button.button, e.button.x * sx, e.button.y * sy))
            elif e.type == S.SDL_TEXTINPUT:
                out.append(("text", e.text.text.decode("utf-8", "ignore")))
            elif e.type == S.SDL_KEYDOWN:
                k = e.key.keysym
                if k.sym == S.SDLK_v and k.mod & (S.KMOD_CTRL | S.KMOD_GUI):
                    out.append(("key", "paste"))
                elif k.sym in KEYS and not (k.sym in (S.SDLK_F4, S.SDLK_F5, S.SDLK_F6, S.SDLK_F7, S.SDLK_F11) and e.key.repeat):
                    out.append(("key", KEYS[k.sym]))
        return out

    def clipboard(self):
        return (S.SDL_GetClipboardText() or b"").decode("utf-8", "ignore")

    def copy(self, text):
        S.SDL_SetClipboardText(text.encode("utf-8"))

    # ---- pictures
    def _target(self, w, h):
        tex = must(S.SDL_CreateTexture(self.ren, S.SDL_PIXELFORMAT_ARGB8888, S.SDL_TEXTUREACCESS_TARGET, w, h))
        self.textures.append(tex)
        S.SDL_SetTextureScaleMode(tex, S.SDL_ScaleModeLinear)
        return tex

    def _drop(self, tex):
        self.textures.remove(tex)
        S.SDL_DestroyTexture(tex)

    def free(self):
        """Forget every picture. Any Pic still around is invalid afterwards."""
        for t in self.textures:
            S.SDL_DestroyTexture(t)
        self.textures = []

    def picture(self, w, h, paint, times=4, rim=(0, 0, 0)):
        """Run paint() on a canvas `times` bigger (1, 2 or 4), then shrink it to w x h.
        rim: usual colour of the outline, for the software renderer."""
        if TOUCH and max(w, h) > 700:
            times = min(times, 2)                         # a phone has less memory, and finer dots
        while times > 1 and max(w, h) * times > self.biggest:
            times //= 2
        tex = self._target(w * times, h * times)
        S.SDL_SetRenderTarget(self.ren, tex)
        S.SDL_SetRenderDrawColor(self.ren, *((0, 0, 0) if self.pre else rim), 0)
        S.SDL_RenderClear(self.ren)
        paint()
        while times > 1:
            times //= 2
            small = self._target(w * times, h * times)
            S.SDL_SetRenderTarget(self.ren, small)
            S.SDL_SetTextureBlendMode(tex, S.SDL_BLENDMODE_NONE)
            S.SDL_RenderCopy(self.ren, tex, None, None)    # exactly half: each dot is the mean of four
            self._drop(tex)
            tex = small
        S.SDL_SetRenderTarget(self.ren, None)
        S.SDL_SetTextureBlendMode(tex, self.blend)
        return Pic(tex, w, h)

    def clear(self, colour):
        S.SDL_SetRenderDrawColor(self.ren, *colour, 255)
        S.SDL_RenderClear(self.ren)

    def shade(self, colour, alpha):
        """Cover the whole window with a colour. alpha: 1 hides everything"""
        S.SDL_SetRenderDrawBlendMode(self.ren, S.SDL_BLENDMODE_BLEND)
        S.SDL_SetRenderDrawColor(self.ren, *colour, round(255 * max(0.0, min(1.0, alpha))))
        S.SDL_RenderFillRect(self.ren, None)
        S.SDL_SetRenderDrawBlendMode(self.ren, S.SDL_BLENDMODE_NONE)

    def triangles(self, xy, colour):
        """xy: flat list of corners, as made in geometry.py"""
        if not xy:
            return
        data = array("f", xy)
        ptr = ctypes.cast((ctypes.c_float * len(data)).from_buffer(data), ctypes.POINTER(ctypes.c_float))
        c = S.SDL_Color(*colour, 255)
        # a step of 0 makes every corner read the same colour
        S.SDL_RenderGeometryRaw(self.ren, None, ptr, 8, ctypes.byref(c), 0, None, 0, len(data) // 2, None, 0, 0)

    def draw(self, pic, x, y, angle=0.0):
        """Put a picture with its centre at (x, y)."""
        box = S.SDL_Rect(round(x - pic.w / 2), round(y - pic.h / 2), pic.w, pic.h)
        angle += pic.angle
        if self.alpha < 1:
            self._fade(pic.tex, self.alpha)
        if angle:
            S.SDL_RenderCopyEx(self.ren, pic.tex, None, ctypes.byref(box), angle, None, S.SDL_FLIP_NONE)
        else:
            S.SDL_RenderCopy(self.ren, pic.tex, None, ctypes.byref(box))
        if self.alpha < 1:
            self._fade(pic.tex, 1)

    def _fade(self, tex, alpha):
        v = round(255 * max(0.0, alpha))
        S.SDL_SetTextureAlphaMod(tex, v)
        if self.pre:                                   # the colours carry the opacity already, so they fade with it
            S.SDL_SetTextureColorMod(tex, v, v, v)

    # ---- text
    def font(self, size):
        size = max(6, round(size))
        if size not in self.fonts:
            self.fonts[size] = must(T.TTF_OpenFont(self.font_file, size))
        return self.fonts[size]

    def text_width(self, text, size):
        w = ctypes.c_int()
        T.TTF_SizeUTF8(self.font(size), text.encode("utf-8", "ignore"), ctypes.byref(w), None)
        return w.value

    def text(self, text, size, colour):
        surf = must(T.TTF_RenderUTF8_Blended(self.font(size), (text or " ").encode("utf-8", "ignore"), S.SDL_Color(*colour, 255)))
        s = surf.contents
        if self.pre:
            f = s.format.contents.format
            S.SDL_PremultiplyAlpha(s.w, s.h, f, s.pixels, s.pitch, f, s.pixels, s.pitch)
        tex = must(S.SDL_CreateTextureFromSurface(self.ren, surf))
        self.textures.append(tex)
        S.SDL_SetTextureBlendMode(tex, self.blend)
        S.SDL_SetTextureScaleMode(tex, S.SDL_ScaleModeLinear)
        pic = Pic(tex, s.w, s.h)
        S.SDL_FreeSurface(surf)
        return pic

    def stamp(self, text, size, colour, x, y, centred=True):
        """Write once inside paint(), keeping nothing."""
        pic = self.text(text, size, colour)
        self.draw(pic, x if centred else x + pic.w / 2, y if centred else y + pic.h / 2)
        self._drop(pic.tex)
