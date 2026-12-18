"""The main window of Squad RadioCoach: is it working, the settings, your progress and some help."""
import ctypes
import dataclasses
import os
import queue
import sys
import threading
import tkinter as tk
import traceback
import webbrowser
from tkinter import font, messagebox, ttk

from PIL import Image, ImageDraw, ImageTk

import settings
import speech
from engine import Engine, only_one
from keys import CLEAR, ESCAPE, any_key_down, code_is_down
from listener import OWN_WINDOW
from look import DANGER, INK, NETS, OTHER, RIGHT, WRONG, beta, plate, render
from paths import DATA, HOMEPAGE, LOG, VERSION, log
from progress import LEFT_OUT

rgb = lambda c: "#%02x%02x%02x" % tuple(c)
BACK, SIDE, BOX, EDGE, FAINT = "#14170f", "#1b1f15", "#1f2419", "#343b2a", "#a3a692"
TEXT, GREEN, AMBER, RED = rgb(INK), rgb(RIGHT), rgb(NETS["COMMAND"]), rgb(DANGER)
WIDE, HIGH, MENU = 900, 620, 176
KEY_ROWS = [("LOCAL", "Local voice"), ("SQUAD", "Squad voice"), ("COMMAND", "Command voice"), ("prepare", "Prepare a call"), ("explain", "Explain what I heard")]
DEFAULT = "Windows default"
HELP = [
    ("Talk as always", "Hold your Squad voice key and talk. When you let go, a subtitle shows how a soldier would say it. Your wrong words are in red, above the right ones."),
    ("Prepare a call", "Hold {prepare} and say it your own way. Only this app hears you. Tap {prepare} for a list of common calls."),
    ("Explain what I heard", "Tap {explain} and the last 10 seconds of game sound are explained in plain English."),
    ("No subtitle in the game?", "Set Squad to Borderless. The subtitle can't be shown over Fullscreen. If you run Squad as administrator, run Squad RadioCoach as administrator too."),
    ("Private", "Your voice never leaves this PC and is never saved. Only the words you got wrong are remembered, in the data folder."),
    ("Fair play", "It doesn't read or change the game and never presses keys. It listens to your microphone and your PC's sound and checks if your voice keys are held. "
                  "It is an unofficial fan tool, not made, checked or approved by Offworld Industries or Easy Anti-Cheat."),
]
CREDITS = "English only. Speech model: Parakeet TDT 0.6B v2 by NVIDIA, converted to ONNX by istupakov, licence CC BY 4.0. Other licences: licenses.txt"


class Window(tk.Tk):
    def __init__(self, s, keep=None):
        super().__init__()
        self.keep = keep or {}                # settings that are different for this run only: saved like this
        self.s, self.engine, self.picture, self.state_now = s, None, None, ("missing", "")
        self.k = self.winfo_fpixels("1i") / 96
        self.title(OWN_WINDOW)
        self.configure(bg=BACK)
        self.resizable(False, False)
        w, h = self.z(WIDE), self.z(HIGH)
        self.geometry(f"{w}x{h}+{max(0, (self.winfo_screenwidth() - w) // 2)}+{max(0, (self.winfo_screenheight() - h) // 2 - self.z(30))}")
        dark = ctypes.c_int(1)                # a dark title bar, where Windows has it
        self.update_idletasks()
        ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(int(self.frame(), 16)), 20, ctypes.byref(dark), 4)
        self.face = "Bahnschrift" if "Bahnschrift" in font.families(self) else "Segoe UI"
        self.mark = ImageTk.PhotoImage(logo(self.z(64)))
        self.iconphoto(True, ImageTk.PhotoImage(logo(64)), ImageTk.PhotoImage(logo(32)))
        self._style()
        self.saving, self.chosen, self.waiting = None, None, None
        self.device_names = {}
        self.downloading, self.news = None, queue.Queue()
        self.pages, self.tabs = {}, {}
        self._menu()
        for name, build in (("Radio", self._radio), ("Settings", self._settings), ("Progress", self._progress), ("Help", self._help)):
            page = tk.Frame(self, bg=BACK, padx=self.z(26), pady=self.z(22))
            self.pages[name] = page
            build(page)
        self.open("Radio")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(60, self._tick)
        if speech.have_model():
            self.begin()
        else:
            self._show_state("missing")

    # ---- small parts
    def z(self, n):
        return round(n * self.k)

    def f(self, size, bold=False):
        return (self.face, -self.z(size), "bold" if bold else "normal")

    def _style(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure("TCombobox", fieldbackground=BOX, background=EDGE, foreground=TEXT, arrowcolor=TEXT, bordercolor=EDGE, lightcolor=EDGE, darkcolor=EDGE, padding=self.z(5))
        st.map("TCombobox", fieldbackground=[("readonly", BOX)], foreground=[("readonly", TEXT)], selectbackground=[("readonly", BOX)], selectforeground=[("readonly", TEXT)], bordercolor=[("focus", GREEN)])
        for what, value in (("background", BOX), ("foreground", TEXT), ("selectBackground", EDGE), ("selectForeground", TEXT), ("font", self.f(13))):
            self.option_add(f"*TCombobox*Listbox.{what}", value)
        st.configure("TProgressbar", troughcolor=EDGE, background=GREEN, bordercolor=EDGE, lightcolor=GREEN, darkcolor=GREEN, thickness=self.z(10))

    def label(self, parent, text="", size=13, color=TEXT, bold=False, **kw):
        return tk.Label(parent, text=text, font=self.f(size, bold), fg=color, bg=parent["bg"], anchor="w", justify="left", **kw)

    def button(self, parent, text, command, strong=False, **kw):
        back, front = (GREEN, BACK) if strong else (EDGE, TEXT)
        return tk.Button(parent, text=text, command=command, font=self.f(13, strong), bg=back, fg=front, activebackground=TEXT, activeforeground=BACK, disabledforeground=FAINT,
                         relief="flat", bd=0, padx=self.z(14), pady=self.z(6), cursor="hand2", highlightthickness=self.z(2), highlightbackground=parent["bg"], highlightcolor=TEXT, **kw)

    def switch(self, parent, text, name):
        if not hasattr(self, "switch_off"):
            self.switch_off, self.switch_on = (ImageTk.PhotoImage(toggle(self.z(38), self.z(20), on)) for on in (False, True))
        value = tk.BooleanVar(self, getattr(self.s, name))
        box = tk.Checkbutton(parent, text="  " + text, variable=value, image=self.switch_off, selectimage=self.switch_on, compound="left", indicatoron=False, font=self.f(13), fg=TEXT,
                             bg=BACK, selectcolor=BACK, activebackground=BACK, activeforeground=TEXT, relief="flat", offrelief="flat", overrelief="flat", bd=0, anchor="w", cursor="hand2",
                             highlightthickness=self.z(1), highlightbackground=BACK, highlightcolor=FAINT, command=lambda: self.change(**{name: value.get()}))
        box.value = value
        return box

    def slider(self, parent, text, name, low, high, step, show):
        row = tk.Frame(parent, bg=BACK)
        self.label(row, text).pack(side="left")
        number = self.label(row, show(getattr(self.s, name)), color=FAINT)
        number.pack(side="right")
        bar = tk.Scale(parent, from_=low, to=high, resolution=step, orient="horizontal", showvalue=False, bg=FAINT, troughcolor=EDGE, activebackground=GREEN, highlightthickness=0, bd=0,
                       sliderrelief="flat", width=self.z(10), sliderlength=self.z(18), cursor="hand2")
        bar.set(getattr(self.s, name))

        def moved(value):
            number["text"] = show(float(value))
            if abs(float(value) - getattr(self.s, name)) > step / 2:
                self.change(**{name: round(float(value), 3)})
                self.sample()
        bar["command"] = moved
        return row, bar

    # ---- menu
    def _menu(self):
        side = tk.Frame(self, bg=SIDE)
        side.place(x=0, y=0, width=self.z(MENU), relheight=1)
        tk.Label(side, image=self.mark, bg=SIDE).pack(pady=(self.z(24), self.z(8)))
        tk.Label(side, text="SQUAD", font=self.f(13, True), fg=GREEN, bg=SIDE, pady=0).pack()
        tk.Label(side, text="RADIOCOACH", font=self.f(18, True), fg=TEXT, bg=SIDE, pady=0).pack()
        self.tag, self.plate = (ImageTk.PhotoImage(art) for art in (beta(self.z(22), VERSION), plate(self.z(44))))
        tk.Label(side, image=self.tag, bg=SIDE).pack(pady=(self.z(6), self.z(18)))
        tk.Label(side, image=self.plate, bg=SIDE).pack(side="bottom", pady=(self.z(10), self.z(16)))
        report = tk.Button(side, text="Report a problem", command=lambda: webbrowser.open(HOMEPAGE + "/issues"), font=(*self.f(12)[:2], "underline"), bg=SIDE, fg=AMBER,
                           activebackground=SIDE, activeforeground=TEXT, relief="flat", bd=0, anchor="w", cursor="hand2", highlightthickness=self.z(1), highlightbackground=SIDE, highlightcolor=FAINT)
        report.pack(side="bottom", anchor="w", padx=self.z(14))
        tk.Label(side, text="This is a beta. It can have bugs, mishear you or suggest the wrong words.", font=self.f(12), fg=FAINT, bg=SIDE, justify="left", anchor="w",
                 wraplength=self.z(MENU - 32)).pack(side="bottom", anchor="w", padx=self.z(14), pady=(0, self.z(2)))
        for name in ("Radio", "Settings", "Progress", "Help"):
            tab = tk.Button(side, text=name, command=lambda n=name: self.open(n), font=self.f(14), bg=SIDE, fg=FAINT, activebackground=BOX, activeforeground=TEXT, relief="flat", bd=0,
                            anchor="w", padx=self.z(24), pady=self.z(9), cursor="hand2", highlightthickness=self.z(1), highlightbackground=SIDE, highlightcolor=FAINT)
            tab.pack(fill="x")
            self.tabs[name] = tab

    def open(self, name):
        self._stop_choosing()
        for n, tab in self.tabs.items():
            tab.configure(bg=BACK if n == name else SIDE, fg=TEXT if n == name else FAINT)
        if name == "Progress":
            self._fill_progress()
        for n, page in self.pages.items():    # only one page is there, so the Tab key can't reach the others
            if n == name:
                page.place(x=self.z(MENU), y=0, width=self.z(WIDE - MENU), height=self.z(HIGH))
            else:
                page.place_forget()
        self.pages[name].focus_set()

    # ---- page: is it working, and the last calls
    def _radio(self, page):
        top = tk.Frame(page, bg=BACK)
        top.pack(fill="x")
        self.dot = tk.Canvas(top, width=self.z(16), height=self.z(16), bg=BACK, highlightthickness=0)
        self.dot.pack(side="left", padx=(0, self.z(10)))
        self.status = self.label(top, size=22, bold=True)
        self.status.pack(side="left")
        self.detail = self.label(page, color=FAINT, wraplength=self.z(WIDE - MENU - 56))
        self.detail.pack(fill="x", pady=(self.z(4), self.z(14)))

        self.get = tk.Frame(page, bg=BOX, padx=self.z(20), pady=self.z(18))          # only until the speech model is there
        self.label(self.get, "One download first", 17, bold=True).pack(fill="x")
        self.label(self.get, f"Squad RadioCoach understands speech on your own PC. For that it needs a speech model of {speech.TOTAL // 1_000_000} MB from huggingface.co. "
                             "You download it once, and after that it works without internet.", color=FAINT, wraplength=self.z(620)).pack(fill="x", pady=(self.z(6), self.z(14)))
        self.bar = ttk.Progressbar(self.get, maximum=1)
        self.bar_text = self.label(self.get, color=FAINT)
        self.get_button = self.button(self.get, "Download", self.download, strong=True)
        self.get_button.pack(anchor="w")

        self.live = tk.Frame(page, bg=BACK)
        row = tk.Frame(self.live, bg=BACK)
        row.pack(fill="x")
        self.label(row, "Microphone", color=FAINT).pack(side="left")
        self.meter = tk.Canvas(row, height=self.z(8), bg=EDGE, highlightthickness=0)
        self.meter.pack(side="left", fill="x", expand=True, padx=(self.z(12), 0))
        self.level = self.meter.create_rectangle(0, 0, 0, self.z(8), fill=GREEN, width=0)
        self.last = tk.Label(self.live, bg=BACK)
        self.last.pack(pady=(self.z(18), self.z(14)))
        self.label(self.live, "Last calls", 15, bold=True).pack(fill="x")
        self.list = tk.Frame(self.live, bg=BACK)
        self.list.pack(fill="both", expand=True, pady=(self.z(6), 0))
        self.empty = self.label(self.list, "Nothing yet. You can also try it right here: hold a voice key and talk.", color=FAINT)
        self.empty.pack(fill="x")
        self.rows = []
        self._picture(dict(line="Two infantry on the left, two hundred metres!", tag="SQUAD", notes=[(4, 12, "people")]))

    def _picture(self, shown):
        card = render(screen=(1920, 1080), **{k: v for k, v in shown.items() if k not in ("seconds", "countdown")}).picture
        small = min(1.0, self.z(WIDE - MENU - 60) / card.width, self.z(150) / card.height)
        card = card.resize((round(card.width * small), round(card.height * small)), Image.LANCZOS)
        self.picture = ImageTk.PhotoImage(card)
        self.last["image"] = self.picture

    def _show_state(self, name, detail=""):
        self.state_now = name, detail
        talk = f"hold {' / '.join(self.s.keys)} and talk"
        color, title, text = {
            "missing": (AMBER, "Not ready yet", "The speech model is missing."),
            "loading": (AMBER, "Starting...", "Loading the speech model. This takes a few seconds."),
            "failed": (RED, "Could not start", f"{detail}\nDetails are in {LOG.name}, in the data folder. If this stays, move the Squad RadioCoach folder to a short path like C:\\SquadRadioCoach."),
            "mic": (RED, "No microphone", "Connect one or choose another in Settings. If it is connected, Windows may be blocking it: Windows Settings > Privacy > Microphone > let desktop apps use it."),
            "waiting": (AMBER, "Waiting for Squad", f"Start Squad in Borderless mode and {talk}. You can also try it here in this window."),
            "ready": (GREEN, "On the net", f"Ready. {talk[0].upper() + talk[1:]}."),
            "paused": (AMBER, "Choosing a key", "Squad RadioCoach isn't listening right now."),
        }[name]
        self.dot.delete("all")
        self.dot.create_oval(self.z(2), self.z(2), self.z(14), self.z(14), fill=color, width=0)
        self.status["text"], self.detail["text"] = title, text
        if name in ("missing", "failed") and not speech.have_model():
            self.live.pack_forget()
            self.get.pack(fill="x")
        else:
            self.get.pack_forget()
            self.live.pack(fill="both", expand=True)

    def _add_call(self, call):
        self.empty.pack_forget()
        shown = call["shown"]
        row = tk.Frame(self.list, bg=BOX, padx=self.z(12), pady=self.z(6))
        tag = tk.Label(row, text=call["tag"], font=self.f(11, True), fg=rgb(NETS.get(call["tag"], OTHER)), bg=BOX, width=9, anchor="w")
        tag.pack(side="left", anchor="n", pady=(self.z(2), 0))
        words = tk.Frame(row, bg=BOX)
        words.pack(side="left", fill="x", expand=True)
        wide = self.z(540)
        self.label(words, call["said"] or "(nothing clear heard)", 12, FAINT, wraplength=wide).pack(fill="x")
        answer, color = (shown["line"].split("\n")[0], TEXT) if shown else ("Good as it is", GREEN) if call["good"] else ("No suggestion", FAINT)
        self.label(words, answer, 14, color, wraplength=wide).pack(fill="x")
        before = self.rows[0] if self.rows else None
        row.pack(fill="x", pady=(0, self.z(5)), **({"before": before} if before else {}))
        self.rows.insert(0, row)
        for old in self.rows[5:]:
            old.destroy()
        del self.rows[5:]
        if shown:
            self._picture(shown)

    # ---- download
    def download(self):
        if self.downloading:
            self.downloading.set()
            return
        stop = self.downloading = threading.Event()
        self.get_button["text"] = "Pause"
        self.bar.pack(fill="x", before=self.get_button)
        self.bar_text.pack(fill="x", pady=(self.z(6), self.z(12)), before=self.get_button)

        def run():
            try:
                speech.download(lambda done, total: self.news.put(("part", done, total)), stop.is_set)
                self.news.put(("done",))
            except speech.Stopped:
                self.news.put(("paused",))
            except Exception as e:
                log(traceback.format_exc())
                self.news.put(("error", str(e)))
        threading.Thread(target=run, daemon=True).start()

    def _download_news(self):
        latest = None
        while not self.news.empty():
            latest = self.news.get()
            if latest[0] == "part":
                self.bar["value"] = latest[1] / latest[2]
        if not latest:
            return
        if latest[0] == "part":
            self.bar_text.configure(text=f"{latest[1] // 1_000_000} of {latest[2] // 1_000_000} MB" if latest[1] < latest[2] else "Checking...", fg=FAINT)
            return
        self.downloading = None
        self.get_button["text"] = "Continue"
        if latest[0] == "done":
            self.begin()
        elif latest[0] == "paused":
            self.bar_text.configure(text="Paused. It goes on from here.", fg=FAINT)
        else:
            self.bar_text.configure(text=latest[1], fg=rgb(WRONG))

    # ---- page: settings
    def _settings(self, page):
        self.label(page, "Settings", 22, bold=True).pack(fill="x")
        self.hint = self.label(page, "Use the same voice keys as in Squad. Click a key to change it.", color=FAINT)
        self.hint.pack(fill="x", pady=(self.z(4), self.z(12)))
        both = tk.Frame(page, bg=BACK)
        both.pack(fill="both", expand=True)
        both.columnconfigure((0, 1), weight=1, uniform="half")
        left, right = tk.Frame(both, bg=BACK), tk.Frame(both, bg=BACK)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, self.z(18)))
        right.grid(row=0, column=1, sticky="nsew", padx=(self.z(18), 0))

        self.key_buttons = {}
        for name, text in KEY_ROWS:
            row = tk.Frame(left, bg=BACK)
            row.pack(fill="x", pady=(0, self.z(6)))
            self.label(row, text, color=rgb(NETS[name]) if name in NETS else TEXT).pack(side="left")
            key = self.button(row, "", lambda n=name: self._choose(n), width=11)
            key.pack(side="right")
            self.key_buttons[name] = key
        self._show_keys()
        self.mic_box = self._device(left, "Microphone", "microphone")
        self.speaker_box = self._device(left, "Speakers or headset (for explaining what you heard)", "speaker")

        for row, bar in (self.slider(right, "Height on the screen", "vertical_position", 0.0, 0.95, 0.01, lambda v: f"{v * 100:.0f}% from the top"),
                         self.slider(right, "Subtitle size", "size", 0.6, 2.0, 0.05, lambda v: f"{v * 100:.0f}%"),
                         self.slider(right, "Time on the screen", "seconds_on_screen", 2.0, 12.0, 0.5, lambda v: f"{v:g} s or more")):
            row.pack(fill="x")
            bar.pack(fill="x", pady=(self.z(4), self.z(12)))
        self.button(right, "Show a test subtitle", self.sample).pack(anchor="w", pady=(0, self.z(14)))
        for text, name in (("Only while Squad is in front", "only_when_game_is_active"), ("Show my wrong words", "show_what_you_said"),
                           ("Say when a call was good", "show_tick_when_correct"), ("Relaxed wording on local voice", "relaxed_local")):
            self.switch(right, text, name).pack(fill="x", pady=(0, self.z(6)))

    def _device(self, parent, text, name):
        self.label(parent, text, color=FAINT, size=12).pack(fill="x", pady=(self.z(10), self.z(4)))
        box = ttk.Combobox(parent, state="readonly", font=self.f(13), values=[DEFAULT])
        box.set((getattr(self.s, name) or DEFAULT).removesuffix(", MME"))
        box.pack(fill="x")
        box["postcommand"] = self._devices

        def picked(_):
            box.selection_clear()
            self.change(**{name: self.device_names.get(box.get())})
        box.bind("<<ComboboxSelected>>", picked)
        return box

    def _devices(self):
        if self.engine and self.state_now[0] not in ("loading", "failed"):
            try:
                mics, speakers = self.engine.devices()
            except Exception:
                log(traceback.format_exc())
                return
            self.device_names = {name.removesuffix(", MME"): name for name in (*mics, *speakers)}      # "MME" says nothing to a player
            self.mic_box["values"], self.speaker_box["values"] = [DEFAULT, *(m.removesuffix(", MME") for m in mics)], [DEFAULT, *speakers]

    def _show_keys(self):
        now = {**{channel: key for key, channel in self.s.keys.items()}, "prepare": self.s.prepare_key, "explain": self.s.explain_key}
        for name, button in self.key_buttons.items():
            button.configure(text="Press a key" if name == self.chosen else now.get(name, "Off"), bg=AMBER if name == self.chosen else EDGE, fg=BACK if name == self.chosen else TEXT)

    def _choose(self, name):
        self.chosen, self.waiting = name, True            # waiting: for every key to be let go first
        if self.engine and self.engine.listener:
            self.engine.listener.paused = True
        self.hint.configure(text="Press the new key or mouse button. Esc = cancel" + (", Delete = off." if name in NETS else "."), fg=AMBER)
        self._show_keys()

    def _stop_choosing(self, note=""):
        if self.chosen is None and not note:
            return
        self.chosen = None
        if self.engine and self.engine.listener:
            self.engine.listener.paused = False
        self.hint.configure(text=note or "Use the same voice keys as in Squad. Click a key to change it.", fg=rgb(WRONG) if note else FAINT)
        self._show_keys()

    def _look_for_key(self):
        key, off = any_key_down(), any(map(code_is_down, CLEAR))
        if self.waiting:
            self.waiting = bool(key)
            return
        if code_is_down(ESCAPE) or self.focus_displayof() is None:
            self._stop_choosing()
        elif key or off and self.chosen in NETS:
            self._set_key(self.chosen, key)

    def _set_key(self, name, key):
        keys = {k: c for k, c in self.s.keys.items() if c != name}
        taken = {**keys, **{k: n for k, n in ((self.s.prepare_key, "prepare"), (self.s.explain_key, "explain")) if n != name}}
        if key in taken:
            self._stop_choosing(f"{key} is already used for: {dict(KEY_ROWS)[taken[key]]}.")
        elif not key and not keys:
            self._stop_choosing("At least one voice key is needed.")
        elif name in NETS:
            found = {**keys, **({key: name} if key else {})}
            self.change(keys=dict(sorted(found.items(), key=lambda k: list(NETS).index(k[1]) if k[1] in NETS else 9)))
            self._stop_choosing()
        else:
            self.change(**{f"{name}_key": key})
            self._stop_choosing()

    def change(self, **new):
        self.keep = {k: v for k, v in self.keep.items() if k not in new}
        try:
            self.s = settings.check({**dataclasses.asdict(self.s), **new})
        except SystemExit as e:
            messagebox.showerror(OWN_WINDOW, str(e))
            return
        if self.engine:
            self.engine.apply(self.s)
        if self.saving:
            self.after_cancel(self.saving)
        self.saving = self.after(300, self._save)

    def _save(self):
        self.saving = None
        try:
            settings.save(dataclasses.replace(self.s, **self.keep))
        except OSError as e:
            log(f"Could not save the settings: {e}")
            messagebox.showwarning(OWN_WINDOW, f"Your settings work, but they could not be saved:\n{e}")

    def sample(self):
        if self.engine:
            self.engine.screen.put(dict(line="Contact north! Two infantry!", tag="SQUAD", notes=[(19, 27, "people")], ask="how far?", seconds=self.s.seconds_on_screen))

    # ---- page: progress
    def _progress(self, page):
        self.label(page, "Progress", 22, bold=True).pack(fill="x")
        self.score = self.label(page, color=FAINT)
        self.score.pack(fill="x", pady=(self.z(4), self.z(14)))
        self.table = tk.Frame(page, bg=BACK)
        self.table.pack(fill="both", expand=True)

    def _fill_progress(self):
        for old in self.table.winfo_children():
            old.destroy()
        lessons = list(self.engine.progress.lessons.values()) if self.engine else []
        fixed = sum(x["fixed"] for x in lessons)
        self.score["text"] = f"{fixed} of {len(lessons)} words fixed." if lessons else "Words you get wrong appear here. Say one right later, and it counts as fixed."
        lessons.sort(key=lambda x: (x["fixed"], -x["times"]))
        for i, x in enumerate(lessons[:13]):
            often = x["times"]
            wrong = "you left it out" if x["said"] == LEFT_OUT else f"not “{x['said']}”"
            for column, (text, color) in enumerate(((x["right"], GREEN if x["fixed"] else TEXT), (wrong, FAINT), (f"wrong {often} time{'s' * (often != 1)}", FAINT),
                                                    ("Fixed" if x["fixed"] else "Still to fix", GREEN if x["fixed"] else AMBER))):
                cell = self.label(self.table, text if len(text) < 34 else text[:32] + "...", 13, color, bold=column == 0)
                cell.configure(bg=BOX if i % 2 == 0 else BACK, padx=self.z(10), pady=self.z(6))
                cell.grid(row=i, column=column, sticky="nsew")
                self.table.columnconfigure(column, weight=1)
        if len(lessons) > 13:
            self.score["text"] += f" The {13} most important are shown."

    # ---- page: help
    def _help(self, page):
        self.label(page, "Help", 22, bold=True).pack(fill="x", pady=(0, self.z(10)))
        self.help_texts = []
        for title, text in HELP:
            self.label(page, title, 14, bold=True).pack(fill="x")
            body = self.label(page, color=FAINT, wraplength=self.z(WIDE - MENU - 56))
            body.pack(fill="x", pady=(self.z(1), self.z(9)))
            self.help_texts.append((body, text))
        row = tk.Frame(page, bg=BACK)
        row.pack(fill="x", pady=(self.z(2), self.z(8)))
        self.button(row, "Open the data folder", self._open_data).pack(side="left")
        self.button(row, "Website and source code", lambda: webbrowser.open(HOMEPAGE)).pack(side="left", padx=(self.z(8), 0))
        self.button(row, "About the speech model", lambda: webbrowser.open("https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2")).pack(side="left", padx=self.z(8))
        self.label(page, CREDITS, 11, FAINT, wraplength=self.z(WIDE - MENU - 56)).pack(fill="x")

    def _open_data(self):
        try:
            DATA.mkdir(parents=True, exist_ok=True)
            os.startfile(DATA)
        except OSError as e:
            messagebox.showerror(OWN_WINDOW, str(e))

    # ---- life of the window
    def begin(self):
        self._show_state("loading")
        self.engine = Engine(self.s)
        self.engine.start()

    def _tick(self):
        self.after(60, self._tick)
        self._download_news()
        for body, text in self.help_texts:
            new = text.format(prepare=self.s.prepare_key, explain=self.s.explain_key)
            if body["text"] != new:
                body["text"] = new
        if not self.engine:
            return
        while not self.engine.events.empty():
            kind, *what = self.engine.events.get()
            if kind == "state":
                self._show_state(*what)
                if what[0] == "ready":
                    self.engine.screen.put(dict(line="Bad comms get squads killed.", tag="RADIO CHECK", hero=True, seconds=4, tip=f"Hold {' / '.join(self.s.keys)} and talk"))
            else:
                self._add_call(what[0])
        listener = self.engine.listener
        if self.chosen:
            self._look_for_key()
        if listener and self.state_now[0] not in ("loading", "failed"):
            state = "paused" if listener.paused else "mic" if listener.error else "ready" if listener.in_game() and self.focus_displayof() is None else "waiting" if self.s.only_when_game_is_active else "ready"
            if (state, " / ".join(self.s.keys)) != getattr(self, "shown_state", None):
                self.shown_state = state, " / ".join(self.s.keys)
                self._show_state(state)
            self.meter.coords(self.level, 0, 0, self.meter.winfo_width() * min(1.0, listener.level * 1.6), self.z(8))

    def close(self):
        if self.saving:
            self.after_cancel(self.saving)
            self._save()
        if self.downloading:
            self.downloading.set()
        if self.engine:
            self.engine.close()
        self.destroy()

    def report_callback_exception(self, *error):
        log("".join(traceback.format_exception(*error)))


def logo(size):
    """The speaker of the field radio."""
    n = size * 4
    art = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(art)
    d.rounded_rectangle((0, 0, n - 1, n - 1), n // 7, fill=(52, 59, 40, 255))
    d.ellipse((n * .1, n * .1, n * .9, n * .9), fill=(12, 14, 9, 255), outline=(112, 118, 88, 255), width=max(1, n // 40))
    step = n * .098 if size >= 48 else n * .15
    for gx in range(-5, 6):
        for gy in range(-5, 6):
            x, y = n / 2 + (gx + (gy % 2) / 2) * step, n / 2 + gy * step * .88
            if (x - n / 2) ** 2 + (y - n / 2) ** 2 < (n * .34) ** 2:
                d.ellipse((x - step * .31, y - step * .31, x + step * .31, y + step * .31), fill=(*NETS["SQUAD"], 255))
    return art.resize((size, size), Image.LANCZOS)


def toggle(w, h, on):
    art = Image.new("RGBA", (w * 4, h * 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(art)
    d.rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), h * 2, fill=(*NETS["SQUAD"], 255) if on else (70, 76, 58, 255))
    x = (w - h) * 4 if on else 0
    d.ellipse((x + 12, 12, x + h * 4 - 12, h * 4 - 12), fill=(*INK, 255))
    return art.resize((w, h), Image.LANCZOS)


def main():
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SquadRadioCoach")
    sys.excepthook = lambda *error: log("".join(traceback.format_exception(*error)))
    threading.excepthook = lambda e: log("".join(traceback.format_exception(e.exc_type, e.exc_value, e.exc_traceback)))
    if not only_one() and "--second" not in sys.argv:          # for tests
        window = ctypes.windll.user32.FindWindowW("TkTopLevel", OWN_WINDOW)
        if window:                            # show the one that is already running
            ctypes.windll.user32.ShowWindow(window, 9)
            ctypes.windll.user32.SetForegroundWindow(window)
        else:
            ctypes.windll.user32.MessageBoxW(None, "Squad RadioCoach is already running. Close the other one first.", OWN_WINDOW, 0x40)
        return
    try:
        s = settings.load()
    except (SystemExit, TypeError) as e:
        log(f"Settings: {e}")
        root = tk.Tk()
        root.withdraw()
        again = messagebox.askyesno(OWN_WINDOW, f"The settings can't be read.\n\n{e}\n\nStart with the normal settings? The old file is kept as config.broken.")
        root.destroy()
        if not again:
            return
        settings.PATH.replace(settings.PATH.with_suffix(".broken"))
        s = settings.load()
    keep = {}
    if "--anywhere" in sys.argv:
        keep = {"only_when_game_is_active": s.only_when_game_is_active}
        s = dataclasses.replace(s, only_when_game_is_active=False)
    try:
        window = Window(s, keep)
    except Exception as e:                    # without a window nobody would know why nothing happens
        log(traceback.format_exc())
        ctypes.windll.user32.MessageBoxW(None, f"Squad RadioCoach could not start.\n\n{e}\n\nDetails: {LOG}", OWN_WINDOW, 0x10)
        return
    window.mainloop()


if __name__ == "__main__":
    main()
