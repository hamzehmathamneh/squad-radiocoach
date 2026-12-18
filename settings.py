"""Loads config.json and checks every value before anything uses it."""
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from keys import KEYS
from paths import CONFIG as PATH

CHANNELS = {"V": "LOCAL", "B": "SQUAD", "G": "COMMAND"}          # the keys Squad starts with


@dataclass(frozen=True)
class Settings:
    keys: dict
    prepare_key: str = "F8"
    explain_key: str = "F9"
    only_when_game_is_active: bool = True
    game_window_title: str = "squad"
    microphone: int | str | None = None
    speaker: str | None = None
    cpu_threads: int = field(default_factory=lambda: min(4, max(2, (os.cpu_count() or 4) // 4)))     # most is left to the game
    seconds_on_screen: float = 4.5
    vertical_position: float = 0.74
    size: float = 1.0
    relaxed_local: bool = False   # True: friendlier wording on local voice; False: the same military wording everywhere
    show_what_you_said: bool = True
    show_tick_when_correct: bool = False


def load(path=PATH):
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raw = {}
    except json.JSONDecodeError as e:
        raise SystemExit(f"config.json has a typo on line {e.lineno}: {e.msg}")
    if not isinstance(raw, dict):
        raise SystemExit("config.json is not a list of settings.")
    return check(raw)


def check(raw):
    """Turns plain values into Settings, or stops with a message that says what is wrong."""
    unknown = set(raw) - set(Settings.__dataclass_fields__)
    if unknown:
        raise SystemExit(f"config.json has unknown settings: {', '.join(sorted(unknown))}")
    keys = raw.get("keys", CHANNELS)
    if not isinstance(keys, dict) or not keys:
        raise SystemExit("config.json: 'keys' needs at least one voice key.")
    keys = {str(k).upper(): str(v) for k, v in keys.items()}
    s = Settings(**{**raw, "keys": keys, "prepare_key": str(raw.get("prepare_key", "F8")).upper(),
                    "explain_key": str(raw.get("explain_key", "F9")).upper()})
    used = [*keys, s.prepare_key, s.explain_key]
    for key in used:
        if key not in KEYS:
            raise SystemExit(f"config.json: there is no key called {key}.")
        if used.count(key) > 1:
            raise SystemExit(f"config.json: {key} is used for two things.")
    for name in ("only_when_game_is_active", "relaxed_local", "show_what_you_said", "show_tick_when_correct"):
        if not isinstance(getattr(s, name), bool):
            raise SystemExit(f"config.json: {name} must be true or false, without quotes.")
    for name, low, high in (("cpu_threads", 1, 32), ("seconds_on_screen", 1, 30), ("vertical_position", 0, 0.95), ("size", 0.6, 2)):
        value = getattr(s, name)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise SystemExit(f"config.json: {name} must be from {low} to {high}.")
    if not isinstance(s.cpu_threads, int):
        raise SystemExit("config.json: cpu_threads must be a whole number.")
    if not isinstance(s.game_window_title, str) or not s.game_window_title.strip():
        raise SystemExit("config.json: game_window_title must be text.")
    for name, kinds in (("microphone", (int, str)), ("speaker", str)):
        if getattr(s, name) is not None and not isinstance(getattr(s, name), kinds):
            raise SystemExit(f"config.json: {name} must be a name, or null for the Windows default.")
    return s


def save(s, path=PATH):
    """Never leaves half a file behind."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    new.write_text(json.dumps(asdict(s), indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(new, path)
