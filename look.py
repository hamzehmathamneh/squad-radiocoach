"""Draws the subtitle as a battered field radio, and makes it move. No window code here."""
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

INK, MUTED, DARK, TIP = (246, 244, 230), (186, 188, 166), (14, 16, 11), (222, 212, 180)
# The same colours as Squad's own voice channels: blue, green, orange.
NETS = {"LOCAL": (84, 168, 232), "SQUAD": (134, 190, 92), "COMMAND": (240, 168, 48)}
OTHER = (214, 208, 186)     # F8 and everything that is not a voice channel
DANGER = (238, 66, 44)
WRONG, RIGHT, ASK = (255, 128, 96), (166, 230, 112), (250, 196, 84)      # the coach's marks
PAINT, RED_PAINT, STEEL = (41, 46, 31), (158, 34, 22), (150, 148, 132)
SCALE = 0.76                # of the original drawing, which was too big in the game
SMOOTH = 3                  # shapes are drawn this much larger, then shrunk, for clean diagonals
STATIC = 0.24               # seconds of static when a card arrives


@dataclass
class Card:
    picture: Image.Image    # with the whole timer line
    spent: Image.Image      # the timer line when the time is over
    belt: tuple             # where that line is: left, top, right, bottom
    wave: tuple             # or None
    color: tuple


def color_of(tag):
    return NETS.get(tag, OTHER)


def _font(size, style):
    for name in ("bahnschrift.ttf", "segoeuib.ttf", "arial.ttf"):
        try:
            font = ImageFont.truetype(name, size)
        except OSError:
            continue
        if name == "bahnschrift.ttf":
            font.set_variation_by_name(style)
        return font
    return ImageFont.load_default(size)


def _wrap(text, font, width):
    """Splits on words so that each line fits the width."""
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split():
            longer = f"{line} {word}".strip()
            if line and font.getlength(longer) > width:
                lines.append(line)
                longer = word
            line = longer
        lines.append(line)
    return lines


def _even(text, font, width):
    """Wraps into as few rows as fit, about equally long, so that no word is left alone."""
    rows = _wrap(text, font, width)
    if len(rows) > 1:
        narrow, wide = width / 2, width
        while wide - narrow > 4:
            middle = (narrow + wide) / 2
            narrow, wide = (narrow, middle) if len(_wrap(text, font, middle)) == len(rows) else (middle, wide)
        rows = _wrap(text, font, wide)
    return rows


def _labels(notes, rows, font, big, shift, gap):
    """Places each wrong word above its right one: {row: [(middle of the label, middle of the right word, wrong)]}."""
    placed, seen = {}, 0
    for i, row in enumerate(rows):
        edge = 0                                                             # where the label before it ends
        for start, end, wrong in notes:
            a, b = start - seen, min(end - seen, len(row))
            if not wrong or not 0 <= a < b or len(wrong.split()) > 5:
                continue
            left, right = big.getlength(row[:a]) + shift, big.getlength(row[:b]) + shift
            half = font.getlength(wrong) / 2
            middle = max((left + right) / 2, edge + half)
            if middle - half < right:
                placed.setdefault(i, []).append((middle, min(max(middle, left), right), wrong))
                edge = middle + half + gap
        seen += len(row) + 1
    return placed


def _noise(rng, w, h, grain):
    """Smooth noise from 0 to 1, with blotches about `grain` pixels wide."""
    small = rng.integers(0, 256, (h // grain + 2, w // grain + 2), np.uint8)
    return np.asarray(Image.fromarray(small).resize((w, h), Image.BICUBIC), np.float32) / 255


def _metal(mask, px, red_until=0):
    """Painted steel: grain, dirt, and paint chipped off along the edges."""
    w, h = mask.size
    rng = np.random.default_rng(w * 7 + h)               # the same card always has the same scratches
    light = np.linspace(1.3, 0.72, h, dtype=np.float32)[:, None]
    light = light * (0.84 + 0.3 * _noise(rng, w, h, px(46))) + (rng.random((h, w), np.float32) - 0.5) * 0.13
    paint = np.tile(np.array(PAINT, np.float32), (h, w, 1))
    paint[:, :red_until] = RED_PAINT
    color = paint * light[..., None]
    framed = Image.new("L", (w + 2 * px(8), h + 2 * px(8)), 0)
    framed.paste(mask, (px(8), px(8)))
    inside = np.asarray(framed.filter(ImageFilter.GaussianBlur(px(3))), np.float32)[px(8):px(8) + h, px(8):px(8) + w] / 255
    wear = _noise(rng, w, h, px(5)) * 0.6 + _noise(rng, w, h, px(17)) * 0.6
    chips = np.clip((wear - 0.22 - inside * 0.78) * 7, 0, 1)[..., None] * 0.8
    color = color * (1 - chips) + np.array(STEEL, np.float32) * chips
    panel = Image.fromarray(np.clip(color, 0, 255).astype(np.uint8)).convert("RGBA")
    panel.putalpha(mask.point(lambda v: v * 240 // 255))
    return panel


def render(line, tag="", heard="", tip="", screen=(1920, 1080), marks=(), size=1.0, danger=False, hero=False, notes=(), ask="", won=False):
    """Draws one card: the line to say, and as little else as possible.

    marks: for each line of text, the ("B/G", ["SQUAD", "COMMAND"]) to say it on, instead of an arrow.
    notes: the (start, end, wrong words) of each correction in the first line. The wrong words go above the right ones.
    ask: what was missing, like "how far?".
    danger: red, for calls that save lives right now. hero: larger, for the first card.
    won: green, for a mistake that is fixed now.
    """
    u = screen[1] / 1080 * SCALE * size
    px = lambda n: max(1, round(n * u))
    net = color_of(tag)
    color = DANGER if danger else RIGHT if won else net
    big_size = 48 if hero else 36
    big, small, label = _font(px(big_size), "Bold SemiCondensed"), _font(px(17.5), "Regular"), _font(px(18), "Bold SemiCondensed")
    plain = _font(px(21), "SemiBold SemiCondensed")
    name = next(f for f in (_font(px(n), "Bold SemiCondensed") for n in (16, 14, 12, 10, 8)) if f.getlength(tag) <= px(70) or f.size <= px(8))
    max_text = round(min(screen[0] * 0.55, 1000 * u))

    options = line.split("\n")
    marker = round(max(label.getlength(k) for k, _ in marks)) + px(26) if marks else px(24) if len(options) > 1 else 0
    rows = [(row, i == 0) for option in options for i, row in enumerate(_even(option, big, max_text - marker))]
    wave_w = px(84) if heard else 0
    heard_rows = _wrap(heard, small, max_text - wave_w - px(20)) if heard else []
    tip_rows = _wrap(tip, small, max_text) if tip else []
    labels = _labels(notes, [r for r, _ in rows], plain, big, marker, px(12))
    last = len(_even(options[0], big, max_text - marker)) - 1                # the question stands after the first option
    ask_x = marker + big.getlength(rows[last][0]) + px(16)
    ask_w = plain.getlength(f"+ {ask}") if ask else 0
    if ask and ask_x + ask_w > max_text:                                     # no room: on a row of its own
        last += 1
        rows.insert(last, ("", False))
        ask_x = marker

    # ---- measure: speaker on the left, words on the right, timer line along the bottom
    speaker, left, right, cut = px(80), px(98), px(26), px(16)
    big_h, small_h, note_h, belt_h = px(big_size * 1.17), px(21), px(33), px(3)
    inner = max([big.getlength(r) + marker for r, _ in rows] + [small.getlength(r) for r in tip_rows] + [px(280)]
                + [small.getlength(r) + px(20) + wave_w for r in heard_rows] + [ask_x + ask_w if ask else 0]
                + [middle + plain.getlength(wrong) / 2 for row in labels.values() for middle, _, wrong in row])
    w = round(left + inner + right)
    head_h = small_h * len(heard_rows) + px(4) if heard_rows else 0
    tip_h = small_h * len(tip_rows) + px(4) if tip_rows else 0
    words_h = head_h + big_h * len(rows) + note_h * len(labels) + tip_h
    h = max(words_h + px(36), px(100))
    head_y = y = px(12) + (h - px(36) - words_h) // 2
    y += head_h
    row_y = []                                                               # the middle of each row of big text
    for i in range(len(rows)):
        y += note_h if i in labels else 0
        row_y.append(y + big_h / 2)
        y += big_h
    tip_y, belt_y = y + px(4), h - px(11) - belt_h
    wave = (w - right - wave_w, head_y, w - right, head_y + px(20)) if heard else None

    S = SMOOTH
    at = lambda *points: [(x * S, y * S) for x, y in points]
    mask = Image.new("L", (w * S, h * S), 0)
    ImageDraw.Draw(mask).polygon(at((cut, 0), (w - cut, 0), (w, cut), (w, h - cut), (w - cut, h), (cut, h), (0, h - cut), (0, cut)), fill=255)
    mask = mask.resize((w, h), Image.LANCZOS)
    panel = _metal(mask, px, speaker if danger else 0)

    # ---- line work
    art = Image.new("RGBA", (w * S, h * S), (*color, 0))
    d = ImageDraw.Draw(art)
    d.rounded_rectangle(at((speaker, px(6)), (w - px(7), h - px(6))), px(5) * S, fill=(6, 8, 5, 150))       # dark glass under the words
    d.line(at((speaker, px(8)), (speaker, h - px(8))), fill=(*color, 255), width=px(3) * S)
    if danger:                                                                                              # warning tape
        d.rectangle(at((speaker, 0), (w, px(8))), fill=(18, 14, 10, 255))
        for x in range(speaker, w, px(20)):
            d.polygon(at((x + px(7), 0), (x + px(17), 0), (x + px(10), px(8)), (x, px(8))), fill=(*color, 255))
    cx, cy, r = px(40), h / 2 - (px(10) if tag else 0), px(25)
    d.ellipse(at((cx - r - px(3), cy - r - px(3)), (cx + r + px(3), cy + r + px(3))), fill=(12, 14, 9, 255), outline=(98, 102, 78, 255), width=px(1.6) * S)
    for gx in range(-4, 5):                                                                                 # speaker holes
        for gy in range(-4, 5):
            x, y = cx + (gx + (gy % 2) / 2) * px(6), cy + gy * px(5.4)
            if (x - cx) ** 2 + (y - cy) ** 2 < (r - px(2)) ** 2:
                d.ellipse(at((x - px(1.8), y - px(1.8)), (x + px(1.8), y + px(1.8))), fill=(*color, 205))
    for i, row in labels.items():                                                                           # arrow from the wrong word to the right one
        y1 = row_y[i] - big_h / 2 + px(1)
        for _, x, _ in row:
            d.polygon(at((left + x - px(5), y1 - px(6)), (left + x + px(5), y1 - px(6)), (left + x, y1)), fill=(*RIGHT, 255))
    starts = [y for y, (_, first) in zip(row_y, rows) if first] if marker else []
    for i, my in enumerate(starts):
        if marks:
            nets = marks[i][1]
            d.rounded_rectangle(at((left, my - px(11)), (left + marker - px(12), my + px(11))), px(3) * S,
                                outline=(*(color_of(nets[0]) if len(nets) == 1 else OTHER), 255), width=px(2) * S)
        else:
            d.polygon(at((left, my - px(7)), (left + px(11), my), (left, my + px(7))), fill=(*color, 255))
    art = art.resize((w, h), Image.LANCZOS)
    art.putalpha(ImageChops.multiply(art.getchannel("A"), mask))
    panel.alpha_composite(art)

    # ---- words
    d = ImageDraw.Draw(panel)
    if tag:
        d.text((cx, cy + r + px(15)), tag, font=name, fill=net, anchor="mm")
    for my, (keys, nets) in zip(starts if marks else (), marks):
        x = left + (marker - px(12) - label.getlength(keys)) / 2
        for i, (key, channel) in enumerate(zip(keys.split("/"), nets)):      # each key in its own colour
            if i:
                d.text((x, my), "/", font=label, fill=OTHER, anchor="lm")
                x += label.getlength("/")
            d.text((x, my), key, font=label, fill=color_of(channel), anchor="lm")
            x += label.getlength(key)
    for i, row in enumerate(heard_rows):
        d.text((left, head_y + small_h * (i + 0.5)), row, font=small, fill=MUTED, anchor="lm")
    seen = 0                                                                 # how much of the text has been drawn
    for i, (row, _) in enumerate(rows):
        x, y = left + marker, row_y[i]
        d.text((x + px(2), y + px(2)), row, font=big, fill=(0, 0, 0), anchor="lm")
        d.text((x, y), row, font=big, fill=INK, anchor="lm")
        for start, end, _ in notes:                                          # the right words again, in green
            a, b = max(start - seen, 0), min(end - seen, len(row))
            if a < b:
                d.text((x + big.getlength(row[:a]), y), row[a:b], font=big, fill=RIGHT, anchor="lm")
        for middle, _, wrong in labels.get(i, ()):
            d.text((left + middle, y - big_h / 2 - note_h / 2 - px(4)), wrong, font=plain, fill=WRONG, anchor="mm")
        seen += len(row) + 1 if row else 0
    if ask:
        d.text((left + ask_x, row_y[last] + px(2)), f"+ {ask}", font=plain, fill=ASK, anchor="lm")
    for i, row in enumerate(tip_rows):
        d.text((left, tip_y + small_h * (i + 0.5)), row, font=small, fill=TIP, anchor="lm")

    belt = (left, belt_y, w - right, belt_y + belt_h)
    spent = panel.crop(belt)
    panel.paste(color, belt)
    return Card(panel, spent, belt, wave, color)


def _cut_mask(w, h, cut):
    """A plate with cut corners, like the subtitle."""
    S = SMOOTH
    mask = Image.new("L", (w * S, h * S), 0)
    ImageDraw.Draw(mask).polygon([(x * S, y * S) for x, y in ((cut, 0), (w - cut, 0), (w, cut), (w, h - cut), (w - cut, h), (cut, h), (0, h - cut), (0, cut))], fill=255)
    return mask.resize((w, h), Image.LANCZOS)


def plate(height):
    """The maker's plate of the radio: the flag of Jordan and "Made with love in Jordan"."""
    h, px = height, lambda n: max(1, round(n * height / 48))
    S = 4
    font = _font(px(16) * S, "Bold SemiCondensed")
    first, second = "MADE WITH", "IN JORDAN"
    flag_w, flag_h, left = px(52), px(26), px(11)
    text_x, heart = left + flag_w + px(10), px(13)
    w = round(text_x + (font.getlength(first) + 0) / S + px(5) + heart + px(11))
    panel = _metal(_cut_mask(w, h, px(7)), px)
    art = Image.new("RGBA", (w * S, h * S), (*INK, 0))
    d = ImageDraw.Draw(art)
    x, y, fw, fh = left * S, (h - flag_h) / 2 * S, flag_w * S, flag_h * S
    for i, stripe in enumerate(((12, 12, 10), (238, 236, 222), (0, 112, 56))):
        d.rectangle((x, y + fh * i / 3, x + fw, y + fh * (i + 1) / 3), fill=(*stripe, 255))
    d.polygon([(x, y), (x + fw / 2, y + fh / 2), (x, y + fh)], fill=(206, 17, 38, 255))
    turn = [np.pi * k / 7 - np.pi / 2 for k in range(14)]                    # the star has seven points
    d.polygon([(x + fw / 6 + np.cos(t) * fh * (0.15 if k % 2 == 0 else 0.07), y + fh / 2 + np.sin(t) * fh * (0.15 if k % 2 == 0 else 0.07)) for k, t in enumerate(turn)], fill=(255, 255, 255, 255))
    d.rectangle((x, y, x + fw, y + fh), outline=(98, 102, 78, 255), width=S)
    tx, y1, y2 = text_x * S, h * S * 0.335, h * S * 0.675
    d.text((tx, y1), first, font=font, fill=(*INK, 255), anchor="lm")
    d.text((tx, y2), second, font=font, fill=(*INK, 255), anchor="lm")
    hx, r = tx + font.getlength(first) + px(5) * S + heart * S / 2, heart * S / 4
    top = y1 - r * 0.75
    d.ellipse((hx - 2 * r, top - r, hx, top + r), fill=(226, 52, 48, 255))
    d.ellipse((hx, top - r, hx + 2 * r, top + r), fill=(226, 52, 48, 255))
    d.polygon([(hx - r * 1.87, top + r * 0.5), (hx, top - r * 0.1), (hx + r * 1.87, top + r * 0.5), (hx, top + r * 2.75)], fill=(226, 52, 48, 255))
    panel.alpha_composite(art.resize((w, h), Image.LANCZOS))
    return panel


def beta(height, version):
    """A strip of warning tape with "BETA" on it."""
    S, h = 4, height
    font = _font(round(h * 0.66) * S, "Bold SemiCondensed")
    text, tape = f"BETA {version}", round(h * 0.75)
    w = round(font.getlength(text) / S + h * 0.7) + 2 * tape
    art = Image.new("RGBA", (w * S, h * S), (*NETS["COMMAND"], 255))
    d = ImageDraw.Draw(art)
    for side in (0, w - tape):                                               # stripes at both ends
        part = Image.new("RGBA", (tape * S, h * S), (*NETS["COMMAND"], 255))
        p = ImageDraw.Draw(part)
        for x in range(-h * S, (tape + h) * S, h * S // 2):
            p.polygon([(x, h * S), (x + h * S // 4, h * S), (x + h * S // 4 + h * S // 2, 0), (x + h * S // 2, 0)], fill=(*DARK, 255))
        art.paste(part, (side * S, 0))
    d.text((w * S / 2, h * S / 2), text, font=font, fill=(*DARK, 255), anchor="mm")
    return art.resize((w, h), Image.LANCZOS)


class Motion:
    """Plays a card: static as it arrives, a live waveform, and a timer line that runs out.

    Works on ready-to-show pixels: blue, green, red, alpha, with the colours already multiplied by alpha.
    """
    def __init__(self, card):
        self.clean, self.card = _pixels(card.picture), card
        self.spent = _pixels(card.spent)
        self.rng = np.random.default_rng()
        self.settled = False

    def draw(self, out, t, left, listening=False):
        """t: seconds since it arrived. left: how much of the timer remains, from 1 to 0."""
        if t < STATIC:
            self._static(out, 1 - t / STATIC)
            return
        if not self.settled:
            out[:] = self.clean
            self.settled = True
        x0, y0, x1, y1 = self.card.belt
        edge = round((x1 - x0) * (1 - left))                     # it runs out from the left
        out[y0:y1, x0:x0 + edge] = self.spent[:, :edge]
        self._wave(out, t, 1.0 if listening else max(0.14, 1.1 - t * 0.8))

    def _static(self, out, strength):
        h, w = self.clean.shape[:2]
        band = max(2, h // 14)
        shifts = np.repeat(self.rng.normal(0, strength ** 2 * h * 0.16, h // band + 1), band)[:h].astype(int)
        columns = (np.arange(w)[None, :] - shifts[:, None])
        torn = self.clean[np.arange(h)[:, None], np.clip(columns, 0, w - 1)].astype(np.float32)
        torn[(columns < 0) | (columns >= w)] = 0
        snow = 1 + (self.rng.random((h, w, 1), np.float32) - 0.45) * strength * 1.5
        torn[..., :3] = np.minimum(torn[..., :3] * snow, torn[..., 3:])
        out[:] = torn.astype(np.uint8)

    def _wave(self, out, t, loud):
        if not self.card.wave:
            return
        x0, y0, x1, y1 = self.card.wave
        out[y0:y1, x0:x1] = self.clean[y0:y1, x0:x1]
        step = max(3, (x1 - x0) // 22)
        n = (x1 - x0) // step
        i = np.arange(n)
        voice = np.abs(np.sin(i * 0.9 + t * 11) * np.sin(i * 0.37 - t * 7)) * np.sin((i + 0.5) / n * np.pi)
        half = (y1 - y0) / 2
        for k, height in enumerate(np.maximum(1, voice * loud * half)):
            x, reach = x0 + k * step, int(round(height))
            mid = y0 + int(half)
            out[max(y0, mid - reach):min(y1, mid + reach), x:x + max(1, step // 2)] = (*self.card.color[::-1], 255)


def _pixels(picture):
    rgba = np.asarray(picture.convert("RGBA")).astype(np.uint16)
    alpha = rgba[:, :, 3:]
    return np.concatenate([rgba[:, :, 2::-1] * alpha // 255, alpha], axis=2).astype(np.uint8)
