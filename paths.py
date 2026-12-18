"""Where things are kept.

The portable app keeps everything in a "data" folder next to SquadRadioCoach.exe, so deleting
the folder removes it completely. If that folder is read-only, AppData is used instead.
"""
import os
import sys
from pathlib import Path

VERSION = "0.9.0"
HOMEPAGE = "https://github.com/hamzehmathamneh/squad-radiocoach"
PORTABLE = getattr(sys, "frozen", False)
HOME = Path.home() / ".radio-coach"           # used when it runs from the source code


def _can_write(folder):
    try:
        folder.mkdir(parents=True, exist_ok=True)
        test = folder / ".test"
        test.write_bytes(b"")
        test.unlink()
        return True
    except OSError:
        return False


def _data():
    if not PORTABLE:
        return HOME
    beside = Path(sys.executable).parent / "data"
    return beside if _can_write(beside) else Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SquadRadioCoach"


DATA = _data()
CONFIG = DATA / "config.json" if PORTABLE else Path(__file__).with_name("config.json")
LOG = DATA / "errors.log"


def log(text):
    """Writes down what went wrong. What players say is never written here."""
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        if LOG.exists() and LOG.stat().st_size > 500_000:
            LOG.unlink()
        with LOG.open("a", encoding="utf-8") as f:
            f.write(text.rstrip() + "\n")
    except OSError:
        pass
