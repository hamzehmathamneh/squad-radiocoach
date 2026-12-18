"""Compares what the player said with the right way to say it, word by word.

coach(said, line) splits the player's own sentence into pieces:
  Piece("from the", "", "")           fine as it is
  Piece("people", "infantry", FIX)    the wrong word, and the right one for it
  Piece("uh", "", SKIP)               a word to leave out
  Piece("+", "how far?", ASK)         something that is missing
A right word is only shown when it really is in the line to say.
"""
import re
from typing import NamedTuple

from calls import QUESTIONS, REPLIES, REQUESTS, SITUATIONS, URGENT
from phrases import BEARING, CLOSE, FILLER, GONE, GRID, HIT, KILLED, MANY, ONES, SIDE_OF, SOMEWHERE, SPLIT, UNDER_FIRE, UNKNOWN, _facts, _kind, _polish, _strip, clean
from terms import BETTER_WORDS

FIX, SKIP, ASK = "fix", "skip", "ask"
MOST_FIXES = 2            # more than this on one subtitle is not read in a fight


class Piece(NamedTuple):
    text: str
    right: str = ""
    kind: str = ""


WINDS = r"(north-east|north-west|south-east|south-west|north|south|east|west|left|right)"
WHO = r"(?:they're |they are |he's |he is |someone is |somebody is |there's someone |there is someone )"
LETS = r"(?:let's |lets |we should |we need to |we have to |we gotta |we must |you need to |you should )"

# What was said -> the right words, best first. The first one that is in the line is used; \1 is the first group.
# Only the part called "wrong" is marked, if there is one.
WORDS = [
    (r"(?:no\W+)+(?=not\b|the\b|that\b|it's\b)", ["Negative", "Correction"]),
    (r"i don't see any(?:one|body|thing)|(?:there's |there is )?(?:no ?(?:one|1|body)|nothing)(?: is)?(?: here)?", ["No contact", "Nothing seen"]),
    (rf"(?!i(?:'m| am) down)(?:{HIT.pattern})", ["I'm hit"]),
    (KILLED.pattern, ["I'm down", "Man down", "I'm hit, I'm down"]),
    (rf"{WHO}?(?:{UNDER_FIRE.pattern})", ["Taking fire"]),
    (GONE.pattern + r"(?: any ?more)?", ["Lost visual", "No eyes", "No visual"]),
    (r"(?:maybe |probably |i think |perhaps )?(?:it|he|they) (?:might have |may have |probably )?(?:went|gone|moved)", ["Possibly moved", "Last seen heading"]),
    (rf"(?:(?:is |are |they're |he's )?(?:coming|pushing|attacking|moving|running|rushing|approaching|shooting)(?: at us)? )?(?:from|to|on|at|in) (?:the |our |my )?{WINDS}(?:ern)?(?: side| flank)?\b(?! (?:of|side|bank|end))",
     [r"Contact \1", r"Taking fire from the \1", r"pushing from the \1", r"to the \1"]),
    (r"(?:(?:is |are )?(?:coming |shooting )?from )?(?:behind|at|on) (?:me|us|my back|our back|my six|our six)\b", ["Contact rear", "pushing from behind", "behind us"]),
    (rf"(?:{LETS})?(?:go|run|walk|get) (?=to\b|into\b)", ["Move"]),
    (r"(?:there's|there is|i see|i saw|i hear) (?:someone|somebody|an? (?:guy|man|dude|person|player))\b", ["Movement"]),
    (r"(?:we're|we are|i'm|i am|we'll|i'll) (?:going to |gonna )?(attack|defend|push|hold|flank|head)(?:ing)?\b", [r"we are \1ing", r"i am \1ing", r"\1ing"]),
    (r"(?:we're|we are|i'm|i am|we'll|i'll) (?:going to |gonna )?(?:move|moving|going|go)\b", ["Moving"]),
    (r"(?:can|could|would|will) (?:you|someone|anyone|somebody)(?: guys)?(?: please)?", ["Need you to"]),
    (r"(?:can you|could you|we need|i need|we want|i want|need|bring|get|give|send|is there|does anyone have|anyone got)(?: me| us)?(?: some| a| an| any)?\b", ["Need", "Requesting"]),
    (rf"(?:there's|there is|there are|i see|i can see|we see|i saw|i got|i have|we got|we have|watch out)(?= )", ["Contact", "Eyes on"]),
    (r"(?:too many|so many|many|several|lots of|a lot of|loads of|tons of|a bunch of|bunch of|a few|few|some)\b", ["multiple"]),
    (r"(?:a couple of|couple of|a couple)\b", ["two"]),
    (rf"(?:{MANY}|\d+|enemy|hostile) (?:enemy )?(?P<wrong>(?:people|guys?|soldiers?|troops?|men|man|dudes?|players?|persons?|enemies|bad guys|hostiles)\b)", ["infantry"]),
    (r"(?:enemies|enemy|hostiles?|bad guys?)\b", ["Contact"]),
    (r"(?:helicopters?|heli|choppers?)\b", ["helo", "helos"]), (r"(?:fighter jets?|fighter planes?)\b", ["jet", "jets"]),
    (r"(?:car|cars)\b", ["vehicle", "vehicles"]), (r"mg\b", ["machine gun"]),
    (r"(?:they have|they've got|they got) an? (?=(?:hab|fob|radio|rally)\b)", ["Enemy"]),
    (CLOSE.pattern, ["close by"]), (SOMEWHERE.pattern, [UNKNOWN]),
    (r"(?:coming|running|attacking|rushing|approaching|moving)\b", ["pushing"]),
    (r"(?:heading|going|moving|running|driving) (?:to|towards?|into)\b", ["Heading for"]),
    (r"(?:they|he|it|(?:the )?enem(?:y|ies)) (?:destroyed|killed|blew up)\b", ["They took out"]),
    (r"(?:killing|shooting(?: at)?|attacking|hitting|bombing) (?:all )?(?:our |my )?(?:friends?|guys|boys|people|men|team(?:mates?)?|squad(?:mates?)?|friendl(?:y|ies))\b", ["Friendlies under fire"]),
    (rf"{WHO}?(?:shooting|attacking|hitting|bombing|killing)\b", ["They're hitting"]),
]
EXACT = 7                # the first ones are surer than the phrase book
# words that only open a sentence: nothing is lost without them
OPENERS = re.compile(r"\b(?:it's (?:right |over )?(?:here|there|coming)|it is (?:here|there)|(?:right |over )(?:here|there)|(?<=\d )degrees|there's|there is|there are|i can see|i see|we see|okay|ok|alright|so|well|yeah|let's|lets|we should|we need to|we have to|thanks|quickly|"
                     r"(?:and|but)(?= (?:careful|there|i|we|they|he|it)\b))\b", re.I)
MISSING = {"which way": "which way?", "what it is": "what is it?", "how far": "how far?"}


SMALL = set("to from for the on at in a an of by us me it is are i we and am i'm we're you they them him your our and with".split())    # never worth a correction alone
DIGIT = {w: str(i) for i, w in enumerate(ONES)}


def _words(text):
    """[(word, start, end)...] in lower case, without punctuation, "two" as "2"."""
    return [(DIGIT.get(m[0].lower(), m[0].lower()), m.start(), m.end()) for m in re.finditer(r"[A-Za-z0-9](?:[A-Za-z0-9']*[A-Za-z0-9])?", text)]


def _small(text):
    return all(w in SMALL for w, _, _ in _words(text))


class _Line:
    """The line to say. Every word in it can only be the answer to one mistake."""
    def __init__(self, line):
        self.line, self.words, self.used = line, _words(line), set()

    def find(self, phrase):
        want = [w for w, _, _ in _words(phrase)]
        for i in range(len(self.words) - len(want) + 1 if want else 0):
            if [w for w, _, _ in self.words[i:i + len(want)]] == want and not self.used & set(range(i, i + len(want))):
                return i, i + len(want)
        return None

    def text(self, spot):
        return self.line[self.words[spot[0]][1]:self.words[spot[1] - 1][2]]


def _trim(wrong, right):
    """Leaves out the words that both have at the start and at the end. Returns how many, (left, right)."""
    a, b = [w for w, _, _ in _words(wrong)], [w for w, _, _ in _words(right)]
    left = 0
    while left < min(len(a), len(b)) and a[left] == b[left]:
        left += 1
    end = 0
    while end < min(len(a), len(b)) - left and a[-1 - end] == b[-1 - end]:
        end += 1
    return left, end


def _with_before(t, start, end, right, free):
    """"need help" for "We need bodies": also takes the "we" in front of it, which both have."""
    before, want = _words(t[:start]), [w for w, _, _ in _words(right)]
    for n in (2, 1):
        if len(before) >= n and [w for w, _, _ in before[-n:]] == want[:n] and free(before[-n][1], end):
            return before[-n][1], t[before[-n][1]:end]
    return start, t[start:end]


def closest(said, options):
    """The way to say it that keeps most of the player's own words."""
    words = lambda text: {w.removesuffix("'m") for w, _, _ in _words(_spoken(clean(text)))}
    mine = words(said)

    def kept(option):
        theirs = words(option)
        return len(mine & theirs) / max(1, len(mine | theirs))
    return max(options, key=kept)


def _spoken(t):
    """The right Squad words put in, so that they count as the player's own."""
    for pattern, better, _ in BETTER_WORDS:
        t = re.sub(pattern, better, t)
    return t


def _book(line):
    """What the phrase book has for this line: (pattern, [right words])."""
    for book in (URGENT, REQUESTS, QUESTIONS, SITUATIONS):
        for pattern, options, _ in book:
            ways = [re.split(r"\{(?:at|dir)\}", o)[0].strip(" .!?,") for o in options]
            ways = [w for w in ways if line.find(w)]
            if ways:
                yield pattern, ways


def coach(said, line, tip=""):
    """Returns (pieces, spots, tip): spots are the (start, end) of the corrected words in the line.

    What the tip asks for becomes a piece of its own, so the tip that is left may be empty.
    """
    t = clean(said)
    target, found = _Line(line), []              # found: (start, end, right, kind)
    free = lambda a, b: all(b <= s or a >= e for s, e, _, _ in found)

    def fix(m, ways):
        """Notes one mistake, if one of the right ways is in the line."""
        start, end = m.span("wrong" if "wrong" in m.re.groupindex else 0)
        if re.match(r"\w\w", t[end - 1:end + 1]) or start and re.match(r"\w\w", t[start - 1:start + 1]):
            return                                             # never cut a word in two
        wrong = t[start:end]
        if not wrong.strip() or not free(start, end):
            return
        m_span = start, end
        if (same := target.find(wrong)):
            return target.used.update(range(*same))            # said right already
        for way in ways:
            spot = target.find(way)
            right = target.text(spot) if spot else way
            start, wrong = _with_before(t, *m_span, right, free)
            left, tail = _trim(wrong, right)
            words, total = _words(wrong), len(_words(right))
            only = [" ".join(w for w, _, _ in x[left:len(x) - tail]) for x in (words, _words(right))]
            fine = set(only[0].split()) < set(only[1].split()) or way.startswith("to the ")       # right, only longer
            if all(only) and (fine or _small(only[0]) and _small(only[1])):
                if spot:
                    return target.used.update(range(*spot))
                continue
            if all(only) and (_small(only[0]) or _small(only[1])):
                left = tail = 0                                # "follow me" -> "on me", not "follow" -> "on"
            if left + tail >= len(words) or left + tail >= total:
                if spot:
                    target.used.update(range(*spot))
                    for a, b in ((words[left][1], words[len(words) - tail - 1][2]),) if left + tail < len(words) else ():
                        found.append((start + a, start + b, "", SKIP))
                    return
                continue
            if not spot:                                       # "enemy place" -> "enemy FOB": "FOB" may stand alone
                part = _words(right)[left:total - tail]
                spot = target.find(" ".join(w for w, _, _ in part))
                if not spot:
                    continue
            else:
                target.used.update(range(*spot))
                spot = spot[0] + left, spot[1] - tail
            target.used.update(range(*spot))
            found.append((start + words[left][1], start + words[len(words) - tail - 1][2], spot, FIX))
            return

    whole = re.sub(r"[^a-z0-9]+", " ", _strip(t).lower()).strip()
    reply = any(re.fullmatch(p, w) for p, _, _ in REPLIES for w in (whole, " ".join(w for w, _, _ in _words(t))))
    if not reply:
        for pattern, better, _ in BETTER_WORDS:
            for m in re.finditer(pattern, t):
                fix(m, [m.expand(better)])
        if (m := GRID.search(t)) and (spot := target.find(_facts(m[0]).grid) or target.find(_facts(m[0]).grid[5:])):
            target.used.update(range(*spot))                   # "F6" is as good as "Foxtrot 6"
            found.append((*m.span(), "", ""))
        if (m := BEARING.search(t)) and _facts(m[0]).where:    # "240 degrees" -> "bearing two four zero"
            if "bearing" not in m[0]:
                fix(m, [_facts(m[0]).where])
            elif spot := target.find(_facts(m[0]).where):      # "240" may well have been said digit by digit
                target.used.update(range(*spot))
                found.append((*m.span(), "", ""))
        if m := SIDE_OF.search(t):
            fix(m, [])
        for pattern, ways in WORDS[:EXACT]:
            for m in re.finditer(rf"\b(?:{pattern})", t):
                fix(m, ways)
        for pattern, ways in _book(target):
            if m := re.search(pattern, t):
                fix(m, ways)
        for pattern, ways in WORDS[EXACT:]:
            for m in re.finditer(rf"\b(?:{pattern})", t):
                fix(m, [m.expand(w) if "\\" in w else w for w in ways])
    in_line = {w for w, _, _ in target.words}
    for pattern in () if reply and not target.used else (FILLER, OPENERS):
        for m in pattern.finditer(t):
            if free(*m.span()) and not {w for w, _, _ in _words(m[0])} <= in_line:
                found.append((*m.span(), "", SKIP))
    if not target.used and "..." not in line:
        _whole(t, target, found, free, trim=not reply)

    asks, tip = _asks(tip)
    if asks:                                                   # right after the part about the enemy
        about, at = len(t), 0
        for part in SPLIT.split(t):
            at = t.index(part, at) + len(part)
            if part and _kind(part) == "report":
                about = at
        while any(s < about < e for s, e, _, _ in found):
            about += 1
        found += [(about, about, ask, ASK) for ask in asks]
    found.sort(key=lambda f: f[0])
    shown, pieces, at = _polish(t, as_said=True), [], 0
    for start, end, right, kind in found:
        if shown[at:start].strip():
            pieces.append(Piece(shown[at:start].strip()))
        pieces.append(Piece("+", right, ASK) if kind == ASK else Piece(shown[start:end].strip(), target.text(right) if right else "", kind))
        at = end
    if shown[at:].strip():
        pieces.append(Piece(shown[at:].strip()))
    if (first := target.words[:1]) and first[0][0] == "contact" and 0 not in target.used and not t.startswith("contact"):
        pieces.insert(0, Piece("+", "Contact", FIX))
        found.append((0, 0, (0, 1), FIX))
    spots = sorted((target.words[r[0]][1], target.words[r[1] - 1][2]) for *_, r, kind in found if kind == FIX)
    if re.search(r"\bone\b", said.lower()) and "1" not in said:          # it was not said as a number
        pieces = [p._replace(text=re.sub(r"\b1\b", "one", p.text)) for p in pieces]
    return _tidy(pieces), spots, tip


def short(pieces, spots, line, tip=""):
    """The few marks worth a glance: ([(start, end, wrong words)], what to ask for).

    start and end are the right words in the line. The words the tip explains come first.
    """
    left, notes = list(spots), []
    for p in pieces:
        if p.kind == FIX and (spot := next((s for s in left if line[s[0]:s[1]] == p.right), None)):
            left.remove(spot)
            if p.text != "+":
                notes.append((*spot, p.text.strip(" ,.!?;:")))
    notes.sort(key=lambda n: line[n[0]:n[1]] not in tip)
    return sorted(notes[:MOST_FIXES]), next((p.right for p in pieces if p.kind == ASK), "")


def _whole(t, target, found, free, trim):
    """No single word is wrong: the sentence itself has a shorter way. Marks the part that changed."""
    words = [(w, a, b) for w, a, b in _words(t) if free(a, b)]
    if not words or [w for w, _, _ in words] == [w for w, _, _ in target.words]:
        return
    wrong = " ".join(w for w, _, _ in words)
    left, tail = _trim(wrong, target.line) if trim else (0, 0)
    mine, right = words[left:len(words) - tail], (left, len(target.words) - tail)
    if not mine or right[0] >= right[1] or max(len(mine), right[1] - right[0]) > 8 or re.search(r"[.,!?]", t[mine[0][1]:mine[-1][2]]):
        return
    start, end = mine[0][1], mine[-1][2]
    if trim and _small(t[start:end]):
        return
    found[:] = [f for f in found if f[1] <= start or f[0] >= end]
    found.append((start, end, right, FIX))
    target.used.update(range(*right))


def _asks(tip):
    """"Say which way and how far." -> what to ask for, and the rest of the tip."""
    found, rest = [], []
    for row in tip.split("\n"):
        asks = row[4:-1].split(" and ") if row.startswith("Say ") else []
        if asks and all(a in MISSING for a in asks):
            found += [MISSING[a] for a in asks]
        elif row:
            rest.append(row)
    return found, "\n".join(rest)


def _tidy(pieces):
    """Punctuation belongs to the word before it."""
    out = []
    for p in pieces:
        m = re.match(r"([,.!?;:]+)\s*(.*)", p.text) if out and not p.kind else None
        if m:
            out[-1] = out[-1]._replace(text=out[-1].text + m[1])
            p = p._replace(text=m[2])
        if p.text:
            out.append(p)
    return out
