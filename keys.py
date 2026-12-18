"""The keys and mouse buttons that can be used, with the codes Windows has for them."""
import ctypes

KEYS = {
    **{c: ord(c) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"},
    **{f"F{i}": 0x6F + i for i in range(1, 25)},
    **{f"NUM {i}": 0x60 + i for i in range(10)},
    "MOUSE 3": 0x04, "MOUSE 4": 0x05, "MOUSE 5": 0x06,
    "CAPS LOCK": 0x14, "TAB": 0x09, "SPACE": 0x20, "INSERT": 0x2D, "HOME": 0x24, "END": 0x23, "PAGE UP": 0x21, "PAGE DOWN": 0x22,
    "LEFT SHIFT": 0xA0, "RIGHT SHIFT": 0xA1, "LEFT CTRL": 0xA2, "RIGHT CTRL": 0xA3, "LEFT ALT": 0xA4, "RIGHT ALT": 0xA5,
    "UP": 0x26, "DOWN": 0x28, "LEFT": 0x25, "RIGHT": 0x27, "NUM *": 0x6A, "NUM +": 0x6B, "NUM -": 0x6D, "NUM .": 0x6E,
    ";": 0xBA, "=": 0xBB, ",": 0xBC, "-": 0xBD, ".": 0xBE, "`": 0xC0, "[": 0xDB, "\\": 0xDC, "]": 0xDD, "'": 0xDE,
}
ESCAPE, CLEAR = 0x1B, (0x08, 0x2E)            # Backspace or Delete: no key

_state = ctypes.WinDLL("user32").GetAsyncKeyState
_state.restype, _state.argtypes = ctypes.c_short, [ctypes.c_int]


def code_is_down(code):
    return bool(_state(code) & 0x8000)


def key_is_down(name):
    return code_is_down(KEYS[name])


def any_key_down():
    """The name of a key that is held right now, or None."""
    return next((name for name in KEYS if key_is_down(name)), None)
