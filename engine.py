"""Runs Squad RadioCoach in the background: microphone, game sound, speech to text and the subtitle.

It knows nothing about the main window. What happens is put in `events`, for anybody who wants to show it:
("state", "loading" | "ready" | "failed", details) and ("call", what was heard and shown).
"""
import ctypes
import itertools
import queue
import threading
import time
import traceback

from app import LISTEN_BACK, PREPARE_SECONDS, card, heard_text, is_local, meaning_card, prepared_card
from calls import QUICK
from gamesound import GameSound
from listener import RATE, Listener, look_for_devices, microphones
from paths import log
from phrases import review
from progress import Progress
from speech import Transcriber

LEAD_IN = 2                   # and what was said just before you held it


class Engine:
    def __init__(self, s):
        self.s, self.events = s, queue.Queue()
        self.calls, self.screen = queue.Queue(maxsize=3), queue.Queue()
        self.progress, self.taught = Progress(), set()
        self.pages = itertools.cycle(QUICK)
        self.transcriber = self.listener = self.sound = None
        self.stop = threading.Event()

    # ---- starting, changing, stopping
    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        self.events.put(("state", "loading", ""))
        try:
            self.transcriber = Transcriber(self.s.cpu_threads)
        except Exception as e:
            log(traceback.format_exc())
            self.events.put(("state", "failed", str(e) or type(e).__name__))
            return
        threading.Thread(target=self._subtitle, daemon=True).start()
        self._listen()
        self.events.put(("state", "ready", ""))
        self._work()

    def _listen(self):
        self.listener = Listener(self.s, self._on_call, on_hold=self._on_hold)
        self.sound = GameSound(self.s.speaker, allowed=self.listener.in_game)
        self.sound.start()
        self.listener.start()

    def _hush(self):
        for thread in (self.listener, self.sound):
            if thread:
                thread.stop.set()
        for thread in (self.listener, self.sound):
            if thread and thread.is_alive():
                thread.join(2)

    def apply(self, s):
        """Uses new settings right away."""
        old, self.s = self.s, s
        if not self.listener:
            return                            # still loading: it will start with the new ones
        if (old.keys, old.prepare_key, old.explain_key, old.microphone, old.speaker) != (s.keys, s.prepare_key, s.explain_key, s.microphone, s.speaker):
            self._hush()
            self._listen()
        self.listener.s = s

    def devices(self):
        """(microphones, speakers) that are plugged in now."""
        if not self.listener:
            return [], []
        speakers = self.sound.speakers
        self._hush()
        try:
            if not self.listener.is_alive():
                look_for_devices()
            return microphones(), speakers
        finally:
            self._listen()

    def close(self):
        self.stop.set()
        self._hush()

    # ---- from the microphone
    def _on_call(self, key, audio):
        game = None
        if key == self.s.explain_key:
            game = self.sound.last(LISTEN_BACK if audio is None else len(audio) / RATE + LEAD_IN)
        try:
            self.calls.put_nowait((key, audio, game))
        except queue.Full:
            pass                              # falling behind: old advice is useless anyway

    def _on_hold(self, key):
        waiting = dict(line="Listening...", seconds=21, countdown=False)
        if key == self.s.prepare_key:
            self.screen.put(dict(waiting, tag="PREPARE", heard="Only this app hears you", tip="Say it your own way, then let go."))
        elif key == self.s.explain_key:
            self.screen.put(dict(waiting, tag="MEANING", heard="The game and your mic", tip="Let go when they finish, or repeat what you heard."))

    # ---- one call at a time
    def _work(self):
        while not self.stop.is_set():
            try:
                call = self.calls.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                self._one(*call)
            except Exception:                 # one strange sentence must not end the app
                log(traceback.format_exc())

    def _one(self, key, audio, game):
        s, verdict = self.s, ""
        if audio is None and key == s.prepare_key:             # tapped: common calls
            title, _, lines = next(p for p in self.pages if p[0] != "LOCAL" or s.relaxed_local)
            self.screen.put(dict(line="\n".join(lines), tag=title, tip=f"Tap {s.prepare_key} for more, or hold it and talk.", seconds=PREPARE_SECONDS))
            return
        started = time.perf_counter()
        if key == s.explain_key:
            said, tag = heard_text(game, audio, self.transcriber), "MEANING"
            shown = meaning_card(said, s)
        elif key == s.prepare_key:
            said, tag = self.transcriber.text(audio), "PREPARE"
            shown = prepared_card(said, s, self.taught)
        elif key in s.keys:
            said, tag = self.transcriber.text(audio), s.keys[key]
            shown = card(said, tag, s, self.progress, self.taught)
            if said and not shown:
                verdict = review(said, local=is_local(tag, s))[0]
        else:
            return                            # the keys were changed in the meantime
        if shown:
            self.screen.put(shown)
        self.events.put(("call", dict(tag=tag, said=said, shown=shown, good=verdict == "good", took=time.perf_counter() - started)))

    # ---- the subtitle, which needs a thread of its own
    def _subtitle(self):
        from overlay import Overlay
        ui = Overlay(self.s.vertical_position, self.s.size)
        while not self.stop.is_set():
            latest = None
            while not self.screen.empty():
                latest = self.screen.get()
            try:
                if latest:
                    ui.y, ui.scale = self.s.vertical_position, self.s.size
                    ui.show(**latest)
                ui.tick()
            except Exception:
                log(traceback.format_exc())
                time.sleep(0.5)


def only_one():
    """False when Squad RadioCoach is already running. Also lets the game go first."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW(None, False, "RadioCoachSingleInstance")
    if ctypes.get_last_error() == 183:
        return False
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.SetPriorityClass(ctypes.c_void_p(k32.GetCurrentProcess()), 0x4000)   # below normal
    return True
