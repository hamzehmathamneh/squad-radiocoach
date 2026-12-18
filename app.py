"""Decides what each subtitle says: the right way to say a call, calls to prepare, and what a call means."""

from calls import URGENT
from coach import closest, coach, short
from explain import explain
from local import LOCAL
from phrases import is_report, review
from progress import instead, names, slip
from speech import RATE

MEANING_SECONDS = 8
PREPARE_SECONDS = 12          # at least this long: read it, press the voice key and say it
SECONDS_PER_WORD = 0.3        # an easy reading speed
LONGEST = 20
REWARD_SECONDS = 3
LISTEN_BACK = 10              # seconds of game sound that a tap on F9 explains
WORDS_EXPLAINED = 2
MOST_OPTIONS = 2              # F8: ways to say it
# calls that save lives right now are shown in red, in both the radio and the local version
DANGER = {way for _, ways, _ in URGENT for way in ways}
DANGER |= {way for line in DANGER for way in LOCAL.get(line, ())}
NOT_UNDERSTOOD = "Try: what you see, which way, how far."


def reading_time(s, line, heard="", tip=""):
    """seconds_on_screen for a few words, then more for every extra word."""
    words = len(line.split()) + len(tip.split()) + len(heard.split()) / 2     # your own words need only a glance
    return min(max(LONGEST, s.seconds_on_screen), s.seconds_on_screen + SECONDS_PER_WORD * max(0, words - 4))


def is_local(channel, s):
    """True when this channel gets the relaxed wording."""
    return s.relaxed_local and channel.upper() == "LOCAL"


def coached(said, options, tip, s, taught=None):
    """The line closest to what was said, and the few things in it to learn.

    taught: the tips shown since the start. Each one is shown only once.
    """
    line, extra = closest(said, options), {}
    if s.show_what_you_said:
        pieces, spots, tip = coach(said, line, tip)
        notes, ask = short(pieces, spots, line, tip)
        extra = dict(notes=notes, ask=ask)
    tip = tip.replace("Squad word: ", "")
    if taught is not None:
        new = [row for row in tip.split("\n") if row and row not in taught]
        taught.update(new)
        tip = "\n".join(new)
    return line, dict(extra, tip=tip)


def coached_seconds(s, line, extra):
    """Time to read the line and what is marked in it."""
    return reading_time(s, line, " ".join(wrong for *_, wrong in extra.get("notes", ())), f"{extra['tip']} {extra.get('ask', '')}")


def reward_card(won, channel):
    """Shown once, when something that used to go wrong was said right."""
    line = f"Fixed: {names(won)}"
    tip = instead(*won.values()) if len(won) == 1 else "You used to get these wrong."
    return dict(line=line, tag=channel, tip=tip, won=True, notes=[(len("Fixed: "), len(line), "")], seconds=REWARD_SECONDS)


def card(said, channel, s, progress=None, taught=None):
    """What to put on screen for one call, or None to stay quiet.

    progress: remembers the mistakes. Relaxed local wording is left out of it, because the right words differ there.
    """
    if not said:
        return None
    verdict, result = review(said, local=is_local(channel, s))
    if is_local(channel, s):
        progress = None
    if result is None:
        won = progress.update(said, clear=verdict == "good" or is_report(said))[0] if progress else []
        if won:
            return reward_card(won, channel)
        tick = verdict == "good" and s.show_tick_when_correct
        return dict(line="Good call.", tag=channel, seconds=1.2) if tick else None
    line, extra = coached(said, result.options, result.tip, s, taught)
    if progress:
        won, slipped = progress.update(said, coach(said, line)[0], result.options)
        if slipped or won:                    # one small line at most, and this news goes first
            extra["tip"] = slip(slipped[0]) if slipped else f"Fixed: {names(won)}. Well done!"
    return dict(line=line, tag=channel, danger=line in DANGER, seconds=coached_seconds(s, line, extra), **extra)


def prepared_card(said, s, taught=None):
    """Good ways to say it, to pick from before talking."""
    verdict, result = review(said, shuffle=False) if said else ("unclear", None)
    if result:
        best, extra = coached(said, result.options, result.tip, s, taught)
        options, marks = [best, *(o for o in result.options if o != best)][:MOST_OPTIONS], ()
        near, radio = ([k for k, v in s.keys.items() if is_local(v, s) == here] for here in (True, False))
        if result.local and near and radio:
            options, casual = options[:1], result.local.options[:1]
            marks = [("/".join(radio), [s.keys[k] for k in radio])] * len(options) + [("/".join(near), [s.keys[k] for k in near])] * len(casual)
            options = options + casual
        lines = "\n".join(options)
        return dict(line=lines, marks=marks, tag="PREPARE", seconds=max(PREPARE_SECONDS, coached_seconds(s, lines, extra)), **extra)
    if verdict == "good":
        return dict(line=said, tag="PREPARE", heard="Good as it is", seconds=PREPARE_SECONDS)
    return dict(line="No suggestion for that one", tag="PREPARE", heard=f"“{said}”" if said else "Didn't hear you",
                tip=NOT_UNDERSTOOD, seconds=4)


def meaning_card(said, s):
    """What somebody said, in plain English, with the special words explained."""
    if not said:
        return dict(line="Couldn't make that out", tag="MEANING", heard="Too quiet or too much noise",
                    tip=f"Hold {s.explain_key} and repeat the words you heard.", seconds=5)
    plain, words = explain(said)
    tip = "\n".join(f"{word} = {meaning}" for word, meaning in words[:WORDS_EXPLAINED])
    return dict(line=plain, tag="MEANING", heard=f"“{said}”", tip=tip,
                seconds=max(MEANING_SECONDS, reading_time(s, plain, said, tip)))


def heard_text(game, mic, transcriber):
    """The words to explain: what you repeated yourself, or else what the game played."""
    played = transcriber.text(game)
    if not played and len(game) > LISTEN_BACK * RATE / 2:
        played = transcriber.text(game[len(game) // 2:])          # gunfire earlier on can hide the last sentence
    yours = transcriber.text(mic) if mic is not None else ""
    if yours and played:                      # loud speakers: your mic only heard the game, so use the clean copy
        a, b = set(yours.lower().split()), set(played.lower().split())
        return played if len(a & b) >= len(a) / 2 else yours
    return yours or played
