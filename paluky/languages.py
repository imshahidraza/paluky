"""The languages Paluky understands, and the ways each one can be written.

A "mode" is one choice of spoken language plus caption script. It names the speech model Paluky suggests for it, the
settings a model is asked with, and the writing system the caption font has to cover."""

LATIN, DEVANAGARI, TELUGU = "latin", "devanagari", "telugu"

# speech -> what the person sees, and its scripts in the order they are offered
SPEECH = {
    "english":  {"label": "English",  "scripts": ["latin"]},
    "hindi":    {"label": "Hindi",    "scripts": ["native", "latin"]},
    "hinglish": {"label": "Hinglish", "scripts": ["latin", "mixed"]},
    "telugu":   {"label": "Telugu",   "scripts": ["native", "latin", "mixed"]},
}

# (speech, script) -> how it is done
MODES = {
    ("english", "latin"): {
        "label": "English", "sample": "This is how it looks",
        "model": "english", "language": "en", "writing": LATIN},
    ("hindi", "native"): {
        "label": "हिन्दी", "sample": "आप कैसे हैं",
        "model": "tara", "language": "hi", "writing": DEVANAGARI},
    ("hindi", "latin"): {
        "label": "Roman", "sample": "aap kaise hain",
        "model": "hinglish", "language": "en", "writing": LATIN},   # this model is asked for "en" and writes Roman
    ("hinglish", "latin"): {
        "label": "All Roman", "sample": "aaj ka plan kya hai",
        "model": "hinglish", "language": "en", "writing": LATIN},
    ("hinglish", "mixed"): {
        "label": "हिन्दी + English", "sample": "आज का plan क्या है",
        "model": "tara", "language": "hi", "mixed": True, "writing": DEVANAGARI},
    ("telugu", "native"): {
        "label": "తెలుగు", "sample": "ఎలా ఉన్నారు",
        "model": "telugu", "language": "te", "writing": TELUGU},
    ("telugu", "latin"): {
        "label": "Roman", "sample": "ela unnaru",
        "model": "telugu", "language": "te", "writing": LATIN, "romanize": "telugu"},
    # No one model is trusted with both yet, so two take turns, each on the stretches in its own language, and any
    # word still in the wrong letters is then repaired (letters.py).
    ("telugu", "mixed"): {
        "label": "తెలుగు + English", "sample": "ఈ రోజు new video చేద్దాం",
        "model": "telugu", "turns": {"en": "english", "te": "telugu"}, "language": "te", "mixed": True,
        "writing": TELUGU, "letters": "telugu"},
}


def mode(speech: str, script: str) -> dict:
    """The settings for a choice. ValueError if Paluky doesn't offer it."""
    try:
        return MODES[(speech, script)]
    except (KeyError, TypeError):
        raise ValueError("That language and script combination isn't available.") from None


def suggested(speech: str, script: str) -> list:
    """The models used when the person hasn't picked one of their own."""
    wanted = mode(speech, script)
    return list(wanted["turns"].values()) if "turns" in wanted else [wanted["model"]]


def catalogue() -> list:
    """For the screen: each spoken language with its caption choices."""
    return [{"key": key, "label": info["label"],
             "scripts": [{"key": s, "label": MODES[(key, s)]["label"], "sample": MODES[(key, s)]["sample"],
                          "writing": MODES[(key, s)]["writing"], "models": suggested(key, s)}
                         for s in info["scripts"]]}
            for key, info in SPEECH.items()]
