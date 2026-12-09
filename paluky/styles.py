"""Caption looks: the fonts that come with Paluky, the ready-made styles, and the checking of style settings."""
import re

from .languages import DEVANAGARI, LATIN, TELUGU

# "ass" is the font's own name, which the caption engine (libass) looks it up by. "factor" turns a text height in
# pixels into the engine's font size: (ascent + descent) / units per em, read from each font file. "wide" is the
# average width of a letter as a share of the text height, used to keep big words inside the picture. "base" is how
# far down its line box the writing line sits, and "ink" how far letters usually reach above and below that line (in
# text heights): used to stack the rows of a key line neatly.
FONTS = {
    "poppins":     {"name": "Poppins",        "ass": "Poppins ExtraBold", "file": "Poppins-ExtraBold.ttf", "factor": 1.762, "scripts": [LATIN, DEVANAGARI],
                    "wide": {LATIN: 0.61, DEVANAGARI: 0.76},
                    "base": 0.644, "ink": {LATIN: (0.74, -0.28), DEVANAGARI: (1.01, -0.34)}},
    "poppins-med": {"name": "Poppins Soft",   "ass": "Poppins SemiBold",  "file": "Poppins-SemiBold.ttf",  "factor": 1.762, "scripts": [LATIN, DEVANAGARI],
                    "wide": {LATIN: 0.58, DEVANAGARI: 0.76},
                    "base": 0.644, "ink": {LATIN: (0.74, -0.27), DEVANAGARI: (0.99, -0.31)}},
    "anton":       {"name": "Anton",          "ass": "Anton",             "file": "Anton-Regular.ttf",     "factor": 1.733, "scripts": [LATIN],
                    "wide": {LATIN: 0.46},
                    "base": 0.81, "ink": {LATIN: (0.86, -0.13)}},
    "bebas":       {"name": "Bebas Neue",     "ass": "Bebas Neue",        "file": "BebasNeue-Regular.ttf", "factor": 1.3,   "scripts": [LATIN],
                    "wide": {LATIN: 0.39},
                    "base": 0.731, "ink": {LATIN: (0.7, -0.01)}},
    "bangers":     {"name": "Bangers",        "ass": "Bangers",           "file": "Bangers-Regular.ttf",   "factor": 1.757, "scripts": [LATIN],
                    "wide": {LATIN: 0.42},
                    "base": 0.797, "ink": {LATIN: (0.74, -0.02)}},
    "mukta":       {"name": "Mukta",          "ass": "Mukta ExtraBold",   "file": "Mukta-ExtraBold.ttf",   "factor": 1.662, "scripts": [LATIN, DEVANAGARI],
                    "wide": {LATIN: 0.51, DEVANAGARI: 0.62},
                    "base": 0.68, "ink": {LATIN: (0.71, -0.27), DEVANAGARI: (0.87, -0.28)}},
    "hind":        {"name": "Hind",           "ass": "Hind Bold",         "file": "Hind-Bold.ttf",         "factor": 1.601, "scripts": [LATIN, DEVANAGARI],
                    "wide": {LATIN: 0.52, DEVANAGARI: 0.63},
                    "base": 0.659, "ink": {LATIN: (0.71, -0.2), DEVANAGARI: (0.93, -0.29)}},
    "khand":       {"name": "Khand",          "ass": "Khand Bold",        "file": "Khand-Bold.ttf",        "factor": 1.529, "scripts": [LATIN, DEVANAGARI],
                    "wide": {LATIN: 0.42, DEVANAGARI: 0.54},
                    "base": 0.687, "ink": {LATIN: (0.75, -0.15), DEVANAGARI: (0.9, -0.26)}},
    "kalam":       {"name": "Kalam",          "ass": "Kalam Bold",        "file": "Kalam-Bold.ttf",        "factor": 1.594, "scripts": [LATIN, DEVANAGARI],
                    "wide": {LATIN: 0.49, DEVANAGARI: 0.67},
                    "base": 0.667, "ink": {LATIN: (0.81, -0.26), DEVANAGARI: (0.98, -0.3)}},
    "hind-guntur": {"name": "Hind Guntur",    "ass": "Hind Guntur Bold",  "file": "HindGuntur-Bold.ttf",   "factor": 1.888, "scripts": [LATIN, TELUGU],
                    "wide": {LATIN: 0.52, TELUGU: 0.87},
                    "base": 0.591, "ink": {LATIN: (0.71, -0.2), TELUGU: (0.8, -0.3)}},
    "ramabhadra":  {"name": "Ramabhadra",     "ass": "Ramabhadra",        "file": "Ramabhadra-Regular.ttf", "factor": 1.898, "scripts": [LATIN, TELUGU],
                    "wide": {LATIN: 0.54, TELUGU: 0.65},
                    "base": 0.699, "ink": {LATIN: (0.72, -0.21), TELUGU: (0.65, -0.3)}},
    "ntr":         {"name": "NTR",            "ass": "NTR",               "file": "NTR-Regular.ttf",       "factor": 2.12,  "scripts": [LATIN, TELUGU],
                    "wide": {LATIN: 0.43, TELUGU: 0.69},
                    "base": 0.596, "ink": {LATIN: (0.59, -0.19), TELUGU: (0.75, -0.3)}},
    "timmana":     {"name": "Timmana",        "ass": "Timmana",           "file": "Timmana-Regular.ttf",   "factor": 1.629, "scripts": [LATIN, TELUGU],
                    "wide": {LATIN: 0.44, TELUGU: 0.71},
                    "base": 0.547, "ink": {LATIN: (0.68, -0.22), TELUGU: (0.68, -0.3)}},
}

DEFAULT_FONT = {LATIN: "poppins", DEVANAGARI: "poppins", TELUGU: "hind-guntur"}

ANIMATIONS = {
    "none": "Still", "highlight": "Light up each word", "box": "Box behind each word",
    "pop": "Pop in", "fill": "Fill as spoken", "word": "One word at a time",
}

# ---------- the special word on key lines ----------
# One choice of lettering gives a font for each writing system, picked by the letters the word is written in. "grow"
# evens out fonts that look small or large at the same size.
IMPACT_FONTS = {
    "tall":  {"name": "Tall",        LATIN: ("bebas", 1.1),   DEVANAGARI: ("khand", 1.08),  TELUGU: ("timmana", 1.15)},
    "heavy": {"name": "Heavy",       LATIN: ("anton", 1.0),   DEVANAGARI: ("mukta", 1.0),   TELUGU: ("ramabhadra", 1.0)},
    "hand":  {"name": "Handwritten", LATIN: ("kalam", 1.0),   DEVANAGARI: ("kalam", 1.0),   TELUGU: ("timmana", 1.05)},
    "comic": {"name": "Comic",       LATIN: ("bangers", 1.05), DEVANAGARI: ("khand", 1.08), TELUGU: ("timmana", 1.05)},
}
IMPACT_EFFECTS = {"blur": "Come into focus", "pop": "Pop in", "rise": "Rise up", "glow": "Glow",
                  "sticker": "Sticker", "type": "Letter by letter"}
IMPACT_PLACES = {"line": "In the same line", "own": "On a line of its own"}
IMPACT_OFTEN = {"rare": "Only the biggest (1 in 8)", "normal": "Main lines (1 in 5)", "often": "More often (1 in 3)"}

BASE = {
    "preset": "pop", "font": "poppins", "size": 7.0, "color": "#FFFFFF", "highlight": "#FE5C00",
    "outline_color": "#000000", "outline": 35, "shadow": 0, "background": False, "bg_color": "#000000",
    "bg_opacity": 60, "x": 50, "y": 76, "animation": "pop", "uppercase": False, "max_words": 4, "no_punct": False,
    "impact": False, "impact_font": "tall", "impact_color": "#FFD66B", "impact_size": 180, "impact_effect": "blur",
    "impact_place": "line", "impact_often": "normal", "impact_upper": False,
}

# Ready-made looks. Each one only lists what differs from BASE. "fonts" gives its choice for each writing system.
PRESETS = {
    # looks where only the main lines get a special word; the other lines stay simple
    "spotlight": {"label": "Spotlight", "fonts": {LATIN: "poppins-med", DEVANAGARI: "hind", TELUGU: "hind-guntur"},
                  "set": {"animation": "none", "size": 6.2, "outline": 14, "shadow": 35, "y": 72, "impact": True,
                          "impact_font": "tall", "impact_color": "#FFD66B", "impact_size": 200,
                          "impact_effect": "blur", "impact_upper": True}},
    "moment":    {"label": "Big Moment", "fonts": {LATIN: "poppins-med", DEVANAGARI: "hind", TELUGU: "hind-guntur"},
                  "set": {"animation": "none", "size": 5.6, "outline": 16, "shadow": 35, "y": 70, "impact": True,
                          "impact_font": "heavy", "impact_color": "#FE5C00", "impact_size": 250,
                          "impact_effect": "rise", "impact_place": "own", "impact_upper": True}},
    "sticker":   {"label": "Sticker", "fonts": {LATIN: "poppins", DEVANAGARI: "poppins", TELUGU: "hind-guntur"},
                  "set": {"animation": "none", "size": 6.2, "outline": 22, "shadow": 20, "y": 72, "impact": True,
                          "impact_font": "hand", "impact_color": "#FFE11A", "impact_size": 150,
                          "impact_effect": "sticker"}},
    "neon":      {"label": "Neon", "fonts": {LATIN: "poppins-med", DEVANAGARI: "hind", TELUGU: "hind-guntur"},
                  "set": {"animation": "none", "size": 6.0, "outline": 14, "shadow": 30, "y": 72, "impact": True,
                          "impact_font": "comic", "impact_color": "#33E1FF", "impact_size": 200,
                          "impact_effect": "glow", "impact_place": "own", "impact_upper": True}},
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


DEFAULT_PRESET = "spotlight"


def preset(name: str, writing: str) -> dict:
    name = name if name in PRESETS else DEFAULT_PRESET
    p = PRESETS[name]
    return {**BASE, **p["set"], "preset": name, "font": p["fonts"][writing]}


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
    number("impact_size", 100, 320)
    for key, allowed in (("impact_font", IMPACT_FONTS), ("impact_effect", IMPACT_EFFECTS),
                         ("impact_place", IMPACT_PLACES), ("impact_often", IMPACT_OFTEN)):
        value = style.get(key)
        if isinstance(value, str) and value in allowed:
            out[key] = value
    for key in ("color", "highlight", "outline_color", "bg_color", "impact_color"):
        value = style.get(key)
        if isinstance(value, str) and _COLOUR.fullmatch(value):
            out[key] = value.upper()
    for key in ("background", "uppercase", "no_punct", "impact", "impact_upper"):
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
        "impact": {
            "fonts": [{"key": k, "name": f["name"], "faces": {w: f[w][0] for w in DEFAULT_FONT}}
                      for k, f in IMPACT_FONTS.items()],
            "effects": [{"key": k, "label": v} for k, v in IMPACT_EFFECTS.items()],
            "places": [{"key": k, "label": v} for k, v in IMPACT_PLACES.items()],
            "often": [{"key": k, "label": v} for k, v in IMPACT_OFTEN.items()],
        },
    }
