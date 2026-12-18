"""Turns casual speech into the way a soldier would say it on the radio.

review(text) says whether a call could be better, was already good, or was not
understood. It uses the rules here and the phrase book in calls.py, and only
repeats facts the speaker actually gave.
"""
import random
import re
from dataclasses import dataclass, field, replace

from calls import GOOD, NEED, QUESTIONS, REPLIES, REQUESTS, SITUATIONS, URGENT
from local import LOCAL
from terms import ABOUT, BETTER_WORDS


@dataclass(frozen=True)
class Suggestion:
    options: list            # good ways to say it, all with the same meaning
    tip: str = ""            # what is missing, if anything
    local: "Suggestion" = None      # the relaxed version for local voice; None = say it the same way

    @property
    def line(self):
        return self.options[0]


# ---------------------------------------------------------------- clean-up

PLACE_AHEAD = r"(?=(?:'s| is| are| coming)? (?:on|at|to|from|in|near|behind|north|south|east|west)\b)"


def _name(right):
    """"APMP2" -> "a bmp2": puts back the "a" that was glued to the name, and the number after it."""
    return lambda m: ("a " if m[1] else "") + right + (m[2] or "")


# Vehicle names by their letters. B, P, D and V sound alike, and "a" often gets glued to the front.
NAMES = [
    (r"\b(a)?[bpdv][\s.\-]*[mn][\s.\-]*[pb](?:[\s\-]*([123]))?\b(?! metres)\.?", _name("bmp")),
    (r"\b(a)?[bpdv][\s.\-]*t[\s.\-]*(?:r|are)(?:[\s\-]*(80|82))?\b\.?", _name("btr")),
    (r"\b(a)?[bpdv][\s.\-]*r[\s.\-]*[dt][\s.\-]*[mn]()\b\.?", _name("brdm")),
    (r"\b(a)?(?:m[\s.\-]*r[\s.\-]*a[\s.\-]*p|m[\s\-]?w?rap|em rap)()\b", _name("mrap")),
    (r"\b(a)?(?:i[\s.\-]*f[\s.\-]*[vb])()\b\.?", _name("ifv")),
    (r"\b(a)?(?:m[\s.\-]*[bp][\s.\-]*t)()\b\.?", _name("mbt")),
    (r"\b(a(?=a))?a[\s.\-]*t[\s.\-]*g[\s.\-]*[mn]()\b\.?", _name("atgm")),
    (r"\b(a(?=a))?a[\s.\-]*[pb][\s.\-]*c()\b(?<!\babc)\.?", _name("apc")),
    (r"(?<=\ba )hello\b|(?<=\bthe )hello\b|(?<=\benemy )hello\b|(?<=\bour )hello\b", "helo"),
]
# What speech recognition tends to write -> what was meant.
FIXES = NAMES + [
    (rf"\b(?:elements?|animals?|enemas?|anem(?:y|ies)|animes?|any ?mes?|enem(?:y's|e|es|is)){PLACE_AHEAD}", "enemies"),
    (r"\b(enemy|the|a|our|at|on) have\b(?= (?:on|at|to|is|near|north|south|east|west|grid|destroyed)\b)", r"\1 hab"),
    (r"\b(?:betrayers?|betray (?:er|are|her)|b ?t are|be tr|[vpd]tr)\b", "btr"),
    (r"\b(keypad|kp) (?:too|to)\b(?! the)", r"\1 2"), (r"\b(keypad|kp) for\b", r"\1 4"), (r"\b(keypad|kp) ate\b", r"\1 8"),
    (r"\b(went|going|gone|moved|moving|heading|headed)( to the)? (?:twist|wist|waste|vest)\b", r"\1\2 west"),
    (r"\b((?:to|at|on|in|from|near) (?:the|our|my|their)) \w{1,3} (?=\1 )", ""),                       # "to our ho to our hab"
    (r"\b(?:ar|are|or|hour) ?hab\b", "our hab"), (r"\b(?:ar|hour) ?(?:fob|fab)\b", "our fob"),
    (r"\b(the|our) have\b(?! not)", r"\1 hab"),
    (r"\bhab (?:his|it's)\b", "hab is"),
    (r"\b(is|was|got|getting) (?:proxy|prox|proxies)\b", r"\1 proxied"),
    (r"\b(enemy|a|the) fog\b", r"\1 fob"),
    (r"\bover and (?:of|off|our)\b", "over and out"),
    (r"\br\s?mbt\b", "our mbt"),
    (r"\ba(?=btr|bmp|brdm|t-?(?:62|72|90)\b)", "a "),
    (r"\bb[\s.\-]*t[\s.\-]*r(?:[\s\-]*(80|82))?\b\.?", lambda m: "btr" + (m[1] or "")),
    (r"\bb[\s.\-]*m[\s.\-]*p(?:[\s\-]*([123]))?\b\.?", lambda m: "bmp" + (m[1] or "")),
    (r"\b(?:lodgy|loggy|loggie|logie|loji|logey|loki|lochy)\b", "logi"),
    (r"\b(a|the|our|enemy) (?:hub|habb)\b", r"\1 hab"),
    (r"\b(?:raleigh|rallye)\b", "rally"),
    (r"\bmotor (?=fire|team|pit)", "mortar "),
    (r"\b(with|and) (the|a) tech\b", r"\1 \2 vehicle"),
    (r"\b(north|south)[\s\-]*(east|west)(?:ern)?\b", r"\1-\2"),
    (r"\bwill co\b", "wilco"),
    (r"\bmet(?:er|re)s?\b", "metres"),
    (r"\b(getting|taking|hearing) shots\b", "getting shot"),
    (r"\b(?:in|on|at|near) my (?:dead )?body\b", "on my body"),
    (r"\b(from|at|bearing|on|heading) ([0-3]?\d)[.:,](\d\d)\b(?! ?(?:metres|m\b|km))", r"\1 \2\3"),   # "from 2.30"
    (r"\b(bearing|heading) ([0-3])[ \-](\d)[ \-]?(\d)\b(?! ?(?:metres|m\b|km))", r"\1 \2\3\4"),          # "bearing 1 20"
]

FILLER = re.compile(
    r"\b(?:a+h+|u+h+m*|u+m+|e+r+m*|hmm+|(?<!you )(?<!really )(?<!\bi )(?<!we )(?<!they )(?<!looks )(?<!sounds )(?<!would )like|you know|basically|literally|actually|hello|hi|hey|oh my (?:god|gosh)|omg|oh|"
    r"i think|i guess|i believe|i mean|maybe|probably|kind of|sort of|kinda|sorta|damn|shit|fuck(?:ing)?|"
    r"guys|dude|bro|man(?! down)|okay so|alright so|just|please|"
    r"can you guys|could you guys|we should|we need to|we have to|we gotta|let's|lets)\b", re.I)

ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
        "fourteen fifteen sixteen seventeen eighteen nineteen").split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
UNITS = {w: i for i, w in enumerate(ONES)}
TENFOLD = {w: i * 10 for i, w in enumerate(TENS, 2)}
NUM = "|".join([*ONES, *TENS, "hundred", "thousand"])


def _to_digits(match):
    words = [w for w in re.split(r"[\s\-]+", match[0]) if w != "and"]
    if len(words) > 1 and all(UNITS.get(w, 10) < 10 for w in words):
        return "".join(str(UNITS[w]) for w in words)      # "two four zero"
    for i in range(1, len(words)):                        # "one twenty" is 120, not 1 + 20
        if words[i - 1] not in ("hundred", "thousand") and UNITS.get(words[i], 0) + TENFOLD.get(words[i], 0) >= 10:
            apart = re.search(r"\b(?:keypad|kp|squad|team)\s$", match.string[:match.start()])       # "keypad two, fifty metres"
            return _number(words[:i]) + (" " if apart else "") + _number(words[i:])
    return _number(words)


def _number(words):
    """["three", "hundred", "fifty"] -> "350"."""
    total = current = 0
    for w in words:
        if w in UNITS:
            current += UNITS[w]
        elif w in TENFOLD:
            current += TENFOLD[w]
        elif w == "hundred":
            current = max(current, 1) * 100
        else:
            total, current = total + max(current, 1) * 1000, 0
    return str(total + current)


def _say_number(n):
    """300 -> "three hundred", the way it is spoken."""
    if n >= 1000:
        rest = n % 1000
        return f"{_say_number(n // 1000)} thousand" + (f" {_say_number(rest)}" if rest else "")
    if n >= 100:
        return f"{ONES[n // 100]} hundred" + (f" {_say_number(n % 100)}" if n % 100 else "")
    if n >= 20:
        return TENS[n // 10 - 2] + (f"-{ONES[n % 10]}" if n % 10 else "")
    return ONES[n]


def clean(text):
    t = text.lower().replace("’", "'").replace("—", " ")
    t = re.sub(r"(\d),(\d{3})\b", r"\1\2", t)
    for pattern, repl in FIXES:
        t = re.sub(pattern, repl, t)
    t = re.sub(rf"(?<=\b)({NUM})[\s\-]+(?:oh|o)[\s\-]+(?={NUM})", r"\1 zero ", t)                       # "one oh five"
    t = re.sub(rf"\b(?:{NUM})(?:[\s\-]+(?:and[\s\-]+)?(?:{NUM}))*\b", _to_digits, t)
    t = re.sub(r"\ba (?:hundred|100)\b", "100", t)
    t = re.sub(r"\bt[\s\-]+(62|72|90)\b", r"t\1", t)
    return re.sub(r"\s+", " ", t).strip()


def _squad_words(t):
    """"enemy place" -> "enemy fob", and what the player can learn from it."""
    learned = []
    for pattern, better, word in BETTER_WORDS:
        t, changed = re.subn(pattern, better, t)
        if changed:
            learned.append(word)
    return t, list(dict.fromkeys(learned))


def _bare(t):
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def _polish(t, as_said=False):
    """Sentence case, with the usual abbreviations in capitals. as_said: every letter stays in its place."""
    t = re.sub(r"\bat(?= (?:guy|soldier)\b)", "AT", t)
    t = re.sub(r"\b(atgm|hab|fob|btr|bmp|brdm|mbt|apc|ifv|mrap|ied|tow|msr)(s?)\b", lambda m: m[1].upper() + m[2], t)
    t = t if as_said else re.sub(r"\b([Aa]) (?=(?:ATGM|AT|APC|IFV|MRAP|MBT|IED)\b)", r"\1n ", t)          # "an AT guy"
    t = re.sub(r"\bi\b", "I", t)
    t = re.sub(r"\b([a-r])(\d{1,2})\b", lambda m: m[0].upper(), t)
    return re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m[1] + m[2].upper(), t.strip())


# ---------------------------------------------------------------- facts in the call

LETTERS = ("alpha bravo charlie delta echo foxtrot golf hotel india juliett kilo lima mike "
           "november oscar papa quebec romeo").split()
PLACES = (r"building|house|compound|roof(?:top)?|window|hill|ridge|tree ?line|trees|bush(?:es)?|forest|woods|road|street|"
          r"bridge|field|village|town|wall|tower|river|alley|garage|warehouse|factory|trench|crater|rocks?|"
          r"flag|point|objective|hab|fob|radio|rally|main|base|body")
PLACE = re.compile(rf"\b(inside|into|in|on|behind|near|by|at|next to|under|across|along|from|to|towards?|down|up|through) "
                   rf"((?:(?:the|that|this|our|my|their|a) )?(?:(?!enemy|north|south|east|west)[a-z]+ )?(?:{PLACES}))\b")
SIDE_OF = re.compile(rf"\b(?:(on|at|to|from|in|by|near) )?(?:the )?((?:north|south)-(?:east|west)|north|south|east|west|left|right|other|far|near|opposite)"
                     rf"(?:ern)?(?:[ -]hand)?( side| end| edge| bank)? of ((?:(?:the|that|this|our|my|their|a) )?(?:{PLACES}))\b")
BEARING = re.compile(r"\b(\d{1,3}) ?(?:degrees|bearing)\b|\b(?:bearing|heading)(?: of)? (\d{1,3})\b|"
                     r"\b(?:from|at|on) (\d{3})\b(?! ?(?:metres|m\b|k\b|km|tickets))")
COMPASS = re.compile(r"\b(north-east|north-west|south-east|south-west|north|south|east|west)(?:ern)?\b"
                     r"(?! (?:flag|point|ridge|hab|fob|hill|village))")
CLOCK = re.compile(r"\b(1[0-2]|[1-9]) o'? ?clock\b")
SIDE = re.compile(r"\b(?:on|to|from|at) (?:(?:our|my|the|your) )?(left|right|front|rear|back)\b|\b(left|right) (?:side|flank)\b|\bfrom (behind)\b(?! (?:the|that|this|a|an|our|their|my|some)\b)|"
                  r"\b(behind|in front)(?: of)? (?:us|me|you)\b|"
                  r"\b(?:contact|enem(?:y|ies)|tank|sniper)s? (left|right(?! (?:now|here|there|away|next|behind)\b)|front|rear|behind(?! (?:the|that|this|a|an|our|their|my|some)\b))\b")
RANGE = re.compile(r"\b(\d{1,4}) ?(metres|m|k|km|kilomet(?:re|er)s|clicks|klicks)\b")
GRID = re.compile(rf"\b(?:grid )?({'|'.join(LETTERS)}|alfa|juliet) ?(\d{{1,2}})(?:[\s,\-]*(?:keypad|key pad|kp) ?(\d))?\b|"
                  r"\b(?:grid )?([a-r])[ \-]?(\d{1,2})[\s,\-]*(?:keypad|key pad|kp) ?(\d)\b|\bgrid ([a-r])[ \-]?(\d{1,2})\b|"
                  r"\b(?:on|at|in|near|around|from|to) (?=[ai]\d|[b-hj-r])([a-r])[ \-]?(\d{1,2})\b(?:[\s,\-]*(?:keypad|key pad|kp) ?(\d))?")


@dataclass
class Facts:
    lead: str = ""           # follows "Contact": " right", ", bearing two four zero"
    where: str = ""          # inside a sentence: "on the right"
    source: str = ""         # after "from": "the right"
    range: str = ""
    place: str = ""
    grid: str = ""
    targets: list = field(default_factory=list)

    @property
    def located(self):
        return bool(self.lead or self.place or self.grid)

    def at(self, name):
        """"tank" -> "tank on the right" / "tank, bearing two four zero"."""
        return name + (", " if self.where.startswith(("bearing", "at ")) else " ") + self.where if self.where else name


def _facts(t):
    f = Facts()
    if m := GRID.search(t):
        if m[1]:                              # "Foxtrot 6" or "F6", as it was said
            square = f"{ {'alfa': 'alpha', 'juliet': 'juliett'}.get(m[1], m[1]).capitalize()} {m[2]}"
        else:
            square = (m[4] or m[7] or m[9]).upper() + (m[5] or m[8] or m[10])
        keypad = m[3] or m[6] or m[11]
        f.grid = f"grid {square}" + (f", keypad {keypad}" if keypad else "")
        t = t[:m.start()] + " , " + t[m.end():]
    if m := SIDE_OF.search(t):
        if m[3]:
            f.place = f"{'to' if m[1] == 'to' else 'on'} the {m[2]}{m[3]} of {_polish('x ' + m[4])[2:]}"
        else:
            f.place = f"{'to the ' if m[2] in ('left', 'right') else ''}{m[2]} of {_polish('x ' + m[4])[2:]}"
        t = t[:m.start()] + " , " + t[m.end():]
    if m := RANGE.search(t):
        n = int(m[1])
        f.range = f"{_say_number(n)} " + ("metres" if m[2] in ("metres", "m") else "kilometre" + "s" * (n != 1))
    deg = next((int(g) for m in [BEARING.search(t)] if m for g in m.groups() if g), None)
    if deg is not None and deg <= 360:
        f.where = f.source = "bearing " + " ".join(ONES[int(d)] for d in f"{deg:03d}")
        f.lead = ", " + f.where
    elif m := COMPASS.search(t):
        f.lead, f.where, f.source = " " + m[1], f"to the {m[1]}", f"the {m[1]}"
    elif m := CLOCK.search(t):
        hour = ONES[int(m[1])]
        f.lead, f.where, f.source = f", {hour} o'clock", f"at {hour} o'clock", f"{hour} o'clock"
    if m := SIDE.search(t):
        side = next(g for g in m.groups() if g)
        side = {"back": "rear", "behind": "rear", "in front": "front"}.get(side, side)
        if f.lead:                        # "behind me, north-east": keep both
            also = {"rear": ", behind us", "front": ", in front of us"}.get(side, f", on the {side}")
            f.lead, f.where, f.source = f.lead + also, f.where + also, f.source + also
    if m and not f.lead:
        f.lead = " " + side
        f.where = {"rear": "behind us", "front": "to the front"}.get(side, f"on the {side}")
        f.source = {"rear": "behind", "front": "the front"}.get(side, f"the {side}")
    if (m := PLACE.search(t)) and not f.place:
        f.place = _polish(f"x {m[1]} {m[2]}")[2:]
        t = t[:m.start()] + " , " + t[m.end():]
    f.targets = _targets(t)
    if not f.place and AIRCRAFT.search(_list(f.targets)) and re.search(r"\b(?:above|overhead|over (?:us|me|our|the))\b", t):
        f.place = "overhead"
    return f


VEHICLES = (r"btr(?:80|82)?|bmp[123]?|t62|t72|t90|mbt|main battle tank|tank|apc|ifv|stryker|bradley|abrams|warrior|leopard|"
            r"brdm|mrap|matv|humvee|technical|techie|logi truck|logi|truck|helicopter|heli|helo|chopper|jeep|motorbike|bike|"
            r"vehicle|armou?r|car|fighter jet|fighter plane|jet|airplane|plane|aircraft|drone|uav")
AIRCRAFT = re.compile(r"helo|jet|plane|aircraft|drone")
FIXED = r"hab|radio|fob|rally|mortar|tow|kornet|atgm|emplacement"
GUNNERS = r"sniper|marksman|machine gun(?:ner)?|mg"
PEOPLE = r"infantry|soldier|troop|squad(?! ?\d)|fire ?team|guy|dude|player|people|person|man|men|enem(?:y|ies)|hostile|bad guy|them"
MANY = (r"too many|so many|many|multiple|several|lots of|a lot of|loads of|tons of|a bunch of|bunch of|a few|few|some|"
        r"a couple of|couple of|a couple|a full|full|\d{1,2}|(?<!bearing )(?<!heading )(?<!from )(?<!at )(?<!on )\d{3,4}|an|a|the")
TARGET = re.compile(rf"\b(?:({MANY}) )?(?:of )?((?:enemy|hostile) )?(?:({VEHICLES})|({FIXED})|({GUNNERS})|({PEOPLE}))s?\b(?! (?:down|leader))")
# Words that also mean "you lot" or "a person": they need a number or "enemy" in front.
VAGUE = {"guy", "dude", "player", "people", "person", "man", "men", "them", "squad", "fireteam", "fire team"}
VEHICLE_NAMES = {"main battle tank": "tank", "mbt": "tank", "helicopter": "helo", "heli": "helo", "chopper": "helo",
                 "techie": "technical", "armor": "armour", "logi": "logi truck", "btr80": "BTR-80", "btr82": "BTR-82",
                 "bmp1": "BMP-1", "bmp2": "BMP-2", "bmp3": "BMP-3", "t62": "T-62", "t72": "T-72", "t90": "T-90",
                 "stryker": "Stryker", "bradley": "Bradley", "abrams": "Abrams", "warrior": "Warrior", "leopard": "Leopard",
                 "humvee": "Humvee", "matv": "M-ATV", "car": "vehicle",
                 "fighter jet": "jet", "fighter plane": "jet", "airplane": "plane", "uav": "drone", "mg": "machine gun", "machine gunner": "machine gun"}


def _targets(t):
    """Everything that was seen, vehicles first: ["tank", "multiple infantry"]."""
    found = {}
    everyone = list(TARGET.finditer(t))
    theirs = [m for m in everyone if not re.search(r"\b(?:our|my) $", t[:m.start()])]
    for m in theirs or everyone:             # "infantry near our tank": the tank is not the enemy
        many, enemy, vehicle, fixed, gunner, person = m.groups()
        many = many or ""
        counted = many not in ("", "a", "an", "the", "full", "a full")
        if not person:
            raw = vehicle or fixed or gunner
            name = VEHICLE_NAMES.get(raw, raw.upper() if re.fullmatch(r"btr|bmp|brdm|apc|ifv|mrap|hab|fob|tow|atgm", raw) else raw)
            rank = 0 if vehicle else 1
        elif person == "squad" and many.endswith("full"):
            rank, name = 2, "full squad"
        elif person in VAGUE and not (counted or enemy):
            continue
        elif person.startswith(("enem", "hostile", "bad guy")) and not counted:
            continue                                     # an enemy, nothing more known
        else:
            rank, name = 2, "infantry"
        count = ""
        if many.isdigit():
            count = "" if many == "1" else _say_number(int(many))
        elif counted:
            count = "two" if "couple" in many else "multiple"
        plural = count and rank < 2 and not name.endswith(("armour", "aircraft"))
        label = f"{count} {name}{'s' if plural else ''}".strip()
        if name not in found or len(label) > len(found[name][1]):
            found[name] = (rank, label)
    if not any(rank == 2 for rank, _ in found.values()) and re.search(
            r"\b(?:too many|so many|lots|a lot|many)(?: of them)? (?:coming|pushing|from|here|moving)\b", t):
        found["infantry"] = (2, "multiple infantry")
    if any(rank == 0 for rank, _ in found.values()) and not any(rank == 2 for rank, _ in found.values()) and re.search(
            rf"\benemies\b(?! (?:(?:are )?(?:in|inside|with(?= only)|have|has|got)\b|(?:{VEHICLES})))", t):
        found["infantry"] = (2, "infantry")              # "enemies behind me with a tank"
    return [label for _, label in sorted(found.values(), key=lambda v: v[0])]


def _list(targets):
    if len(targets) > 1 and targets[-1].endswith(("infantry", "squad")):
        return " and ".join(targets[:-1]) + " with " + targets[-1]
    return " and ".join(targets)


def _sentence(*parts, end="!"):
    body = ", ".join(p for p in parts if p)
    return body[:1].upper() + body[1:] + end if body else ""


# ---------------------------------------------------------------- reports

ENEMY = re.compile(rf"\b(?:enem(?:y|ies)|hostiles?|bad guys?|(?<!break )(?<!breaking )contacts?|their (?:{VEHICLES}|{FIXED}|{GUNNERS}))\b")
MOVING_IN = re.compile(r"\b(?:heading|coming|pushing|moving|running|flanking|attacking|rushing|approaching|driving|flying)\b")
COMING_AT_US = re.compile(rf"\b(?:an?|\d+|some|many) (?:{VEHICLES})s? (?:is |are )?(?:coming|approaching|pushing|attacking|rushing)\b")
CAPTURED = re.compile(r"\b(?:enem(?:y|ies)|they)(?:'ve| have| just)? (?:captured|took|capped|got|stole) (?:the |our |this )?(?:flag|point)\b")
THEY = re.compile(r"\b(?:they(?:'re| are)?|he(?:'s| is)?|someone(?:'s| is)?|somebody(?:'s| is)?)\b.{0,12}"
                  r"\b(?:coming|pushing|flanking|attacking|rushing|shooting|camping|heading|behind|on|in|going(?= (?:to|into) (?:the|our|that|this)\b))\b")
SEEN = re.compile(r"\b(?:there(?:'s| is| are|s| (?:might|could|may) be)|(?:i|we) (?:can )?(?:see|saw|spotted|hear)|"
                  r"spotted|look(?:ing)? at|watch out|careful|they have)\b")
WE_HAVE = re.compile(r"\b(?:i|we)(?:'ve| have)?(?: got| have)\b")
USUALLY_OURS = re.compile(r"logi truck|HAB|FOB|radio|rally|mortar|vehicle|truck")
UNDER_FIRE = re.compile(r"\b(?:shooting (?:at )?(?:us|me)|(?<!friendlies )(?:under|taking) fire|(?:getting|being) (?:shot(?: at)?|hit)|shots? (?:coming )?from|"
                        r"being fired (?:at|on)|fire (?:coming )?from)\b")
KILLED = re.compile(r"\b(?:i|we)(?:'ve| have)? (?:just )?(?:get|got|was|were|been|am|are) (?:killed|dead|sniped|headshot|wiped|destroyed)\b(?! tired)|"
                    r"\bi'm dead\b(?! tired)|\bi (?:just )?died\b|\b(?:killed|got|sniped|shot) me\b(?! (?:a|an|some|the|in|to|out|there)\b)")
HIT = re.compile(r"\b(?:i'm|i am|i got|i've been|i was) (?:just )?(?:down(?! (?:for|to|with)\b)|hit|shot(?! at)|bleeding|wounded|injured|"
                 r"incapped|incapacitated|knocked)\b")
KILL = re.compile(r"\b(?:killed|got|dropped|took out|shot|downed) (?:him|them|one|1|a guy|1 guy|that guy)\b|"
                  rf"\b(?:enem(?:y|ies)|sniper|guy|gunner|{VEHICLES}|enemy (?:{FIXED}))(?:'s| is| are| got)? "
                  r"(?:dead|destroyed|killed|down|burning|on fire|blown up)\b|"
                  rf"\b(?:killed|destroyed|blew up|took out|shot down) (?:the |a |an |their |that )?(?:enemy |enemies|{GUNNERS}|{VEHICLES}|{FIXED})")
WRECKED = re.compile(r"\bit(?:'s| is) (?:destroyed|dead|burning|on fire|down)\b|\b(?:destroyed|killed) it\b")
NOT_PLACE = "".join(f"(?<!{w} )" for w in "to at near on towards toward for from behind into around in by over past of".split())
FRIENDLY = re.compile(rf"\b(?:friendl(?:y|ies)|ours|{NOT_PLACE}(?:our|my) (?:{VEHICLES}|{FIXED}|{GUNNERS}|infantry|squad|guys|team)|{NOT_PLACE}(?:our|my) (?:[\w-]+ )?(?:guy|man|men|soldiers?|medic|leader))\b")
ATTACKED = re.compile(r"(?<!\bi'm )(?<!\bi am )(?<!\bwe're )(?<!\bwe are )(?<!you're )(?<!you are )"
                      r"\b(?:killing|shooting(?: at)?|attacking|hitting|bombing|destroying|firing (?:at|on)|killed|shot|hit|bombed|destroyed|attacked) "
                      r"(?:all )?(?:of )?(?:(?:our|my) (friends?|guys|boys|team(?:mates?)?|squad(?:mates?)?|people|men|infantry|soldiers|troops|"
                      rf"(?:{VEHICLES}|{FIXED})s?|flag|point|position)|friendl(?:y|ies))\b")
NOT = re.compile(r"\b(?:not|never|(?:is|are|do|does|did|was|wo|have|has)n't|can't|cannot|anymore)\b")
NEGATED = re.compile(NOT.pattern + r"|\b(?:no|nobody|without)\b")
QUESTION = re.compile(r"\?\s*$|^(?:is|are|do|does|did|can|could|where(?:'s)?|what(?:'s)?|who(?:'s)?|which|how|any(?:one|body)?|should|why|when)\b")
UNSURE = re.compile(r"\b(?:might be|could be|may be|not sure|possibly|looks like|maybe (?:a|an|there|some))\b")
ORDER = r"defend|hold|attack|push|move|clear|flank|take|build|drop|place|put|protect|fix|repair|destroy|kill|watch(?! out)|cover|go|help|check|dig|stay|keep"
OWN = re.compile(r"\b(?:we(?:'re| are)|i'm|i am|i'll|we'll|squad \d+ is) (?:now |all |gonna |going to )?"
                 r"(?:moving|pushing|going|attacking|defending|heading|holding|taking|building|bringing|getting|driving|"
                 r"move|push|go|attack|defend|head|hold|take|build|bring|get|drive)\b|"
                 r"\b(?:we|you|i) (?:need to|have to|should|gotta|must)\b|\blet's\b|"
                 rf"^(?:everyone |squad \d+,? )?(?:{ORDER})\b")


def _enemy(who):
    """"tank" -> "enemy tank", but "multiple infantry" stays as it is."""
    return who if re.match(r"possible|multiple|full|" + "|".join(ONES[1:] + TENS), who) else f"enemy {who}"


def _casual(who):
    """"tank with multiple infantry" -> "tank with a bunch of infantry"."""
    return re.sub(r"\bmultiple\b", "a bunch of", who).replace("full squad", "a full squad")


def _spot(name, f, place=None, end="!", where=True):
    """A whole sentence: what, where, how far, with a spoken grid ("at Hotel 4")."""
    name, place = f.at(name) if where else name, f.place if place is None else place
    if place and not (where and f.where):
        name, place = f"{name} {place}", ""
    return _sentence(name, place, f.range, f.grid.replace("grid", "at"), end=end)


def _article(who):
    return "" if _enemy(who) == who or re.match("infantry|armour", who) else "an " if who[0] in "aeiouAIM" else "a "


def _local_contact(t, f, who, place, fire):
    if who.startswith("possible "):
        who = _article(who[9:]) + _casual(who[9:])
        return [_spot(f"might be {who}", f, place), _spot(f"careful, might be {who}", f, place)]
    name = _casual(who) or "enemy"
    if fire:
        detail = _spot(name, f, place, where=False) if who or place else _sentence(f.range, f.grid.replace("grid", "at"))
        return [f"{o} {detail}".strip() for o in (
            f"They're shooting at us{' from ' + f.source if f.source else ''}!", f"Shots{' from ' + f.source if f.source else ''}, get down!")]
    coming = [_sentence(f"{name} coming from {f.source}", f.range, f.grid.replace("grid", "at"))] if who and MOVING_IN.search(t) and f.source and not f.place else []
    return [_spot(f"heads up, {name}", f, place), *coming, _spot(f"careful, {name}", f, place)]


def _hit_call(t, f):
    """"I got killed" and "I'm hit", together with whoever did it if that was said."""
    beside = re.search(rf"\b(?:next to|behind|near|under|inside|in|beside) (?:the|that|this|our|a) (?:\w+ )?(?:{VEHICLES})\b", t)
    if beside:                               # it is where I am, not who shot me
        t = t.replace(beside[0], " ")
        f = _facts(t)
        if not f.place:
            f.place = _polish("x " + beside[0])[2:]
    parts = re.split(r"[.!?]+\s*|,?\s*(?:\b(?:but|and) )?(?=\b(?:careful|watch out|there's|there is|there are)\b)", t)
    enemies = " , ".join(p for p in parts if p and (_targets(p) or ENEMY.search(p)) and not HIT.search(p) and not KILLED.search(p))
    mine = " , ".join(p for p in parts if p and not (_targets(p) or ENEMY.search(p)))
    me = _facts(mine)
    if beside and not me.place:
        me.place = _polish("x " + beside[0])[2:]
    if enemies and me.located:
        them, dead = _facts(enemies), KILLED.search(t)
        who = _list(them.targets)
        spot = _sentence(me.place or me.where, me.range, me.grid)
        near = _sentence(f"I'm {me.place or me.where}".strip() if me.place or me.where else "", me.range, me.grid.replace("grid", "at"))
        there = them.located or them.range
        seen = _sentence(f"{them.at(_enemy(who) if who else 'enemy')} {them.place}".strip(), them.range, them.grid) if there else f"Careful, {who or 'enemy'}!"
        seen_here = _spot(f"careful, {_casual(who) or 'enemy'}", them) if there else f"Careful, {_casual(who) or 'enemy'}!"
        heads, casual = (["I'm down!", "Man down!"], ["Damn, they got me!", "I'm down!"]) if dead else (
            ["I'm hit, need a medic!", "Medic! I'm hit!"], ["I'm hit! Any medic around?", "I'm hit! Can you patch me up?"])
        return Suggestion([f"{h} {spot} {seen}" for h in heads], "", Suggestion([f"{h} {near} {seen_here}" for h in casual]))
    who = _list(f.targets)
    enemy = _enemy(who) if who else "enemy" if ENEMY.search(t) else ""
    detail = _sentence(f"{f.at(enemy)} {f.place}".strip(), f.range, f.grid)
    if KILLED.search(t):
        heads, tip = ["I'm down!", "Man down!", "I'm hit, I'm down!"], "" if detail else "Say what got you, and from where."
        casual = ["Damn, they got me!", "I'm down over here!"]
    else:
        heads, tip = ["I'm hit! Need a medic!", "Medic! I'm hit!"], "" if detail else "Say where you are."
        if re.search(r"\bi(?:'m| am) down\b", t):
            heads.append("I'm down! Need a medic!")
        casual = ["I'm hit! Any medic around?", "I'm hit! Can you patch me up?"]
    if enemy and not (f.lead or f.place or f.grid):
        tip = "Say which way."
    detail_here = _spot(_casual(enemy), f) if enemy else detail.replace("grid ", "").replace("Grid ", "")
    return Suggestion([f"{h} {detail}".strip() for h in heads], tip, Suggestion([f"{h} {detail_here}".strip() for h in casual], tip))


CLOSE = re.compile(r"\b(?:(?:somewhere |right )?(?:nearby|near ?by|close by|close to us|near us|near here|around here|around us|in here)|somewhere (?:here|close|near|around))\b")
SOMEWHERE = re.compile(r"\b(?:somewhere|some place|someplace|in the area)\b")
UNKNOWN = "in the area, location unknown"
BASES = {"HAB", "FOB", "radio", "rally"}


def _base(t, f):
    """"Enemy hab on the hill": a building is reported, it is not a contact."""
    name = _list(f.targets)
    name = f"enemy {name}" if ENEMY.search(t) or re.search(r"\b(?:they|their)\b", t) else name
    full = lambda what, end="!": (_sentence(f"{what} {f.place}", f.where, f.range, f.grid, end=end) if f.place and f.where.startswith("bearing")
                                  else _sentence(f"{f.at(what)} {f.place}".strip(), f.range, f.grid, end=end))
    if f.place == UNKNOWN:
        tip = ""
    elif f.place == "close by":
        tip = "Say which way."
    else:
        tip = "Say which way and how far." if not f.located else "" if f.range or f.place or f.grid else "Say how far."
    if UNSURE.search(t):
        options = [full(f"possible {name}"), full(f"might be {_article(name)}{name}")]
    else:
        eyes = full(f"eyes on {_article(name)}{name}", ", over." if f.located else "!")
        options = [full(name)] if f.place == UNKNOWN else [full(name), eyes] if f.located else [eyes]
    return Suggestion(options, tip, Suggestion([_spot(f"heads up, {name}", f), _spot(f"careful, {name}", f)], tip))


def _contact(t, f):
    who, fire = _list(f.targets), UNDER_FIRE.search(t)
    if f.targets and set(f.targets) <= BASES and not fire:
        return _base(t, f)
    if who and UNSURE.search(t):
        who = "possible " + who
    going = f.place.startswith(("to ", "into ", "toward")) and not re.match(r"to the (?:left|right) of ", f.place)
    after = ""
    if going and f.lead:                     # where they come from and where they go: two sentences
        after = f" Heading for {re.sub(r'^(?:into|to|towards?) ', '', f.place)}!"
        f = replace(f, place="")
        going = False
    place = f"{'heading' if 'heading' in t else 'moving'} {f.place}" if going else f.place
    detail = _sentence(f"{who or 'enemy'} {place}" if place else who, f.range, f.grid)
    options = [f"Taking fire{' from ' + f.source if f.source else ''}! {detail}".strip()] if fire else []
    if fire and not f.source and f.place.startswith("from "):
        options = [f"Taking fire {f.place}! {_sentence(who, f.range, f.grid)}".strip()]
    options.append(f"Contact{f.lead}! {detail}".strip())
    if who and MOVING_IN.search(t) and f.source and not f.place:
        options.append(_sentence(f"{who} pushing from {f.source}", f.range, f.grid))
    elif who and f.where and "possible" not in who:
        options.append(_sentence(f.at(_enemy(who)), place, f.range, f.grid))
    if f.place == UNKNOWN:
        pass                                 # nobody has eyes on it
    elif who and not fire and f.where and "possible" not in who:
        options.append(_sentence(f.at(f"eyes on {_article(who)}{who}"), place, f.range, f.grid, end=", over."))
    elif who and not fire and f.place and "possible" not in who:
        options += [_sentence(f"{_enemy(who)} {place}", f.range, f.grid),
                    _sentence(f"eyes on {_article(who)}{who} {place}", f.range, f.grid, end=", over.")]
    located = f.lead or f.grid or f.place not in ("", "close by")
    ask = [q for q, have in (("which way", located), ("what it is", f.targets), ("how far", f.range or f.grid or f.place)) if not have]
    tip = f"Say {' and '.join(ask[:2])}." if ask else ""
    here = _local_contact(t, f, who, place, fire)
    if after:
        options = [re.sub(r", over\.$", "!", o) + after for o in options]
        here = [o + after.replace(" Heading", " They're heading") for o in here]
    return Suggestion(options, tip, Suggestion(here, tip))


GONE = re.compile(r"\b(?:(?:don't|do not|can't|cannot) see (?:it|him|them|the \w+)|lost (?:it|him|them|sight|visual)|disappeared|"
                  r"(?:it|he|they|tank|btr|bmp|sniper|truck|helo|vehicle)(?:'s|'re| is| are) gone|(?:not|isn't|aren't) there any ?more)\b")
BEFORE = re.compile(r"\b(?:there (?:was|were)|any ?more|before|now|lost|gone|disappeared|i saw|we saw|went)\b")
WENT = re.compile(r"\b(?:went|gone|going|moved|moving|headed|heading|drove|driving|ran|running) (?:off )?(?:to(?:wards?)? )?(?:the )?"
                  rf"(?:(north-east|north-west|south-east|south-west|north|south|east|west|left|right)|((?:behind |into )?(?:the |that |our )?(?:{PLACES})))\b")


def _lost(t):
    """"There was a tank here but I don't see it anymore, maybe it went west"."""
    who = _list([x for x in _targets(t) if not re.search(FIXED, x.lower())])
    if not who or not GONE.search(t) or QUESTION.search(t) or FRIENDLY.search(t):
        return None
    if not BEFORE.search(t):
        return Suggestion([f"No visual on the {who}.", f"No eyes on the {who}."], "", Suggestion([f"Can't see the {who}.", f"Don't see the {who} anywhere."]))
    went, sure = WENT.search(t), not re.search(r"\b(?:maybe|probably|perhaps|might|could|i think|i guess|possibly)\b", t)
    where = went and (went[1] or re.sub(r"^(?!behind|into)", "to ", _polish("x " + went[2])[2:]))
    f = _facts(WENT.sub(" ", t))
    spot = f"{f.where} {f.place}".strip() + (f", {f.grid}" if f.grid else "")
    seen = f", last seen {spot}".replace("seen , ", "seen at ") if spot else ""
    name = who if _enemy(who) == who else f"the {who}"
    radio = f" {'Last seen heading' if sure else 'Possibly moved'} {where}!" if went else ""
    here = f" {'It went' if sure else 'Might have gone'} {where}!" if went else ""
    one, many = _article(who) + _casual(who), _enemy(who) == who or who.endswith("infantry")
    was, it = ("were", "them") if many else ("was", "it")
    here = here.replace("It went", "They went") if many else here
    return Suggestion([f"Lost visual on {name}{seen}!{radio}", f"No eyes on {name} any more{seen}!{radio}"], "" if went else "Say where it went, if you know.",
                      Suggestion([f"Careful, there {was} {one} {spot or 'here'}!{here}", f"There {was} {one} {spot or 'here'}, can't see {it} now!{here}"]))


def _correction(t):
    """"No, not the left one, the BTR on the right": what is wrong, then what is right."""
    m = re.match(r"(?:no\W+)*(?:no\W+(?=not|the|that|it's|i mean)|(?=not (?:the|that)\b))(?:(not (?:the |that )?(?:[\w-]+ )?(?:one|1|left|right|tank|btr|house|building|hill|guy))\W+)?"
                 r"(?:it's |i mean |i meant |but )*((?:the|that) .+)", t)
    if not m or "?" in t:
        return None
    f = _facts(m[2])
    if not f.located or not (f.targets or m[1]) or (not m[1] and re.search(r"\b(?:is|are|was|has|have|got)\b|'s\b", m[2])):
        return None
    right, wrong = _sentence(f.at(_list(f.targets)), f.place, f.range, f.grid), re.sub(r"\b1$", "one", m[1] or "not that one")
    here = _spot(f"the {_casual(_list(f.targets))}", f)
    if not f.targets:
        right = here = _polish(m[2].strip(" .,!")) + "!"
    return Suggestion([f"Negative, {wrong}! {right}", f"Correction: {right[:1].lower() + right[1:] if not right[:2].isupper() else right}"], "",
                      Suggestion([f"No, {wrong}! {here}", f"No no, {here[0].lower() + here[1:]}"]))


def _report(t):
    if QUESTION.search(t) or CAPTURED.search(t):
        return None                       # never turn a question into a contact
    f = _facts(t)
    if KILLED.search(t) or HIT.search(t):
        return _hit_call(t, f)
    enemy, fire = ENEMY.search(t), UNDER_FIRE.search(t)
    friendly = FRIENDLY.search(t) and not enemy
    if NEGATED.search(re.sub(r",?\s*(?:i'm |but )?not sure\b|\bi don't know\b|\bcan't tell (?:where|how far|what)\b", "", t)):
        return None
    if (m := ATTACKED.search(t)) and not re.match(r"(?:i|we|you)\b", t):
        call = _contact(t[:m.start()] + " , " + t[m.end():], _facts(t[:m.start()] + " , " + t[m.end():]))
        thing = m[1] and re.search(rf"^(?:{VEHICLES}|{FIXED})s?$|flag|point|position", m[1])
        verb = "they took out" if re.match("destroyed|killed", m[0]) else "they're hitting"
        after = _polish(f"{verb} our {m[1]}!") if thing else "Friendlies under fire!"
        if not (call.options[0] != "Contact!" or "hitting" in after):
            return Suggestion([after[0].upper() + after[1:]], "")
        after_here = after if thing else "They're shooting our guys!"
        return Suggestion([f"{o} {after}" for o in call.options if not o.endswith("over.")], call.tip,
                          Suggestion([f"{o} {after_here}" for o in call.local.options], call.tip))
    solid = [x for x in f.targets if not x.endswith(("infantry", "squad"))]
    if not f.located and not friendly and (enemy or (SEEN.search(t) or solid) and not USUALLY_OURS.search(_list(solid))):
        f.place = "close by" if CLOSE.search(t) else UNKNOWN if SOMEWHERE.search(t) else ""
    if not friendly and (KILL.search(t) or (solid and WRECKED.search(t))):
        tail = (f.where, f.place, f.grid)
        thing = _list([x for x in solid if not re.search(r"sniper|machine|marks", x)])
        if thing:
            one = "" if _enemy(thing) == thing else "one "
            return Suggestion([_sentence(f"{thing} destroyed", *tail), _sentence(f"Good hit, {thing} is out", *tail)],
                              local=Suggestion([_spot(f"scratch {one}{_casual(thing)}", f), _spot(f"{_casual(thing)} blown up", f)]))
        return Suggestion([_sentence("Enemy down", *tail), _sentence("Got him", *tail)],
                          local=Suggestion([_spot("got him", f), _spot("he's down", f)]))
    if fire:
        return _contact(t, f)
    if OWN.search(t):
        return None                       # our own movement, or an order
    if friendly:
        if f.targets and (f.where or f.grid):
            return Suggestion([_sentence(f.at(f"friendly {_list(f.targets)}"), f.range, f.grid, end=".")],
                              local=Suggestion([f"{_spot(f'friendly {_casual(_list(f.targets))}', f, '', end=',')} that's ours."]))
        return None
    vehicle = _list([x for x in solid if re.search(VEHICLES, x.lower()) and "logi" not in x])
    if vehicle and re.search(r"\b(?:tracked|immobili[sz]ed|stuck|(?:hit|shot|broke) (?:his|its|their|the) (?:tracks?|wheels?|engine))\b", t):
        return Suggestion([_sentence(f"{vehicle} is tracked", f.where, f.place, f.grid), f"{_sentence(vehicle)} It can't move!"],
                          local=Suggestion([_spot(f"that {vehicle} is stuck", f), _spot(f"that {vehicle} can't move", f)]))
    if vehicle and re.search(r"\b(?:i|we) (?:just )?(?:hit|damaged)\b|\b(?:is|got) (?:damaged|hit|smoking)\b", t):
        return Suggestion([_sentence(f"good hit on the {vehicle}", f.where, f.place, f.grid), f"{_sentence(vehicle + ' is hit')} Keep firing!"],
                          local=Suggestion([_spot(f"got a hit on that {vehicle}", f), f"{_sentence(f'that {vehicle} is hurt')} Keep shooting!"]))
    if enemy:
        return _contact(t, f)
    if re.search(rf"\b{NEED}\b", t):
        return None
    located = f.lead or f.range or f.grid or f.place
    seen = SEEN.search(t) or MOVING_IN.search(t) or (WE_HAVE.search(t) and not USUALLY_OURS.search(_list(solid)))
    if not f.targets and f.located and re.search(r"\b(?:there(?:'s| is)|i (?:see|saw|hear)) (?:someone|somebody|an? (?:guy|man|dude|person|player))\b", t):
        spot = f.at(f"movement {f.place}".strip())
        return Suggestion([_sentence(spot, f.range, f.grid), f"{_sentence(spot, f.range, f.grid)} Check your target!"],
                          local=Suggestion([_spot("careful, there's someone", f), _spot("hey, there's someone", f)]))
    hiding = f.place and " of " in f.place or f.place and not re.search(r"flag|point|objective|HAB|FOB|radio|rally|main|base", f.place)
    if ((THEY.search(t) and (f.lead or f.grid or hiding)) or (solid and len(t.split()) <= 3 and TARGET.match(t) and not USUALLY_OURS.search(_list(solid))) or (f.targets and located and seen)
            or (solid and COMING_AT_US.search(t))
            or (f.targets and f.lead and (f.range or not solid or "bearing" in f.lead))
            or (re.search(r"sniper|machine gun", _list(solid)) and located)
            or (solid and SEEN.search(t) and not USUALLY_OURS.search(_list(solid)))
            or (f.targets and located and (TARGET.match(t) or TARGET.match(_strip(t))) and not USUALLY_OURS.search(_list(solid)))):
        return _contact(t, f)
    return None


# ---------------------------------------------------------------- phrase book, orders, fallback

OFFER = re.compile(r"\b(?:i'm|i am|we're|we are|i'll|we'll) (?:going to |gonna )?(?:get|getting|bring|bringing|grab|grabbing|send|sending|giving|give)\b")


def _look_up(t, book, check_not=True):
    for pattern, options, tip in book:
        m = re.search(pattern, t)
        if m and not (check_not and NOT.search(t) and not NOT.search(m[0])):
            f = _facts(t)
            at = f" at {f.grid}" if f.grid else f" {f.place}" if f.place else f" {f.where}" if f.where else ""
            side = f.lead or at
            here = [o.replace("{at}", at.replace(" grid ", " ")) for o in LOCAL.get(options[0], [])]
            return Suggestion([o.replace("{at}", at).replace("{dir}", side) for o in options], tip, Suggestion(here, tip) if here else None)
    return None


def _strip(t):
    core = re.sub(r"\s+", " ", FILLER.sub(" ", t))
    core = re.sub(r"\s+([,.?!])", r"\1", core)
    core = re.sub(r"([,.?!])(?:\s*[,.?!])+", r"\1", core)
    return re.sub(r"^(?:\W|so\b|and\b|okay\b|ok\b|alright\b|yeah\b|well\b)+", "", core).strip(" ,")


def _warn(t):
    """"Defend the hab, they're coming from the west": keep both the order and the enemy."""
    m = re.match(rf"((?:{ORDER})\b[^.,!?]*)[.,!?]+ ?(?:and |there(?:'s| is| are) )?(.*\b(?:they|enem|{VEHICLES}|sniper).*)", _strip(t))
    f = _facts(m[2]) if m else None
    source = f and (f.source or (f.place[3:] if f.place.startswith("on the ") and " of " in f.place else ""))
    if not source or "?" in t or NEGATED.search(t):
        return None
    order, who = _polish(m[1].strip()), _list(f.targets) or "enemy"
    coming, here = MOVING_IN.search(m[2]), _casual(who)
    seen = f.at(who) if f.where else f"{who} {f.place}"
    casual = _sentence(f"{here} coming from {source}" if f.targets else f"they're coming from {source}") if coming else _spot(here, f)
    return Suggestion([f"{_sentence(f'{who} pushing from {source}' if coming else seen)} {order}!", f"{order}! {_sentence(seen)}"],
                      local=Suggestion([f"{casual} {order}!", f"Heads up! {casual} {order}!"]))


ASK = re.compile(r"\b(?:can|could|would|will) (?:you|someone|anyone|somebody)(?: guys)?(?: please)? (push|attack|defend|hold|move|flank|clear|build|fix|repair|destroy|protect|watch) ([^.,!?]+)")


def _order(t):
    """"We should move to the ridge" -> "Move to the ridge!", and the same for "we're moving to..."."""
    if (m := ASK.search(t)) and len(m[2].split()) <= 9:
        what = f"{m[1]} {re.sub(r' please$', '', m[2])}"
        return Suggestion([_polish(f"need you to {what}, over."), _polish(f"{what}, how copy?")], "", Suggestion([_polish(f"can you {what}?")]))
    core = _strip(t)
    core = re.sub(r"\b(?:going to|gonna) (move|push|head|attack|defend|hold|flank)\b",
                  lambda m: "moving" if m[1] == "move" else "flanking" if m[1] == "flank" else m[1] + "ing", core)
    core = re.sub(r"^(we'll|i'll) (move|push|head|attack|defend|hold|flank)\b", lambda m: f"{'we are' if m[1][0] == 'w' else 'i am'} " + (
                  "moving" if m[2] == "move" else "flanking" if m[2] == "flank" else m[2] + "ing"), core)
    if m := re.match(r"(we're|we are|i'm|i am) (?:going to |gonna )?"
                     r"(moving|pushing|heading|attacking|defending|holding|flanking)\b([^.,!?]*)", core):
        rest = re.sub(r"\bnow\b", "", m[3]).strip()
        if rest and len(rest.split()) <= 8:
            return Suggestion([_polish(f"{m[2]} {rest} now."), _polish(f"{m[1]} {m[2]} {rest}, how copy?")],
                              local=Suggestion([_polish(f"{m[1]} {m[2]} {rest}."), _polish(f"heads up, {m[1]} {m[2]} {rest}.")]))
    if re.search(r"\b(?:we should|we need to|we have to|we gotta|let's|lets)\b", t) and "?" not in t:
        if (m := re.match(rf"({ORDER})\b (.+)", core)) and len(m[2].split()) <= 10:
            rest = m[2].strip(" .!,")
            verb = "move" if m[1] == "go" and rest.startswith("to ") else m[1]
            return Suggestion([_polish(f"{verb} {rest}!"), _polish(f"squad, {verb} {rest}!")], "Give it as an order.",
                              Suggestion([_polish(f"let's {m[1]} {rest}!"), _polish(f"come on, {m[1]} {rest}!")]))
    return None


TACTICAL = re.compile(
    rf"\b(?:move|moving|push|attack|defend|hold|flank|cover|build|flag|point|squad|follow|spawn|"
    rf"smoke|regroup|north|south|east|west|(?:{VEHICLES.replace('|car', '')}|{FIXED}|{GUNNERS})s?|enemy|enemies|ammo|medic)\b")


def _tighten(t):
    core = _strip(t)
    before, after = len(_bare(t).split()), len(_bare(core).split())
    if not TACTICAL.search(t) or not 3 <= after <= 10 or before - after < max(2, before / 4):
        return None
    return Suggestion([_polish(core + ("" if core[-1] in ".?!" else "."))], "Same message, fewer words.")


def _decide(text):
    t, learned = _squad_words(clean(text))
    verdict, s = _judge(t, text)
    if not learned:
        return verdict, s
    if not s or not any(w.lower() in " ".join(s.options).lower() for w in learned):
        core = _strip(t).rstrip(".")         # your own sentence, with the right word in it
        s = Suggestion([_polish(core + ("" if core[-1] in "?!" else "?" if QUESTION.search(core) else "."))])
    taught = [o for o in s.options if any(w.lower() in o.lower() for w in learned)]
    s = replace(s, options=taught + [o for o in s.options if o not in taught])       # the ways that use the word first
    lesson = "\n".join(f"Squad word: {w} = {ABOUT[w]}" for w in learned)
    teach = lambda x: x and Suggestion(x.options, f"{lesson}\n{x.tip}".strip(), teach(x.local))
    return "say", teach(s)


VERBS = rf"{ORDER}|bring|send|get|give|need|shoot|throw|pick|follow|come|wait|stop|fall|look|be|don't|spread"
SPLIT = re.compile(r"(?<=[.!?;,])\s+|,?\s+(?:and then|and|but|then|because|so)\s+(?=(?:please |just |also )?(?:i|i'm|i'll|we|we're|we'll|they|they're|he|he's|it|it's|"
                   rf"there|there's|you|let's|can|could|someone|somebody|careful|{VERBS})\b)")
SMALL_TALK = re.compile(r"\b(?:(?:can't|don't|not|i) (?:tell|know|sure)(?: exactly)?(?: where| what| how far| how many| who)?|(?:i|we|you|he|she|it|they|there|that|here)'(?:m|re|s|ll|ve|d)|"
                        r"i|we|they|he|she|me|us|him|them|have|has|got|friendly|friendlies|some|maybe|he|it|it's|is|are|am|a|an|the|this|that|and|but|so|then|now|right|here|there|there's|quick(?:ly)?|fast|everyone|everybody|"
                        r"team|squad(?: \d+)?|command|please|thanks|thank you|sorry|okay|ok|yes|yeah|no|not|sure|careful|be|watch out|look|listen|again|well|what the hell|what the|hell|god|come on|"
                        r"away|around|about|only|also|too|very|really|one|1|to|of|at|on|in|from|with|my|our|know|see|said|say|wait|hurry|hurry up)\b|[^\w\s]")


def _leftover(c):
    """The words that still mean something once fillers, directions and distances are gone."""
    c = FILLER.sub(" ", c)
    for pattern in (GRID, SIDE_OF, RANGE, BEARING, COMPASS, CLOCK, SIDE, PLACE, SMALL_TALK):
        c = pattern.sub(" ", c)
    return c.split()


def _kind(c):
    if not _leftover(c) and not re.search(r"\bno ?(?:one|1|body)\b", c):
        f = _facts(c)
        return "facts" if f.located or f.range else "talk"
    if KILLED.search(c) or HIT.search(c):
        return "report"
    if FRIENDLY.search(c) and not ENEMY.search(c):
        return "own"
    if _look_up(c, URGENT) or _report(c):
        return "report" if _report(c) else "own"
    if (_look_up(c, REQUESTS) and not NOT.search(c) and not OFFER.search(c)) or _look_up(c, QUESTIONS, check_not=False) or _look_up(c, SITUATIONS) or _order(c):
        return "own"
    if QUESTION.search(c) or NEGATED.search(c) or OWN.search(c):
        return "own"
    going = re.match(r"(?:they|he|it)\b.*\b(?:coming|heading|pushing|moving|going)\b(.*)", c)
    if going and _leftover(going[1]) and not _facts(c).located:
        return "own"                         # a place I do not know: shown as "..."
    return "report" if _targets(c) or ENEMY.search(c) or going else "own"


def _join(parts, pick):
    """Puts the pieces back in order. None stands for something that was not understood."""
    count = min(3, max(len(pick(p)) for p in parts if p))
    lines = []
    for i in range(count):
        line = ""
        for n, p in enumerate(parts):
            piece = "..." if p is None else pick(p)[i % len(pick(p))]
            if n < len(parts) - 1:
                piece = re.sub(r", (?:over\.|how copy\?)$", ".", piece)
            if not (piece == "..." and line.endswith("...")):
                line = f"{line} {piece}".strip()
        lines.append(line)
    return list(dict.fromkeys(lines))


def _judge(t, text):
    """Reads a message piece by piece when it says several different things."""
    if m := re.match(r"((?:squad \d+|command)\W+this is (?:squad \d+|command|\w+))\W+(.+)", t):
        verdict, s = _judge(m[2], m[2])
        if verdict != "say":
            return verdict, s
        who = _polish(m[1])
        named = lambda x: x and Suggestion([f"{who}. {o}" for o in x.options], x.tip, named(x.local))
        return "say", named(s)
    special = _correction(t) or _lost(t) or _warn(t)
    if special:
        return "say", special
    groups = []                              # [kind, words]
    for c in filter(None, SPLIT.split(t)):
        kind = _kind(c)
        if kind == "talk":
            continue
        same = next((g for g in groups if g[0] == "report"), None) if kind == "report" else groups[-1] if kind == "facts" and groups else None
        if same:
            same[1] += (" " if same[1][-1] in ".,!?;" else ", ") + c
        else:
            groups.append(["report" if kind == "facts" else kind, c])
    if len(groups) < 2:
        verdict, s = _judge_one(t, text)
        if verdict == "unclear" and groups and len(groups[0][1]) < len(t):
            return _judge_one(groups[0][1], groups[0][1])          # without the small talk around it
        return verdict, s
    parts, understood = [], 0
    hit = any(HIT.search(g[1]) for g in groups)
    for kind, words in groups:
        if hit and kind == "own" and re.search(r"\bmedic\b|\brevive\b|\bhelp me\b", words):
            continue                         # "I'm hit, need a medic" already says it
        verdict, s = _judge_one(words, words)
        if verdict == "good":
            s = Suggestion([_polish(_strip(words).rstrip(" .!,") + "!")])
        understood += verdict == "say"
        said = " ".join(p.options[0] for p in parts if p)
        if s and (s.options[0] in said or set(_bare(_strip(words)).split()) <= set(_bare(said).split())):
            continue                         # said twice
        parts.append(s)
    if not understood:
        return _judge_one(t, text)
    if len(parts) == 1:
        return "say", parts[0]
    tip = next((p.tip for p in parts if p and p.tip), "")
    return "say", Suggestion(_join(parts, lambda p: p.options), tip, Suggestion(_join(parts, lambda p: (p.local or p).options), tip))


def _proper(t):
    """A contact report with nothing to improve: only the right words, and none that could be left out."""
    if re.search(r"\bdegrees\b", t) or (BEARING.search(t) and "bearing" not in t):
        return False                          # "bearing two four zero", not "240 degrees"
    for m in TARGET.finditer(t):
        if m[6] and m[6] != "infantry" or VEHICLE_NAMES.get(m[3], "").lower() in ("helo", "jet", "vehicle", "plane"):
            return False                      # "people", "helicopter"
    for pattern in (GRID, SIDE_OF, RANGE, BEARING, COMPASS, CLOCK, SIDE, PLACE, TARGET):
        t = pattern.sub(" ", t)
    return not re.sub(r"\b(?:contact|taking fire|eyes on|an?|the|to|on|at|in|and|with|from|enemy|possible|multiple|over)\b|[^\w]", " ", t).split()


def _judge_one(t, text):
    bare = _bare(t)
    if not bare:
        return "unclear", None
    if bare in GOOD or _bare(text) in GOOD:
        return "good", None
    core = _bare(_strip(t))
    lead = re.sub(r"^(?:(?:yeah|yes|yep|ok|okay|alright|sure|so|well)\s+)+(?=\S)", "", core)
    for candidate in (bare, core, lead):
        for pattern, options, tip in REPLIES:
            if re.fullmatch(pattern, candidate):
                return "say", Suggestion(options, tip, Suggestion(LOCAL[options[0]]))

    f = _facts(t)
    if re.match(r"(?:contact|taking fire|eyes on)\b", bare) and (f.lead or f.grid) and f.targets and _proper(t):
        return "good", None
    asking = re.match(r"(?:where|who|what|is|are|did)\b", t)
    found = ((None if asking else _look_up(t, URGENT)) or _report(t) or _warn(t)
             or (None if NOT.search(t) or OFFER.search(t) else _look_up(t, REQUESTS))
             or _look_up(t, QUESTIONS, check_not=False)
             or (None if QUESTION.search(t) else _look_up(t, SITUATIONS))
             or _order(t) or _tighten(t))
    if found:
        return "say", found
    if re.match(rf"(?:everyone |squad \d+ )?(?:{ORDER})\b", bare) and core == bare and 2 <= len(bare.split()) <= 8 and "?" not in t:
        return "good", None                   # a short clear order
    return "unclear", None


REALLY_ASKING = re.compile(QUESTION.pattern.split("|", 1)[1] + r"|\b(?:you|your|any\w*)\b|^we(?:'re)? (?!have|got)")


def _told(text):
    """A voice that goes up at the end gets a "?", but "people pushing from the south?" is still a report."""
    if not text.rstrip().endswith("?") or REALLY_ASKING.search(clean(text)):
        return text
    return text.rstrip(" ?") + "."


def is_report(text):
    """True when this tells where enemies are or what they do, even if there is no better way to say it."""
    return any(_kind(c) == "report" and (SEEN.search(c) or MOVING_IN.search(c) or _facts(c).located)
               for c in SPLIT.split(clean(_told(text))) if c)


def review(text, shuffle=True, local=False):
    """("say", Suggestion) | ("good", None) | ("unclear", None)

    local=True gives the relaxed wording for people standing near you.
    """
    verdict, s = _decide(text)
    if verdict == "unclear" and (told := _told(text)) != text:
        verdict, s = _decide(told)
    if s is None:
        return verdict, None
    said = _bare(clean(text))
    if local and s.local:
        if not said.startswith("enemy") and said in [_bare(clean(o)) for o in s.options]:
            return "good", None               # radio talk is fine on local too
        s = s.local
    options = list(dict.fromkeys(s.options))
    others = [o for o in options if _bare(clean(o)) != said]
    if len(others) < len(options):
        if not (not local and said.startswith("enemy") and others and others[0].startswith("Contact")):
            return "good", None               # already one of the soldier's ways
        options = others                      # "enemy tank on the right" is fine, "contact right" is better
    if shuffle:
        random.shuffle(options)               # soldiers do not all talk the same
    return "say", Suggestion(options, s.tip, s.local)


def suggest(text, local=False):
    return review(text, shuffle=False, local=local)[1]
