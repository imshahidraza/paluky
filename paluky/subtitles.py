"""Writes captions as files: ASS (the styled form, used both for the on-screen preview and for burning into the
video, so the two always match), and plain SRT and VTT."""
from .styles import FONTS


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


def ass(captions: list, style: dict, width: int, height: int) -> str:
    width, height = max(2, int(width)), max(2, int(height))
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

    def event(layer, start, end, name, text, extra=""):
        if end - start >= 0.005:
            events.append(f"Dialogue: {layer},{_clock(start)},{_clock(end)},{name},,0,0,0,,"
                          rf"{{\an5\pos({x},{y}){extra}}}{text}")

    clear = r"{\1a&HFF&\2a&HFF&\4a&HFF&}"
    for c in captions:
        words = [_word_text(w, style) for w in c["words"]]
        plain = " ".join(words)
        if not plain:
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


def srt(captions: list) -> str:
    blocks = []
    for c in captions:
        text = _plain_line(c)
        if text:
            blocks.append(f"{len(blocks) + 1}\n{_stamp(c['s'], ',')} --> {_stamp(c['e'], ',')}\n{text}\n")
    return "\n".join(blocks)


def vtt(captions: list) -> str:
    blocks = ["WEBVTT\n"]
    for c in captions:
        text = _plain_line(c).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        if text:
            blocks.append(f"{_stamp(c['s'], '.')} --> {_stamp(c['e'], '.')}\n{text}\n")
    return "\n".join(blocks)
