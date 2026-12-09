"""Writes captions as files: ASS (the styled form, used both for the on-screen preview and for burning into the
video, so the two always match), and plain SRT and VTT."""
import math
import re
import unicodedata

from .languages import DEVANAGARI, LATIN, TELUGU
from .styles import BASE, FONTS, IMPACT_FONTS


def _clock(seconds: float) -> str:
    cs = max(0, int(round(seconds * 100)))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _colour(hex_colour: str, opacity: int = 100) -> str:
    """#RRGGBB to the engine's &HAABBGGRR, where AA is how see-through it is."""
    r, g, b = hex_colour[1:3], hex_colour[3:5], hex_colour[5:7]
    alpha = round(255 * (100 - opacity) / 100)
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _tag_colour(hex_colour: str) -> str:
    return f"&H{hex_colour[5:7]}{hex_colour[3:5]}{hex_colour[1:3]}&".upper()


def safe(text: str) -> str:
    """A word can't be allowed to carry caption commands: braces start them and a backslash writes them."""
    text = text.replace("{", "(").replace("}", ")").replace("\\", "/")
    return " ".join(text.split())


def _word_text(word: dict, style: dict) -> str:
    text = safe(word["w"])
    return text.upper() if style["uppercase"] else text


# ---------- captions without punctuation ----------
# The marks that are hidden (web/js/words.js has the same list). %, ₹, $, #, @ and & are never touched.
MARKS = ",.?!;:\"'`´‘’‚‛“”„‟«»‹›()[]{}…।॥|‐‑‒–—―-•·¿¡؟،‼⁇⁈⁉"
JOINS = "'’.-‐‑"             # one of these inside a word stays: don't, e-mail, 3.5, google.com
IN_NUMBERS = ",:–"           # these stay only between digits: 10,000  10:30  5–10
_RUN = re.compile("[" + re.escape(MARKS) + "]+")


def _holds(ch: str) -> bool:
    """Is this something a joining mark can hold on to: a letter, a digit, or a sign such as % or ₹?"""
    return bool(ch) and (unicodedata.category(ch)[0] in "LMNS" or ch == "%")


def without_marks(text: str) -> str:
    """A word as it is shown with punctuation removed. May come out empty."""
    text = re.sub(r"(?<=\d)/-(?=\W*$)", "", text)                 # prices written like 500/-

    def instead(found):
        run = found.group()
        before = text[found.start() - 1:found.start()]
        after = text[found.end():found.end() + 1]
        if _holds(before) and _holds(after):
            if len(run) == 1 and (run in JOINS or (run in IN_NUMBERS and before.isdigit() and after.isdigit())):
                return run
            return " "                                           # "wait...what" is two words
        if after.isdigit() and run[-1] in ".-":                  # .5 and -5 keep their meaning
            return run[-1]
        return ""

    return " ".join(_RUN.sub(instead, text).split())


def tidy(captions: list) -> list:
    """The captions with punctuation removed. Words whose marks the person typed on purpose are left as written."""
    out = []
    for c in captions:
        words = []
        for w in c["words"]:
            text = w["w"] if w.get("typed") else without_marks(w["w"])
            if text:
                words.append({**w, "w": text})
        if words:
            out.append({**c, "words": words})
    return out


def _steps(caption: dict):
    """The moments within a caption: (word number, from, to). One word is current at any moment."""
    words = caption["words"]
    start, end = caption["s"], caption["e"]
    marks = [start]
    for w in words[1:]:
        marks.append(min(end, max(marks[-1], w["s"])))
    marks.append(end)
    for i in range(len(words)):
        if marks[i + 1] - marks[i] >= 0.005:
            yield i, marks[i], marks[i + 1]


def _pop(ms: int = 130, small: int = 82) -> str:
    return rf"\fscx{small}\fscy{small}\t(0,{ms},\fscx106\fscy106)\t({ms},{ms + 60},\fscx100\fscy100)"


# ---------- the special word on a key line ----------
def script_of(text: str) -> str:
    """The writing system a word needs. A word with any Indian letters gets that script's font, which has Latin too."""
    for ch in text:
        if "\u0c00" <= ch <= "\u0c7f":
            return TELUGU
        if "\u0900" <= ch <= "\u097f":
            return DEVANAGARI
    return LATIN


def _count(text: str) -> int:
    """Letters that take up width: marks that sit above or below a letter don't."""
    return sum(1 for ch in text if unicodedata.category(ch) not in ("Mn", "Cf"))


def key_word(caption: dict):
    return next((i for i, w in enumerate(caption["words"]) if w.get("key")), None)


def _on(colour: str) -> str:
    """Black or white, whichever reads better on this colour."""
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return "#000000" if 0.299 * r + 0.587 * g + 0.114 * b > 120 else "#FFFFFF"


def _lighter(colour: str, share: float = 0.65) -> str:
    parts = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{round(v + (255 - v) * share):02X}" for v in parts)


SHOWN = r"\1a&H00&\3a&H00&\4a&H8C&"          # fill and outline solid, shadow part see-through
CLEAR = r"\alpha&HFF&"
LONGEST_WAIT = 0.45      # seconds: the special word never leaves a hole in its line for longer than this


def _arrives(caption: dict, k: int) -> float:
    """When the special word comes in: as it is spoken, but soon after the line appears at the latest."""
    spoken = caption["words"][k]["s"] - 0.04
    return max(caption["s"], min(spoken, caption["s"] + LONGEST_WAIT, caption["e"] - 0.25))


class _Hero:
    """Sizes and settings for one special word."""

    def __init__(self, word: dict, style: dict, em: float, width: int):
        text = safe(word["w"])
        if not word.get("typed"):
            text = text.rstrip(",.;:।॥") or text               # a big word looks better without its comma or stop
        script = script_of(text)
        key, grow = IMPACT_FONTS[style["impact_font"]][script]
        self.font = FONTS[key]
        self.text = text.upper() if style["impact_upper"] and script == LATIN else text
        self.script = script
        self.em = em * style["impact_size"] / 100 * grow
        per_letter = self.font["wide"].get(script, 0.6) * (1.12 if style["impact_upper"] and script == LATIN else 1.0)
        room = width * 0.86
        if _count(self.text) * per_letter * self.em > room:           # a long word is made to fit
            self.em = room / (_count(self.text) * per_letter)
        self.width = _count(self.text) * per_letter * self.em
        self.size = max(2, round(self.em * self.font["factor"]))
        self.colour = style["impact_color"]
        self.sticker = style["impact_effect"] == "sticker"
        if self.sticker:                        # a thick edge in the chosen colour, following the letters
            thick = 0.15 if script == LATIN else 0.11        # Indian letters have finer gaps to keep open
            self.outline, self.shadow = round(self.em * thick, 1), round(self.em * 0.05, 1)
        else:
            self.outline = round(self.em * style["outline"] / 100 * 0.12, 1)
            self.shadow = round(self.em * style["shadow"] / 100 * 0.09, 1)

    def face(self, colour: str) -> str:
        edge = rf"\3c{_tag_colour(self.colour)}" if self.sticker else ""
        return (rf"\fn{self.font['ass']}\fs{self.size}\1c{_tag_colour(colour)}\2c{_tag_colour(colour)}{edge}"
                rf"\bord{self.outline}\shad{self.shadow}")


def _arrive(hero: _Hero, effect: str, at: int, own: bool) -> str:
    """How the word comes in, `at` milliseconds into its event. Only things that don't move the words beside it are
    changed when it shares a line."""
    if effect in ("pop", "sticker"):
        small = r"\fscx45\fscy45" if own else r"\fscy45"
        big = r"\fscx114\fscy114" if own else r"\fscy118"
        rest = r"\fscx100\fscy100" if own else r"\fscy100"
        return (rf"{CLEAR}{small}\t({at},{at + 140},{big}{SHOWN})\t({at + 140},{at + 240},{rest})")
    if effect == "rise":
        if own:                                                   # the movement is set on the event itself
            return rf"{CLEAR}\t({at},{at + 150},{SHOWN})"
        return rf"{CLEAR}\fscy5\t({at},{at + 240},0.6,\fscy100{SHOWN})"
    if effect == "glow":
        return rf"{CLEAR}\blur6\t({at},{at + 200},\blur0.6{SHOWN})"
    # "blur": out of focus to sharp (the outline is grown back as it sharpens, so the letters themselves blur)
    return (rf"{CLEAR}\bord0\shad0\blur{max(6, round(hero.em * 0.12))}"
            rf"\t({at},{at + 300},\blur0.6\bord{hero.outline}\shad{hero.shadow}{SHOWN})")


def _word_tags(hero: _Hero, effect: str, at: int, own: bool, colour: str) -> str:
    """The special word with everything needed to draw it."""
    face = hero.face(colour)
    if effect == "type":
        if hero.script != LATIN:             # splitting Indian letters apart would break how they join
            return "{" + face + _arrive(hero, "blur", at, own) + "}" + hero.text
        step = min(55, 440 // max(1, len(hero.text)))
        return "{" + face + "}" + "".join(
            rf"{{{CLEAR}\t({at + n * step},{at + n * step + 90},{SHOWN})}}{ch}" for n, ch in enumerate(hero.text))
    return "{" + face + _arrive(hero, effect, at, own) + "}" + hero.text


def _halo(hero: _Hero, at: int) -> str:
    """The light around a glowing word: a wide soft outline that swells as the word arrives, then settles."""
    wide, soft = round(hero.em * 0.11, 1), round(hero.em * 0.13, 1)
    return ("{" + hero.face(hero.colour) + rf"{CLEAR}\3c{_tag_colour(hero.colour)}\shad0\bord0\blur{soft}"
            rf"\t({at},{at + 220},\3a&H30&\bord{round(wide * 1.5, 1)})\t({at + 220},{at + 650},\3a&H60&\bord{wide})}}"
            + hero.text)


def _fill_colour(style: dict) -> str:
    if style["impact_effect"] == "sticker":
        return _on(style["impact_color"])
    if style["impact_effect"] == "glow":
        return _lighter(style["impact_color"])
    return style["impact_color"]


def _in_line(caption: dict, words: list, k: int, style: dict, hero: _Hero, event) -> None:
    """The special word among the others, in its own lettering. Everything is one block of text, so the engine sets
    the spacing and nothing jumps when the word appears."""
    start, end = caption["s"], caption["e"]
    effect = style["impact_effect"]
    at = int(round(max(0.0, _arrives(caption, k) - start) * 1000))
    back = r"{\rText}"

    # a sticker's thick edge needs room on both sides: one more space each (kept by the engine inside a line)
    room = " " if hero.sticker else ""

    def whole(middle, others=""):
        return " ".join((room + middle + room if i == k else others + w + (back if others else ""))
                        for i, w in enumerate(words))

    if style["background"]:
        unseen = r"{\1a&HFF&\3a&H00&\4a&HFF&}"
        shape = rf"{{\fn{hero.font['ass']}\fs{hero.size}}}{hero.text}{{\rStrip}}"
        event(0, start, end, "Strip", unseen + " ".join(room + shape + room if i == k else w
                                                      for i, w in enumerate(words)))
    if effect == "glow":
        event(1, start, end, "Text", whole(_halo(hero, at) + back, rf"{{{CLEAR}}}"))
    event(2, start, end, "Text", whole(_word_tags(hero, effect, at, False, _fill_colour(style)) + back))


def _own_line(caption: dict, words: list, k: int, style: dict, hero: _Hero, frame: tuple, base_size: int,
              base_em: float, event) -> None:
    """The special word large on a line of its own, the rest of the sentence small above and below it."""
    width, height, x, y = frame
    start, end = caption["s"], caption["e"]
    effect = style["impact_effect"]
    base_font = FONTS[style["font"]]

    def reach(font, text, em):
        """(how far letters reach above the writing line, below it) in pixels."""
        script = script_of(text)
        up, down = font["ink"].get(script, font["ink"][LATIN])
        if script == LATIN and text == text.upper():
            down = 0.0
        return up * em, -down * em

    def place(centre_of_ink, font, size, text, em, rows=1):
        """Where to anchor a block (the middle of its line boxes) so that its letters are centred where wanted."""
        up, down = reach(font, text, em)
        middle_of_ink_from_anchor = (font["base"] - 0.5) * size - (up - down) / 2
        return round(centre_of_ink - middle_of_ink_from_anchor)

    parts = []                                             # (what, text, font, size, em, rows, ink height)
    before, after = " ".join(words[:k]), " ".join(words[k + 1:])
    for what, text in (("before", before), ("hero", hero.text), ("after", after)):
        if what == "hero":
            up, down = reach(hero.font, hero.text, hero.em)
            parts.append((what, hero.text, hero.font, hero.size, hero.em, 1, up + down))
        elif text:
            per_letter = base_font["wide"].get(script_of(text), 0.6)
            rows = max(1, math.ceil(_count(text) * per_letter * base_em / (width * 0.86)))
            up, down = reach(base_font, text, base_em)
            parts.append((what, text, base_font, base_size, base_em, rows, up + down + (rows - 1) * base_size))
    gap = base_em * 0.34 + (hero.outline if hero.sticker else 0)
    total = sum(p[6] for p in parts) + gap * (len(parts) - 1)
    top = min(max(y - total / 2, height * 0.02), max(height * 0.02, height * 0.98 - total))

    begin = max(start, min(_arrives(caption, k), end - 0.25))
    for what, text, font, size, em, _rows, ink in parts:
        centre = place(top + ink / 2, font, size, text, em)
        if what != "hero":
            event(2, start, end, "Text", text, place=(x, centre))
        else:
            where, move, clip = (x, centre), None, ""
            if effect == "rise":                           # up from behind an unseen edge just under the word
                move = (x, round(centre + ink * 1.1), x, centre, 0, 260)
                clip = rf"\clip(0,0,{width},{round(top + ink + gap * 0.6)})"
            if effect == "glow":
                event(1, begin, end, "Text", _halo(hero, 0), "", where)
            event(2, begin, end, "Text", _word_tags(hero, effect, 0, True, _fill_colour(style)), clip, where, move)
        top += ink + gap


def ass(captions: list, style: dict, width: int, height: int) -> str:
    width, height = max(2, int(width)), max(2, int(height))
    style = {**BASE, **style}                              # videos saved by an older version lack newer settings
    if style["no_punct"]:
        captions = tidy(captions)
    font = FONTS[style["font"]]
    em = min(width, height) * style["size"] / 100          # text height in video pixels
    size = round(em * font["factor"])
    outline = round(em * style["outline"] / 100 * 0.22, 1)
    shadow = round(em * style["shadow"] / 100 * 0.16, 1)
    margin = round(width * 0.06)
    x, y = round(width * style["x"] / 100), round(height * style["y"] / 100)
    animation = style["animation"]

    base = _colour(style["color"])
    high = _colour(style["highlight"])
    edge = _colour(style["outline_color"])
    dim = _colour("#000000", 45)
    fill = animation == "fill"
    primary, secondary = (high, base) if fill else (base, high)

    def line(name, primary_, secondary_, edge_, back, border, out_, shade):
        return (f"Style: {name},{font['ass']},{size},{primary_},{secondary_},{edge_},{back},0,0,0,0,100,100,0,0,"
                f"{border},{out_},{shade},5,{margin},{margin},0,1")

    styles = [line("Text", primary, secondary, edge, dim, 1, outline, shadow)]
    if style["background"]:
        box = _colour(style["bg_color"], style["bg_opacity"])
        styles.append(line("Strip", base, base, box, box, 3, round(em * 0.22, 1), 0))
    if animation == "box":
        mark = _colour(style["highlight"])
        styles.append(line("Mark", base, base, mark, mark, 3, round(em * 0.11, 1), 0))

    events = []

    def event(layer, start, end, name, text, extra="", place=None, move=None):
        if end - start >= 0.005:
            at = r"\move({},{},{},{},{},{})".format(*move) if move else r"\pos({},{})".format(*(place or (x, y)))
            events.append(f"Dialogue: {layer},{_clock(start)},{_clock(end)},{name},,0,0,0,,"
                          rf"{{\an5{at}{extra}}}{text}")

    clear = r"{\1a&HFF&\2a&HFF&\4a&HFF&}"
    for c in captions:
        words = [_word_text(w, style) for w in c["words"]]
        plain = " ".join(words)
        if not plain:
            continue
        k = key_word(c) if style["impact"] else None
        if k is not None and animation != "word":            # a key line: simple words, one of them special
            hero = _Hero(c["words"][k], style, em, width)
            if style["impact_place"] == "own":
                _own_line(c, words, k, style, hero, (width, height, x, y), size, em, event)
            else:
                _in_line(c, words, k, style, hero, event)
            continue
        if style["background"] and animation != "word":
            event(0, c["s"], c["e"], "Strip", clear + plain)

        if animation == "none":
            event(2, c["s"], c["e"], "Text", plain)
        elif animation == "fill":
            parts, at = [], c["s"]
            for i, w in enumerate(c["words"]):
                begin = max(at, w["s"])
                finish = max(begin, min(w["e"], c["e"]))
                if begin - at >= 0.01:
                    parts.append(rf"{{\k{round((begin - at) * 100)}}}")
                parts.append(rf"{{\kf{max(1, round((finish - begin) * 100))}}}{words[i]}" + (" " if i + 1 < len(words) else ""))
                at = finish
            event(2, c["s"], c["e"], "Text", "".join(parts))
        elif animation == "word":
            for i, start, end in _steps(c):
                if i == k:                                   # the special word, alone and special
                    hero = _Hero(c["words"][k], style, em, width)
                    effect = style["impact_effect"]
                    if effect == "glow":
                        event(1, start, end, "Text", _halo(hero, 0))
                    event(2, start, end, "Text", _word_tags(hero, effect, 0, True, _fill_colour(style)))
                    continue
                colour = rf"\c{_tag_colour(style['highlight'])}"
                if style["background"]:
                    event(0, start, end, "Strip", clear + words[i], _pop(90, 75))
                event(2, start, end, "Text", words[i], _pop(90, 75) + colour)
        else:                                              # highlight, pop, box: the whole caption, one word lit
            first = True
            for i, start, end in _steps(c):
                if animation == "box":
                    hidden = r"{\1a&HFF&\3a&HFF&\4a&HFF&}"
                    shown = r"{\1a&HFF&\3a&H00&\4a&HFF&}"
                    marked = " ".join((shown if j == i else hidden) + w for j, w in enumerate(words))
                    event(1, start, end, "Mark", marked)
                    text = plain
                else:
                    lit = rf"{{\c{_tag_colour(style['highlight'])}}}"
                    back = rf"{{\c{_tag_colour(style['color'])}}}"
                    text = " ".join(lit + w + back if j == i else w for j, w in enumerate(words))
                event(2, start, end, "Text", text, _pop() if animation == "pop" and first else "")
                first = False

    head = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}", "WrapStyle: 0",
        "ScaledBorderAndShadow: yes", "YCbCr Matrix: None", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        *styles, "",
        "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    return "\n".join(head + events) + "\n"


def _stamp(seconds: float, mark: str) -> str:
    ms = max(0, int(round(seconds * 1000)))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{mark}{ms % 1000:03d}"


def _plain_line(caption: dict) -> str:
    return " ".join(" ".join(w["w"].split()) for w in caption["words"]).strip()


def srt(captions: list, no_punct: bool = False) -> str:
    blocks = []
    for c in tidy(captions) if no_punct else captions:
        text = _plain_line(c)
        if text:
            blocks.append(f"{len(blocks) + 1}\n{_stamp(c['s'], ',')} --> {_stamp(c['e'], ',')}\n{text}\n")
    return "\n".join(blocks)


def vtt(captions: list, no_punct: bool = False) -> str:
    blocks = ["WEBVTT\n"]
    for c in tidy(captions) if no_punct else captions:
        text = _plain_line(c).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        if text:
            blocks.append(f"{_stamp(c['s'], '.')} --> {_stamp(c['e'], '.')}\n{text}\n")
    return "\n".join(blocks)
