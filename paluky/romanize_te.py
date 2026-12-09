"""Telugu written in Roman letters, the way people type it in chat ("ela unnaru"), not the scholar's way with dots
and lines over the letters.

Telugu spelling follows the sound closely, so a table of letters does the job. English words that the speech model
wrote in Telugu letters can't be spelled back by rule, so the common ones are listed below."""
import re

VOWELS = {"అ": "a", "ఆ": "a", "ఇ": "i", "ఈ": "ee", "ఉ": "u", "ఊ": "oo", "ఋ": "ru", "ౠ": "ru", "ఌ": "lu",
          "ఎ": "e", "ఏ": "e", "ఐ": "ai", "ఒ": "o", "ఓ": "o", "ఔ": "au", "఍": "e"}

SIGNS = {"ా": "a", "ి": "i", "ీ": "ee", "ు": "u", "ూ": "oo", "ృ": "ru", "ౄ": "ru", "ె": "e", "ే": "e",
         "ై": "ai", "ొ": "o", "ో": "o", "ౌ": "au", "ౕ": "", "ౖ": ""}

CONSONANTS = {
    "క": "k", "ఖ": "kh", "గ": "g", "ఘ": "gh", "ఙ": "n",
    "చ": "ch", "ఛ": "chh", "జ": "j", "ఝ": "jh", "ఞ": "n",
    "ట": "t", "ఠ": "th", "డ": "d", "ఢ": "dh", "ణ": "n",
    "త": "t", "థ": "th", "ద": "d", "ధ": "dh", "న": "n",
    "ప": "p", "ఫ": "ph", "బ": "b", "భ": "bh", "మ": "m",
    "య": "y", "ర": "r", "ఱ": "r", "ల": "l", "ళ": "l", "ఴ": "l", "వ": "v",
    "శ": "sh", "ష": "sh", "స": "s", "హ": "h", "ౘ": "ts", "ౙ": "dz", "ౚ": "r",
}

VIRAMA = "్"
ANUSVARA, VISARGA = "ం", "ః"
SILENT = {"‌", "‍", "ఽ", "఼"}
NASALS_M = set("పఫబభమ")          # the dot sounds like "m" before the lip sounds

# English words as the model tends to spell them in Telugu letters
LOANWORDS = {
    "వీడియో": "video", "ఛానల్": "channel", "ఛానెల్": "channel", "చానెల్": "channel", "సబ్స్క్రైబ్": "subscribe",
    "లైక్": "like", "షేర్": "share", "కామెంట్": "comment", "లింక్": "link", "యూట్యూబ్": "YouTube", "ఫోన్": "phone",
    "మొబైల్": "mobile", "యాప్": "app", "ఫైల్": "file", "కంప్యూటర్": "computer", "ల్యాప్టాప్": "laptop",
    "ఇంటర్నెట్": "internet", "ఆన్లైన్": "online", "వెబ్సైట్": "website", "సాఫ్ట్వేర్": "software",
    "ప్రాజెక్ట్": "project", "కోడ్": "code", "కోడింగ్": "coding", "క్లాస్": "class", "కోర్స్": "course",
    "స్కూల్": "school", "కాలేజ్": "college", "కాలేజీ": "college", "ఆఫీస్": "office", "ఆఫీసు": "office",
    "టైమ్": "time", "టైం": "time", "ప్లీజ్": "please", "థాంక్స్": "thanks", "ఓకే": "ok", "సూపర్": "super",
    "హాయ్": "hi", "హలో": "hello", "బాయ్": "bye", "సార్": "sir", "ఫ్రెండ్స్": "friends", "ఫ్రెండ్": "friend",
    "స్టార్ట్": "start", "బ్యాటరీ": "battery", "కెమెరా": "camera", "గేమ్": "game", "మ్యూజిక్": "music",
    "సినిమా": "cinema", "మూవీ": "movie", "బస్": "bus", "కార్": "car", "బైక్": "bike",
}

# endings Telugu glues onto a word ("in the video" is one word)
ENDINGS = ("లో", "లోని", "లోకి", "ని", "ను", "కి", "కు", "తో", "లు", "లని", "లకు", "లో కూడా", "గా", "కూడా", "అండి", "ండి")

_TELUGU = re.compile(r"[ఀ-౿‌‍]+")


def _letters(word: str) -> str:
    out = []
    n = len(word)
    i = 0
    while i < n:
        ch = word[i]
        if ch in CONSONANTS:
            nxt = word[i + 1] if i + 1 < n else ""
            if nxt in SIGNS:
                out.append(CONSONANTS[ch] + SIGNS[nxt])
                i += 2
                continue
            if nxt == VIRAMA:
                # a doubled "ch" is written "cch", not "chch"
                after = word[i + 2] if i + 2 < n else ""
                out.append("c" if ch == "చ" and after == "చ" else CONSONANTS[ch])
                i += 2
                continue
            out.append(CONSONANTS[ch] + "a")
        elif ch in VOWELS:
            out.append(VOWELS[ch])
        elif ch == ANUSVARA:
            j = i + 1
            while j < n and word[j] in SILENT:
                j += 1
            nxt = word[j] if j < n else ""
            out.append("m" if not nxt or nxt in NASALS_M or nxt not in CONSONANTS else "n")
        elif ch == VISARGA:
            out.append("h")
        elif "౦" <= ch <= "౯":
            out.append(str(ord(ch) - ord("౦")))
        elif ch in SIGNS:                      # a stray vowel sign
            out.append(SIGNS[ch])
        # ownership marks, joiners and anything unknown are dropped
        i += 1
    return "".join(out)


def _word(word: str) -> str:
    bare = word.replace("‌", "").replace("‍", "")
    if bare in LOANWORDS:
        return LOANWORDS[bare]
    for end in sorted(ENDINGS, key=len, reverse=True):
        if bare.endswith(end) and bare[:-len(end)] in LOANWORDS:
            return LOANWORDS[bare[:-len(end)]] + " ".join(_letters(part) for part in end.split(" "))
    return _letters(word)


def romanize(text: str) -> str:
    """Telugu in, Roman out. Anything that isn't Telugu (English words, numbers, punctuation) is left as it is."""
    return _TELUGU.sub(lambda m: _word(m.group()), text)


def romanize_letters(text: str) -> str:
    """Like romanize, but purely letter by letter: no list of English words."""
    return _TELUGU.sub(lambda m: _letters(m.group()), text)
