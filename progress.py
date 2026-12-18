"""Remembers which words the player gets wrong, and notices when they get them right.

A lesson is one mistake: what the player said, and every right way to say it.
Getting it right is rewarded once. Getting it wrong after that opens the lesson again,
so the next time it is right is rewarded too.
"""
import json
import os
import re
from pathlib import Path

from coach import FIX, SMALL, coach
from paths import DATA, log
from phrases import LETTERS, clean

PATH = DATA / "progress.json"
LEFT_OUT = "+"                # how coach() marks a word that was missing
# ways to say it that are just as good: either one counts
SAME = [("contact", "eyes on"), ("need", "requesting"), ("no contact", "nothing seen"), ("lost visual", "no eyes", "no visual"), ("move", "move out")]
NOT_IT = {"no", "not", "don't", "never", "break", "breaking", "lost"}        # "no contact" is not "contact"
PLACES = {"north", "south", "east", "west", "left", "right", "rear", "front", *LETTERS}


def _words(text):
    words = re.findall(r"[a-z0-9]+(?:'[a-z]+)?", clean(text).lower())
    return [re.sub(r"^(helo|jet|vehicle)s$", r"\1", w) for w in words]


def _core(right):
    """The part that is the same every time: "grid" for "grid Hotel 4"."""
    words = _words(right)
    if words[:1] == ["contact"]:
        return "contact"
    if words and words[0] in LETTERS:
        return "grid"                         # only the letter was wrong: "grid H4"
    cut = next((i for i, w in enumerate(words) if w in PLACES or w.isdigit()), None)
    if cut is not None:
        words = words[:cut]
        while words and words[-1] in SMALL:
            words.pop()
    return " ".join(words)


def lesson_key(right):
    """"grid Hotel 4" and "grid Delta 7" are one lesson, and so are "Contact" and "Eyes on"."""
    core = _core(right)
    return next((ways[0] for ways in SAME if core in ways), core)


def _said(key, words):
    """The right words that the player used, or "". The opposite does not count."""
    for way in next((ways for ways in SAME if key in ways), (key,)):
        want = way.split()
        for i in range(len(words) - len(want) + 1):
            if words[i:i + len(want)] == want and not (i and words[i - 1] in NOT_IT):
                if key != "out" or i + 1 == len(words):          # "I'm out, need ammo" does not end the talk
                    return way
    return ""


class Progress:
    def __init__(self, path=PATH):
        self.path, self.lessons = Path(path), {}
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            self.lessons = {k: self._checked(v) for k, v in saved.items()}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
            log(f"Could not read {self.path.name}, so your progress starts fresh: {e}")
            self.lessons = {}
            try:
                self.path.replace(self.path.with_suffix(".broken"))
            except OSError:
                pass

    @staticmethod
    def _checked(v):
        return dict(said=str(v["said"]), right=str(v["right"]), key=str(v["key"]), ways=[str(w) for w in v["ways"]],
                    times=int(v["times"]), fixed=v["fixed"] is True, rewards=int(v["rewards"]))

    def _wrong(self, said, pieces, options):
        """Notes every mistake in this call. Returns (the lessons it belongs to, the ones that were fixed before)."""
        missed, slipped, others = {}, [], None
        for p in pieces:
            key, wrong = lesson_key(p.right) if p.kind == FIX else "", p.text.strip(" ,.!?").lower()
            if not key or key == lesson_key(wrong):
                continue
            # the place is different each time, and a missing word has no words of its own
            name = f"> {key}" if wrong == LEFT_OUT or _core(p.right).split() != _words(p.right) else wrong
            if name in missed:
                continue
            if others is None:
                others = [(o, coach(said, o)[0]) for o in options]
            ways = {key} | {lesson_key(q.right) for _, found in others for q in found if q.kind == FIX and q.text == p.text}
            if _words(wrong) == _words(said):                  # the whole call was wrong: any suggestion is right
                ways |= {lesson_key(o) for o, _ in others}
            old = self.lessons.get(name)
            if old["fixed"] if old else any(x["fixed"] and x["key"] == key for x in self.lessons.values()):
                slipped.append(name)
            old = old or dict(ways=[], times=0, rewards=0)
            self.lessons[name] = missed[name] = dict(
                said=wrong, right=p.right if _words(p.right) == _core(p.right).split() else _core(p.right), key=key,
                ways=sorted({*old["ways"], *ways} - {""}), times=old["times"] + 1, fixed=False, rewards=old["rewards"])
        return missed, [missed[name] for name in slipped]

    def update(self, said, pieces=(), options=(), clear=True):
        """Takes one call, what coach() made of it, and all the right ways to say it. Returns (won, slipped).

        won: wrong before and right now, as {right words that were used: what was said before}.
        slipped: the lessons that were right before and are wrong again now.
        clear=False: the call was not understood, so nothing in it counts as right.
        """
        missed, slipped = self._wrong(said, pieces, options)
        wrong_now = {x["key"] for x in missed.values()}
        won, words = {}, _words(said) if clear else []
        for name, lesson in self.lessons.items():
            if lesson["fixed"] or name in missed:
                continue
            used = next(filter(None, (_said(way, words) for way in lesson["ways"] if way not in wrong_now)), "")
            if used:
                lesson["fixed"] = True
                lesson["rewards"] += 1
                won[lesson["right"] if used == _core(lesson["right"]) else used] = lesson["said"]
        if missed or won:
            self._save()
        return won, slipped

    def _save(self):
        new = self.path.with_suffix(".new")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            new.write_text(json.dumps(self.lessons, indent=1, ensure_ascii=False), encoding="utf-8")
            os.replace(new, self.path)        # never leaves half a file behind
        except OSError as e:
            log(f"Could not save your progress: {e}")


def names(won):
    return ", ".join(f"“{right}”" for right in won)


def instead(said):
    """What the player said before: the reason for the reward."""
    return "You used to leave it out." if said == LEFT_OUT else f"You used to say “{said}”."


def slip(lesson):
    if lesson["said"] == LEFT_OUT:
        return f"Slipped again: you left out “{lesson['right']}”."
    return f"Slipped again: “{lesson['said']}” should be “{lesson['right']}”."
