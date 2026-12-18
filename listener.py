"""Records the microphone only while a voice key is held.

Reads key state the way push-to-talk apps do. It never sends input, never
hooks the keyboard, and never opens or reads the game's process. Audio stays
in memory and is dropped once it has been transcribed.
"""
import collections
import ctypes
import threading

import numpy as np

from keys import key_is_down
from paths import log

RATE = 16000
BLOCK = 480                 # 30 ms
PRE_ROLL = 0.25             # seconds kept from just before the key press
TAIL = 0.30                 # seconds kept after release
MIN_HOLD = 0.35             # shorter presses are taps or typing
MAX_CALL = 20.0
OWN_WINDOW = "Squad RadioCoach"       # keys also work here, to try it without the game
NOT_THE_GAME = {"Chrome_WidgetWin_1", "MozillaWindowClass", "CabinetWClass"}    # a browser tab, Discord or folder about Squad

user32 = ctypes.windll.user32
user32.GetForegroundWindow.restype = ctypes.c_void_p
user32.GetWindowTextW.argtypes = user32.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]


def active_window_title():
    buf = ctypes.create_unicode_buffer(256)
    window = user32.GetForegroundWindow()
    user32.GetClassNameW(window, buf, 256)
    if buf.value in NOT_THE_GAME:
        return ""
    buf.value = ""
    user32.GetWindowTextW(window, buf, 256)
    return buf.value


def microphones():
    """Names that can be used as the microphone setting."""
    import sounddevice as sd
    api = sd.query_hostapis(sd.default.hostapi)["name"]
    return [f"{d['name']}, {api}" for d in sd.query_devices()
            if d["max_input_channels"] > 0 and d["hostapi"] == sd.default.hostapi and "Sound Mapper" not in d["name"]]       # that one is the default


def look_for_devices():
    """Windows' list of microphones is only read once, so read it again. No microphone may be open."""
    import sounddevice as sd
    sd._terminate()
    sd._initialize()


class CallRecorder:
    """Pure logic: feed it audio blocks plus the held key, get finished calls.

    A tap gives nothing, except on the tap_keys, where it gives (key, None).
    """

    def __init__(self, tap_keys=()):
        self.tap_keys = tap_keys
        self.before = collections.deque(maxlen=max(1, round(PRE_ROLL * RATE / BLOCK)))
        self.key, self.blocks, self.held, self.tail = None, [], 0, 0

    def feed(self, block, key):
        seconds = len(block) / RATE
        if self.key is None:
            if key:
                self.key, self.blocks = key, [*self.before, block]
                self.held, self.tail = seconds, 0
            self.before.append(block)
            return None
        self.blocks.append(block)
        if key == self.key and self.held < MAX_CALL:
            self.held, self.tail = self.held + seconds, 0
            return None
        self.tail += seconds
        if self.tail < TAIL and not (key and key != self.key):
            return None
        if self.held >= MIN_HOLD:
            done = self.key, np.concatenate(self.blocks)
        else:
            done = (self.key, None) if self.key in self.tap_keys else None
        self.key, self.blocks = None, []
        self.before.clear()
        return done


class Listener(threading.Thread):
    def __init__(self, settings, on_call, key_down=key_is_down, title=active_window_title, on_hold=None):
        super().__init__(daemon=True)
        self.s, self.on_call, self.key_down, self.title = settings, on_call, key_down, title
        self.on_hold = on_hold              # called once when a hold is long enough to be speech
        self.error, self.stop = None, threading.Event()
        self.level, self.paused = 0.0, False          # how loud it is now; paused while a key is being chosen

    def in_game(self):
        if not self.s.only_when_game_is_active:
            return True
        title = self.title()
        return title == OWN_WINDOW or self.s.game_window_title.lower() in title.lower()

    def held_key(self):
        if self.paused:
            return None
        key = next((k for k in (*self.s.keys, self.s.prepare_key, self.s.explain_key) if self.key_down(k)), None)
        return key if key and self.in_game() else None

    def run(self):
        import sounddevice as sd
        recorder = CallRecorder((self.s.prepare_key, self.s.explain_key))
        announced = False
        while not self.stop.is_set():
            try:
                if self.error:
                    look_for_devices()           # it may have been plugged in again
                with sd.InputStream(samplerate=RATE, channels=1, dtype="float32",
                                    blocksize=BLOCK, device=self.s.microphone) as mic:
                    self.error = None
                    while not self.stop.is_set():
                        block, _ = mic.read(BLOCK)
                        self.level = max(float(np.abs(block).max()), self.level * 0.85)
                        call = recorder.feed(block[:, 0].copy(), self.held_key())
                        holding = recorder.key is not None and recorder.held >= MIN_HOLD
                        if holding and not announced and self.on_hold:
                            self.on_hold(recorder.key)
                        announced = holding
                        if call:
                            self.on_call(*call)
            except Exception as e:          # unplugged or busy: say so, then retry
                if self.error is None:
                    log(f"Microphone problem: {e}")
                self.error, self.level = str(e) or type(e).__name__, 0.0
                self.stop.wait(3)
