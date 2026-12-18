"""Turns soldier talk into everyday English, for players who are new to Squad.

explain(text) only swaps words it knows and leaves the rest of the sentence as
it was said, so it can never add something that nobody said.
"""
import re

from phrases import GRID, LETTERS, _polish, clean
from terms import ABOUT, PLAIN, SWAPPED


EASY = {"OVER", "OUT", "ROGER", "COPY", "GRID", "CONTACT"}      # explained last


def _grid(m):
    word = m[1] or LETTERS[ord(m[4] or m[7] or m[9]) - 97]
    number, keypad = m[2] or m[5] or m[8] or m[10], m[3] or m[6] or m[11]
    where = re.match(r"(?:on|at|in|near|around|from|to) ", m[0])
    return f"{where[0] if where else ''}map square {word[0].upper()}{number}" + (f", part {keypad}" if keypad else "")


def explain(text):
    """Returns (the same in plain English, [(word, meaning), ...])."""
    t = re.sub(r"\bA\.?T\.?(?= |[.,!?]|$)(?! \d)", "anti-tank", text)       # before lower case makes it "at"
    anti_tank = t != text
    t = re.sub(r"\b(?:u+h+m*|u+m+|e+r+m*)\b[,.]? ?", "", clean(t))
    t = re.sub(r"\b(put|the|that|this|no|another|last|good|next|every|which) 1\b", r"\1 one", t)
    swapped, used = [], []                     # swapped text is hidden so later rules leave it alone

    def swap(pattern, plain, words):
        def put(m):
            swapped.append(plain(m) if callable(plain) else m.expand(plain))
            used.append((m.start(), words))
            return chr(0xE000 + len(swapped) - 1)
        return re.sub(pattern, put, t)

    t = swap(GRID.pattern, _grid, "GRID KEYPAD" if re.search(r"keypad|key pad|\bkp\b", t) else "GRID")
    for pattern, plain, words in PLAIN:
        t = swap(pattern, plain, words)
    while re.search(f"[{SWAPPED}]", t):
        t = re.sub(f"[{SWAPPED}]", lambda m: swapped[ord(m[0]) - 0xE000], t)
    t = re.sub(r"\s+([,.?!])", r"\1", re.sub(r"\s+", " ", t))
    t = re.sub(r"[,. ]+(?=\(end of talk)", " ", t)
    t = re.sub(r"(?:,\s*)+(?=[.?!]|$)|^[\s,.]+", "", t).strip()
    t = re.sub(r"([.?!])(?:\s*[.?!,])+", r"\1", t)

    t = re.sub(r"\ba (?=[aeiou])(?!one|uni|use)", "an ", t)                # "a btr" -> "an armoured ..."

    meanings = {}
    if anti_tank:
        meanings["AT"] = ABOUT["AT"]
    for _, words in used:
        for word in [w for w in ABOUT if w == words] or words.split():
            meanings.setdefault(word, ABOUT[word])
    return _polish(t), sorted(meanings.items(), key=lambda m: m[0] in EASY)
