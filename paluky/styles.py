"""Caption looks: the fonts that come with Paluky, the ready-made styles, and the checking of style settings."""
import re

from .languages import DEVANAGARI, LATIN, TELUGU

# "ass" is the font's own name, which the caption engine (libass) looks it up by. "factor" turns a text height in
# pixels into the engine's font size: (ascent + descent) / units per em, read from each font file.
FONTS = {
    "poppins":     {"name": "Poppins",        "ass": "Poppins ExtraBold", "file": "Poppins-ExtraBold.ttf", "factor": 1.762, "scripts": [LATIN, DEVANAGARI]},
    "poppins-med": {"name": "Poppins Soft",   "ass": "Poppins SemiBold",  "file": "Poppins-SemiBold.ttf",  "factor": 1.762, "scripts": [LATIN, DEVANAGARI]},
    "anton":       {"name": "Anton",          "ass": "Anton",             "file": "Anton-Regular.ttf",     "factor": 1.733, "scripts": [LATIN]},
    "bebas":       {"name": "Bebas Neue",     "ass": "Bebas Neue",        "file": "BebasNeue-Regular.ttf", "factor": 1.3,   "scripts": [LATIN]},
    "bangers":     {"name": "Bangers",        "ass": "Bangers",           "file": "Bangers-Regular.ttf",   "factor": 1.757, "scripts": [LATIN]},
    "mukta":       {"name": "Mukta",          "ass": "Mukta ExtraBold",   "file": "Mukta-ExtraBold.ttf",   "factor": 1.662, "scripts": [LATIN, DEVANAGARI]},
    "hind":        {"name": "Hind",           "ass": "Hind Bold",         "file": "Hind-Bold.ttf",         "factor": 1.601, "scripts": [LATIN, DEVANAGARI]},
    "khand":       {"name": "Khand",          "ass": "Khand Bold",        "file": "Khand-Bold.ttf",        "factor": 1.529, "scripts": [LATIN, DEVANAGARI]},
    "kalam":       {"name": "Kalam",          "ass": "Kalam Bold",        "file": "Kalam-Bold.ttf",        "factor": 1.594, "scripts": [LATIN, DEVANAGARI]},
    "hind-guntur": {"name": "Hind Guntur",    "ass": "Hind Guntur Bold",  "file": "HindGuntur-Bold.ttf",   "factor": 1.888, "scripts": [LATIN, TELUGU]},
    "ramabhadra":  {"name": "Ramabhadra",     "ass": "Ramabhadra",        "file": "Ramabhadra-Regular.ttf", "factor": 1.898, "scripts": [LATIN, TELUGU]},
    "ntr":         {"name": "NTR",            "ass": "NTR",               "file": "NTR-Regular.ttf",       "factor": 2.12,  "scripts": [LATIN, TELUGU]},
    "timmana":     {"name": "Timmana",        "ass": "Timmana",           "file": "Timmana-Regular.ttf",   "factor": 1.629, "scripts": [LATIN, TELUGU]},
}

DEFAULT_FONT = {LATIN: "poppins", DEVANAGARI: "poppins", TELUGU: "hind-guntur"}

ANIMATIONS = {
    "none": "Still", "highlight": "Light up each word", "box": "Box behind each word",
    "pop": "Pop in", "fill": "Fill as spoken", "word": "One word at a time",
}

BASE = {
    "preset": "pop", "font": "poppins", "size": 7.0, "color": "#FFFFFF", "highlight": "#FE5C00",
    "outline_color": "#000000", "outline": 35, "shadow": 0, "background": False, "bg_color": "#000000",
    "bg_opacity": 60, "x": 50, "y": 76, "animation": "pop", "uppercase": False, "max_words": 4,
}

# Ready-made looks. Each one only lists what differs from BASE. "fonts" gives its choice for each writing system.
PRESETS = {
    "pop":     {"label": "Orange Pop",  "fonts": {LATIN: "poppins", DEVANAGARI: "poppins", TELUGU: "hind-guntur"},
                "set": {}},
    "loud":    {"label": "Loud Yellow", "fonts": {LATIN: "anton", DEVANAGARI: "mukta", TELUGU: "ramabhadra"},
                "set": {"highlight": "#FFE11A", "uppercase": True, "size": 8.5, "outline": 45, "shadow": 25,
                        "animation": "highlight", "max_words": 3}},
    "boxed":   {"label": "Word Box",    "fonts": {LATIN: "poppins", DEVANAGARI: "poppins", TELUGU: "hind-guntur"},
                "set": {"highlight": "#FE5C00", "outline": 20, "animation": "box"}},
    "clean":   {"label": "Clean Strip", "fonts": {LATIN: "poppins-med", DEVANAGARI: "hind", TELUGU: "hind-guntur"},
                "set": {"animation": "none", "background": True, "bg_opacity": 70, "outline": 0, "size": 5.5,
                        "y": 85, "max_words": 7}},
    "karaoke": {"label": "Karaoke",     "fonts": {LATIN: "poppins", DEVANAGARI: "khand", TELUGU: "ramabhadra"},
                "set": {"animation": "fill", "highlight": "#33E1FF", "outline": 40, "max_words": 5}},
    "single":  {"label": "One Word",    "fonts": {LATIN: "bangers", DEVANAGARI: "khand", TELUGU: "timmana"},
                "set": {"animation": "word", "size": 11.0, "highlight": "#FFFFFF", "outline": 45, "shadow": 30,
                        "y": 62, "max_words": 3}},
    "plain":   {"label": "Quiet",       "fonts": {LATIN: "poppins-med", DEVANAGARI: "hind", TELUGU: "hind-guntur"},
                "set": {"animation": "none", "outline": 12, "shadow": 18, "size": 5.0, "y": 88, "max_words": 8}},
}

_COLOUR = re.compile(r"#[0-9A-Fa-f]{6}")


def preset(name: str, writing: str) -> dict:
    p = PRESETS.get(name) or PRESETS["pop"]
    return {**BASE, **p["set"], "preset": name if name in PRESETS else "pop", "font": p["fonts"][writing]}


def check(style, writing: str) -> dict:
    """A complete, safe style from whatever the screen sent. Unknown settings are dropped, odd values are replaced,
    and a font that can't draw this writing system is swapped for one that can."""
    style = style if isinstance(style, dict) else {}
    out = dict(BASE)

    def number(key, low, high, whole=True):
        try:
            n = float(style.get(key, out[key]))
        except (TypeError, ValueError):
            return
        if n == n and abs(n) != float("inf"):
            n = min(high, max(low, n))
            out[key] = int(round(n)) if whole else round(n, 2)

    number("size", 2.5, 18, whole=False)
    number("outline", 0, 100)
    number("shadow", 0, 100)
    number("bg_opacity", 0, 100)
    number("x", 5, 95)
    number("y", 4, 96)
    number("max_words", 1, 12)
    for key in ("color", "highlight", "outline_color", "bg_color"):
        value = style.get(key)
        if isinstance(value, str) and _COLOUR.fullmatch(value):
            out[key] = value.upper()
    for key in ("background", "uppercase"):
        if isinstance(style.get(key), bool):
            out[key] = style[key]
    if style.get("animation") in ANIMATIONS:
        out["animation"] = style["animation"]
    name = style.get("preset")
    out["preset"] = name if name in PRESETS or name == "custom" else "custom"
    font = style.get("font")
    if font in FONTS and writing in FONTS[font]["scripts"]:
        out["font"] = font
    else:
        out["font"] = DEFAULT_FONT[writing]
    return out


def catalogue() -> dict:
    return {
        "fonts": [{"key": k, **{n: f[n] for n in ("name", "ass", "file", "scripts")}} for k, f in FONTS.items()],
        "animations": [{"key": k, "label": v} for k, v in ANIMATIONS.items()],
        "presets": [{"key": k, "label": p["label"], "styles": {w: preset(k, w) for w in DEFAULT_FONT}}
                    for k, p in PRESETS.items()],
    }
