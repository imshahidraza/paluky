"""Turns a long list of timed words into captions short enough to read, and checks captions edited on screen.

A word:    {"w": text, "s": start second, "e": end second, "key": true on the special word of a key line, and
           "typed": true on a word whose punctuation the person typed while "Remove punctuation" was on}
A caption: {"id": str, "s": start, "e": end, "words": [word, ...]}   (at most one key word in it)
"""
import math
import uuid

SENTENCE_END = (".", "?", "!", "।", "॥", "…")
PAUSE = 0.65          # a silence this long starts a new caption
LONGEST = 6.0         # seconds one caption may stay up
MIN_SHOW = 0.5
BRIDGE = 0.35         # gaps shorter than this are closed, so captions don't flicker

MAX_CAPTIONS = 20000
MAX_WORDS = 60        # in one caption
MAX_LETTERS = 80      # in one word


def new_id() -> str:
    return uuid.uuid4().hex[:10]


def clean_words(words: list) -> list:
    """In time order, no empty words, every word long enough to be seen and not running into the next."""
    out = []
    for w in words:
        text = " ".join(str(w.get("w", "")).split())[:MAX_LETTERS]
        if not text:
            continue
        start = max(0.0, float(w.get("s", 0)))
        word = {"w": text, "s": start, "e": max(start, float(w.get("e", start)))}
        for mark in ("key", "typed"):
            if w.get(mark):
                word[mark] = True
        out.append(word)
    out.sort(key=lambda w: w["s"])
    for i, w in enumerate(out):
        following = out[i + 1]["s"] if i + 1 < len(out) else math.inf
        w["e"] = max(w["s"] + 0.05, min(max(w["e"], w["s"] + 0.08), max(following, w["s"] + 0.05)))
        w["s"], w["e"] = round(w["s"], 2), round(w["e"], 2)
    return out


def one_key(words: list) -> list:
    """Only the first special word of a line stays special."""
    seen = False
    for w in words:
        if w.get("key"):
            if seen:
                del w["key"]
            seen = True
    return words


def _caption(words: list) -> dict:
    return {"id": new_id(), "s": words[0]["s"], "e": words[-1]["e"], "words": one_key(words)}


def split(words: list, max_words: int = 4, max_letters: int = 32) -> list:
    """Group words into captions by length, pauses and sentence ends."""
    words = clean_words(words)
    groups, now, letters = [], [], 0
    for w in words:
        if now:
            before = now[-1]
            if (len(now) >= max_words or letters + 1 + len(w["w"]) > max_letters or w["s"] - before["e"] >= PAUSE
                    or before["w"].endswith(SENTENCE_END) or w["e"] - now[0]["s"] > LONGEST):
                groups.append(now)
                now, letters = [], 0
        now.append(w)
        letters += len(w["w"]) + (1 if letters else 0)
    if now:
        groups.append(now)
    _share_leftovers(groups, max_words)
    return settle([_caption(g) for g in groups])


def _share_leftovers(groups: list, max_words: int) -> None:
    """A word left on its own only because the caption before it was full takes a neighbour with it."""
    for before, alone in zip(groups, groups[1:]):
        if (max_words > 1 and len(alone) == 1 and len(before) >= 3 and not before[-1]["w"].endswith(SENTENCE_END)
                and alone[0]["s"] - before[-1]["e"] < PAUSE and alone[0]["e"] - before[-1]["s"] <= LONGEST):
            alone.insert(0, before.pop())


def settle(captions: list) -> list:
    """Captions stay readable: very short ones are held a little, small gaps are closed, none overlap."""
    for i, c in enumerate(captions):
        following = captions[i + 1]["s"] if i + 1 < len(captions) else math.inf
        end = max(c["e"], c["s"] + MIN_SHOW)
        if following - end < BRIDGE:
            end = following
        c["e"] = round(max(c["s"] + 0.05, min(end, following)), 2)
    return captions


def flatten(captions: list) -> list:
    return [dict(w) for c in captions for w in c["words"]]


def _number(value, low: float, high: float) -> float:
    try:
        n = float(value)
    except (TypeError, ValueError):
        raise ValueError("A caption time isn't a number.") from None
    if not math.isfinite(n):
        raise ValueError("A caption time isn't a number.")
    return round(min(high, max(low, n)), 2)


def check(captions, duration: float) -> list:
    """Captions that came from the screen: shape, sizes and times are checked, and they are put in time order."""
    if not isinstance(captions, list) or len(captions) > MAX_CAPTIONS:
        raise ValueError("The captions aren't in a usable form.")
    top = max(float(duration or 0), 0.1) + 1.0
    out, seen = [], set()
    for c in captions:
        if not isinstance(c, dict) or not isinstance(c.get("words"), list) or len(c["words"]) > MAX_WORDS:
            raise ValueError("A caption isn't in a usable form.")
        words = []
        for w in c["words"]:
            if not isinstance(w, dict) or not isinstance(w.get("w"), str):
                raise ValueError("A word isn't in a usable form.")
            text = " ".join(w["w"].split())[:MAX_LETTERS]
            if text:
                s = _number(w.get("s"), 0, top)
                word = {"w": text, "s": s, "e": _number(w.get("e"), s, top)}
                for mark in ("key", "typed"):
                    if w.get(mark) is True:
                        word[mark] = True
                words.append(word)
        if not words:
            continue                                  # every word removed: the caption goes too
        s = _number(c.get("s"), 0, top)
        e = _number(c.get("e"), s + 0.05, top + 0.05)
        cid = str(c.get("id", ""))[:20]
        if not cid.isalnum() or cid in seen:
            cid = new_id()
        seen.add(cid)
        out.append({"id": cid, "s": s, "e": e, "words": one_key(words)})
    out.sort(key=lambda c: c["s"])
    for a, b in zip(out, out[1:]):
        if a["e"] > b["s"]:
            a["e"] = round(max(a["s"] + 0.01, b["s"]), 2)
    return out
