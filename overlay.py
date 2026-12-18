"""Shows the subtitle in its own window: see-through, click-through and never focused."""
import ctypes
import time
from ctypes import wintypes

import numpy as np

from look import STATIC, Motion, render

user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
GWL_EXSTYLE = -20
# layered, click-through, never active, not on the taskbar, always on top
NEVER_IN_THE_WAY = 0x80000 | 0x20 | 0x08000000 | 0x80 | 0x8
FADE_IN, FADE_OUT = 0.08, 0.22                       # seconds


class Blend(ctypes.Structure):
    _fields_ = [("op", ctypes.c_ubyte), ("flags", ctypes.c_ubyte), ("alpha", ctypes.c_ubyte), ("format", ctypes.c_ubyte)]


H, P = ctypes.c_void_p, ctypes.c_void_p
for lib, name, result, args in (
        (user32, "GetWindowLongPtrW", ctypes.c_ssize_t, [H, ctypes.c_int]),
        (user32, "CreateWindowExW", H, [wintypes.DWORD, ctypes.c_wchar_p, ctypes.c_wchar_p, wintypes.DWORD] + [ctypes.c_int] * 4 + [H] * 4),
        (user32, "SetWindowPos", wintypes.BOOL, [H, H] + [ctypes.c_int] * 4 + [ctypes.c_uint]),
        (user32, "PeekMessageW", wintypes.BOOL, [P, H] + [ctypes.c_uint] * 3),
        (user32, "DispatchMessageW", ctypes.c_ssize_t, [P]),
        (user32, "MsgWaitForMultipleObjects", wintypes.DWORD, [wintypes.DWORD, P, wintypes.BOOL, wintypes.DWORD, wintypes.DWORD]),
        (user32, "ShowWindow", wintypes.BOOL, [H, ctypes.c_int]),
        (user32, "UpdateLayeredWindow", wintypes.BOOL, [H, H, P, P, H, P, wintypes.COLORREF, P, wintypes.DWORD]),
        (gdi32, "CreateCompatibleDC", H, [H]),
        (gdi32, "CreateDIBSection", H, [H, P, ctypes.c_uint, P, H, wintypes.DWORD]),
        (gdi32, "SelectObject", H, [H, H]),
        (gdi32, "DeleteObject", wintypes.BOOL, [H])):
    f = getattr(lib, name)
    f.restype, f.argtypes = result, args


class Overlay:
    def __init__(self, vertical_position, size=1.0):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            pass
        self.y, self.scale = vertical_position, size
        # made by hand, because tkinter's hidden window can take the keyboard from the game
        self.hwnd = user32.CreateWindowExW(NEVER_IN_THE_WAY, "Static", "Squad RadioCoach", 0x80000000, 0, 0, 1, 1, None, None, None, None)
        if not self.hwnd:
            raise OSError("Windows could not create the subtitle window.")
        self.dc, self.bitmap, self.pixels = gdi32.CreateCompatibleDC(None), None, None
        self.showing, self.opacity = False, 0.0
        self._load(np.zeros((1, 1, 4), np.uint8))
        self.place = (0, 0)
        self._push(0.0)
        user32.ShowWindow(self.hwnd, 4)              # show without activating

    def _load(self, bgra):
        """Copies a picture into memory that Windows can draw from."""
        h, w = bgra.shape[:2]
        header = (ctypes.c_uint32 * 10)(40, w, (-h) & 0xFFFFFFFF, 1 | (32 << 16))
        bits = ctypes.c_void_p()
        bitmap = gdi32.CreateDIBSection(self.dc, header, 0, ctypes.byref(bits), None, 0)
        if not bitmap:
            raise OSError("Windows could not create the subtitle picture.")
        gdi32.SelectObject(self.dc, bitmap)
        if self.bitmap:
            gdi32.DeleteObject(self.bitmap)
        self.bitmap, self.size = bitmap, (w, h)
        self.pixels = np.ctypeslib.as_array(ctypes.cast(bits, ctypes.POINTER(ctypes.c_ubyte)), (h, w, 4))
        self.pixels[:] = bgra

    def _push(self, opacity):
        self.opacity = opacity
        ok = user32.UpdateLayeredWindow(
            self.hwnd, None, ctypes.byref(wintypes.POINT(*self.place)),
            ctypes.byref(wintypes.SIZE(*self.size)), self.dc, ctypes.byref(wintypes.POINT(0, 0)), 0,
            ctypes.byref(Blend(0, 0, round(255 * opacity), 1)), 2)
        if not ok:
            raise ctypes.WinError()

    def show(self, line, tag="", heard="", tip="", seconds=4.5, countdown=True, marks=(), danger=False, hero=False, notes=(), ask="", won=False):
        screen = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        self.motion = Motion(render(line, tag, heard, tip, screen, marks, self.scale, danger, hero, notes, ask, won))
        self._load(self.motion.clean)
        w, h = self.size
        self.place = (screen[0] - w) // 2, min(int(screen[1] * self.y), screen[1] - h)
        self.countdown, self.seconds, self.started = countdown, seconds, time.perf_counter()
        self.showing = True
        self._frame()
        # stay above a borderless game, without taking focus
        user32.SetWindowPos(self.hwnd, -1, 0, 0, 0, 0, 0x1 | 0x2 | 0x10)

    def run(self, before_each_frame):
        """Keeps the subtitle moving until the program is closed."""
        while True:
            before_each_frame()
            self.tick()

    def tick(self):
        wait = self._frame() if self.showing else 40
        user32.MsgWaitForMultipleObjects(0, None, False, wait, 0x4FF)      # sleep, but wake for Windows messages
        message = wintypes.MSG()
        while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
            user32.DispatchMessageW(ctypes.byref(message))

    def _frame(self):
        """Draws the current moment and returns the milliseconds until the next one."""
        t = time.perf_counter() - self.started
        if t >= self.seconds + FADE_OUT:
            self.showing = False
            self._push(0.0)
            return 40
        left = max(0.0, 1 - t / self.seconds) if self.countdown else 1.0
        self.motion.draw(self.pixels, t, left, listening=not self.countdown)
        arrive = min(1.0, t / FADE_IN)
        leave = max(0.0, (t - self.seconds) / FADE_OUT)
        self._push(max(0.0, (0.25 + 0.75 * arrive) * (1 - leave)))
        moving = t < STATIC or leave > 0
        return 16 if moving else 66
