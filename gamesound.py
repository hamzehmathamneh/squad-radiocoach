"""Remembers the last seconds of sound this PC played, so F9 can explain it.

It records what Windows sends to your speakers, not the game itself. The sound
stays in memory, is overwritten all the time, and is never saved or sent.
"""
import collections
import ctypes
import threading
import traceback

import numpy as np

from paths import log

RATE = 16000
BLOCK = 1600                # 0.1 s
MEMORY = 25                 # seconds


class GameSound(threading.Thread):
    def __init__(self, speaker=None, allowed=lambda: True):
        super().__init__(daemon=True)
        self.speaker, self.allowed = speaker, allowed          # allowed: is the game in front?
        self.blocks = collections.deque(maxlen=round(MEMORY * RATE / BLOCK))
        self.error, self.stop = None, threading.Event()
        self.speakers = []                  # the names of all speakers, once it runs

    def last(self, seconds):
        """The newest sound, oldest first."""
        blocks = list(self.blocks)[-max(1, round(seconds * RATE / BLOCK)):]
        return np.concatenate(blocks) if blocks else np.zeros(0, np.float32)

    def run(self):
        while not self.stop.is_set():
            try:
                self._record()
            except Exception as e:          # device unplugged or changed: say so once, then retry
                if self.error is None and not self.stop.is_set():
                    self.error = str(e) or type(e).__name__
                    log(f"Can't listen to the game's sound: {traceback.format_exc()}")
                self.stop.wait(3)

    def _record(self):
        import soundcard as sc              # here, because it must start in the thread that uses it
        ctypes.windll.ole32.CoInitializeEx(None, 0)          # soundcard only does this in the first thread
        self.speakers = [s.name for s in sc.all_speakers()]
        name = self.speaker or sc.default_speaker().id
        source = sc.get_microphone(name, include_loopback=True)
        if not source.isloopback:
            raise OSError(f"no speaker called {name}")
        with source.recorder(samplerate=RATE, channels=1, blocksize=BLOCK) as recorder:
            self.error, count = None, 0
            while not self.stop.is_set():
                block = recorder.record(numframes=BLOCK)[:, 0].astype(np.float32)
                if count % 5 == 0:
                    keep = self.allowed()
                if keep:
                    self.blocks.append(block)
                else:
                    self.blocks.clear()
                count += 1
                if count % 30 == 0 and not self.speaker and sc.default_speaker().id != name:
                    return                  # you switched to another headset: follow it
