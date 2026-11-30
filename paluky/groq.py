"""Optional: Groq's servers write the captions, using the person's own API key. The sound of the video is sent to
Groq; nothing else is. Without a key, Paluky never contacts Groq.

The key is kept in data/settings.json on this computer (data/ is never part of the code on GitHub), or read from the
GROQ_API_KEY environment variable. It is never sent to the browser, written to a project or printed.
"""
import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import numpy as np

from . import __version__, config, media, worker

SITE = os.environ.get("PALUKY_GROQ_URL", "https://api.groq.com/openai/v1").rstrip("/")
MODEL = "whisper-large-v3"
# Groq runs the general Whisper model. It writes Hindi and Telugu in their own letters, so the choices that need
# Roman Hindi or a Hindi and English mix stay on this computer, where models trained for them are used.
SUPPORTED = (("english", "latin"), ("hindi", "native"), ("telugu", "native"), ("telugu", "latin"))
_KEY = re.compile(r"[A-Za-z0-9_\-]{20,200}")
TRIES = 4
LONGEST_WAIT = 90            # seconds to sit out a usage limit before giving up


class GroqError(RuntimeError):
    pass


def _settings() -> Path:
    return config.DATA / "settings.json"


def _saved() -> str:
    try:
        return str(json.loads(_settings().read_text(encoding="utf-8")).get("groq_key", ""))
    except (OSError, ValueError, AttributeError):
        return ""


def key() -> str:
    return _saved() or os.environ.get("GROQ_API_KEY", "").strip()


def status() -> dict:
    value = key()
    return {"ready": bool(value), "ends": value[-4:] if value else "", "saved": bool(_saved()),
            "supports": [list(pair) for pair in SUPPORTED]}


def _headers(value: str, extra: dict = None) -> dict:
    return {"Authorization": f"Bearer {value}", "User-Agent": f"Paluky/{__version__}", **(extra or {})}


def save_key(value: str) -> str:
    """Check the key with Groq and keep it. Returns a note if it couldn't be checked."""
    value = (value or "").strip()
    if not _KEY.fullmatch(value):
        raise GroqError("That doesn't look like a Groq key. Copy the whole key; it usually starts with gsk_.")
    note = ""
    try:
        urllib.request.urlopen(urllib.request.Request(f"{SITE}/models", headers=_headers(value)), timeout=20).close()
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise GroqError("Groq didn't accept that key. Check it and paste it again.") from None
        note = f"The key is saved, but Groq couldn't check it just now (error {e.code})."
    except (urllib.error.URLError, TimeoutError, OSError):
        note = "The key is saved, but Groq couldn't be reached to check it."
    config.DATA.mkdir(parents=True, exist_ok=True)
    part = _settings().with_suffix(".part")
    part.write_text(json.dumps({"groq_key": value}), encoding="utf-8")
    if os.name != "nt":
        os.chmod(part, 0o600)
    part.replace(_settings())
    return note


def remove_key() -> None:
    _settings().unlink(missing_ok=True)


def _pause(seconds: float, stop) -> None:
    end = time.time() + seconds
    while time.time() < end:
        if stop():
            raise GroqError("Stopped.")
        time.sleep(min(0.25, max(0.0, end - time.time())))


def _body(sound: bytes, language: str) -> tuple:
    mark = uuid.uuid4().hex
    fields = [("model", MODEL), ("language", language), ("response_format", "verbose_json"), ("temperature", "0"),
              ("timestamp_granularities[]", "word"), ("timestamp_granularities[]", "segment")]
    head = "".join(f'--{mark}\r\nContent-Disposition: form-data; name="{n}"\r\n\r\n{v}\r\n' for n, v in fields)
    head += (f'--{mark}\r\nContent-Disposition: form-data; name="file"; filename="sound.flac"\r\n'
             "Content-Type: audio/flac\r\n\r\n")
    return head.encode() + sound + f"\r\n--{mark}--\r\n".encode(), f"multipart/form-data; boundary={mark}"


def _reason(error: urllib.error.HTTPError, value: str) -> str:
    try:
        text = str(json.loads(error.read(4000))["error"]["message"])
    except Exception:  # noqa: BLE001 - the number alone will do
        return ""
    return text.replace(value, "(your key)")[:200]


def _ask(value: str, sound: bytes, language: str, stop) -> dict:
    data, kind = _body(sound, language)
    for attempt in range(1, TRIES + 1):
        if stop():
            raise GroqError("Stopped.")
        request = urllib.request.Request(f"{SITE}/audio/transcriptions", data=data,
                                         headers=_headers(value, {"Content-Type": kind}))
        try:
            with urllib.request.urlopen(request, timeout=300) as reply:
                return json.loads(reply.read())
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise GroqError("Groq didn't accept your key. Add it again, or choose This computer.") from None
            if e.code == 429:
                try:
                    wait = float(e.headers.get("retry-after") or 20)
                except ValueError:
                    wait = 20
                if wait > LONGEST_WAIT or attempt == TRIES:
                    when = f" in about {max(1, round(wait / 60))} min" if wait > 60 else " later"
                    raise GroqError(f"Groq's usage limit for your key is reached. Try again{when}, "
                                    "or choose This computer.") from None
                _pause(wait + 0.5, stop)
            elif e.code >= 500 and attempt < TRIES:
                _pause(2 * attempt, stop)
            else:
                raise GroqError(f"Groq refused the request (error {e.code}). {_reason(e, value)}".strip()) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == TRIES:
                raise GroqError("Couldn't reach Groq. Check your internet connection.") from None
            _pause(2 * attempt, stop)
        except ValueError:
            raise GroqError("Groq sent back something unreadable. Try again.") from None
    raise GroqError("Groq didn't answer. Try again.")


def _bare(text: str) -> str:
    return "".join(c for c in text.casefold() if unicodedata.category(c)[0] in "LMN")


def words_from(reply: dict, offset: float, length: float) -> list:
    """Groq's reply as timed words. Its word list leaves punctuation out, so each word is taken back from the full
    text where it can be found, which keeps full stops for cutting the lines."""
    try:
        text = str(reply.get("text") or "").split()
        timed = [(str(w["word"]).strip(), float(w["start"]), float(w["end"])) for w in reply.get("words") or []]
        if not timed:                                    # only sentence times: share each among its words
            for seg in reply.get("segments") or []:
                parts = str(seg["text"]).split()
                s, e = float(seg["start"]), float(seg["end"])
                timed += [(w, s + (e - s) * i / len(parts), s + (e - s) * (i + 1) / len(parts))
                          for i, w in enumerate(parts)]
    except (AttributeError, KeyError, TypeError, ValueError):
        raise GroqError("Groq's reply wasn't in the expected form.") from None
    words, at = [], 0
    for word, start, end in timed:
        for i in range(at, min(at + 4, len(text))):
            if _bare(text[i]) == _bare(word):
                word, at = text[i], i + 1
                break
        if word:
            start, end = (min(max(t, 0.0), length) for t in (start, end))
            words.append({"w": word[:80], "s": round(offset + start, 2), "e": round(offset + max(start, end), 2)})
    return words


def transcribe(audio_file: Path, language: str, work: Path, on_progress=lambda p: None, stop=lambda: False) -> list:
    value = key()
    if not value:
        raise GroqError("Add your Groq key first, or choose This computer.")
    audio = np.fromfile(audio_file, dtype="<i2")
    parts = list(worker.pieces(audio))                    # about ten minutes each, well under Groq's size limit
    raw, packed = work / "groq-part.pcm", work / "groq-part.flac"
    words = []
    try:
        for i, (start, part) in enumerate(parts):
            if len(part) >= worker.RATE // 4 and float(np.abs(part.astype(np.float32)).max()) >= 60:
                part.tofile(raw)
                media.run(["-f", "s16le", "-ar", "16000", "-ac", "1", "-i", str(raw.resolve()), "-c:a", "flac",
                           str(packed.resolve())], stop=stop)
                reply = _ask(value, packed.read_bytes(), language, stop)
                words += words_from(reply, start / worker.RATE, len(part) / worker.RATE)
            on_progress(min(0.99, (i + 1) / len(parts)))
    finally:
        raw.unlink(missing_ok=True)
        packed.unlink(missing_ok=True)
    return words
