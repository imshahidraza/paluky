"""Runs the speech model on one sound file, in a process of its own. When it ends, all of the memory it took (on
the graphics card too) is given back, and a crash in the speech libraries can't take the app down.

    python -m paluky.worker <job.json>

The job names the model folder, the sound (raw 16 kHz 16-bit), the language and the ways of running to try.
For two languages in one video it names a model for each instead: they are loaded one after the other, and each
writes the stretches spoken in its own language.
It answers in lines of JSON: {"ready": ...}, {"progress": 0..1} and at the end {"words": [...]} or {"error": ...}.
"""
import ctypes
import gc
import json
import os
import sys
from pathlib import Path

import numpy as np

RATE = 16000
PIECE = 600           # long recordings are worked through about ten minutes at a time
SEARCH = 20           # each cut is made at the quietest moment this many seconds around the mark
MIXED_MARK = "<|mixedcode|>"
# taking turns between English and an Indian language
PHRASES = {"min_silence_duration_ms": 300, "max_speech_duration_s": 12, "speech_pad_ms": 150}
SHORT = 1.2           # seconds: too little sound to be sure of its language
RUN = 28              # seconds: phrases in the same language are given to the model together, up to this long
JOIN = 1.0            # ...if the pause between them is shorter than this
# On short stretches the language guess often lands on a neighbouring Indian language, so they count together.
INDIAN = ("te", "kn", "ta", "ml", "hi", "mr", "bn", "gu", "pa", "ur", "sa", "ne", "as")


def _find_gpu_libraries():
    """NVIDIA's maths library (cuBLAS) comes from the nvidia-cublas-cu12 package. The speech engine looks for it by
    name only, so its folder is added to the search path and the library is loaded ahead of time."""
    try:
        import nvidia
    except ImportError:
        return
    for base in list(nvidia.__path__):
        folder = Path(base) / "cublas" / ("bin" if os.name == "nt" else "lib")
        if not folder.is_dir():
            continue
        if os.name == "nt":
            os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")
            os.add_dll_directory(str(folder))
            names = ("cublasLt64_12.dll", "cublas64_12.dll")
        else:
            names = ("libcublasLt.so.12", "libcublas.so.12")
        for name in names:
            try:
                ctypes.CDLL(str(folder / name), **({} if os.name == "nt" else {"mode": ctypes.RTLD_GLOBAL}))
            except OSError as e:
                print(f"Could not load {name}: {e}", file=sys.stderr, flush=True)


def use_mixed_script(tokenizer_class, required: bool = True):
    """Tara writes Hindi in Devanagari and English in Roman letters when its mixed-script mark follows the language
    in the opening of every request. faster-whisper has no setting for that, so the opening is extended here.
    A model of the person's own may not know the mark: then, if it isn't required, the opening stays as it was."""
    original = tokenizer_class.sot_sequence.fget

    def with_mark(self):
        sequence = list(original(self))
        mark = self.tokenizer.token_to_id(MIXED_MARK)
        if mark is None:
            if not required:
                return sequence
            raise RuntimeError("This copy of the model doesn't support mixed script.")
        return sequence[:2] + [mark] + sequence[2:]

    tokenizer_class.sot_sequence = property(with_mark)


def load(folder: str, ways: list, language: str):
    """The model, run the first way that works. Each is tried on a second of silence, because a missing library or a
    full graphics card only shows up when the model is actually run."""
    from faster_whisper import WhisperModel
    why = []
    for device, kind in ways:
        try:
            model = WhisperModel(folder, device=device, compute_type=kind,
                                 cpu_threads=max(4, (os.cpu_count() or 8) // 2))
            test, _ = model.transcribe(np.zeros(RATE, np.float32), language=language, beam_size=1, temperature=0.0,
                                       word_timestamps=True, vad_filter=False)
            list(test)
            return model, device, kind, "; ".join(why)
        except Exception as e:  # noqa: BLE001 - the next way of running it is tried
            why.append(f"{device} {kind}: {str(e)[:200]}")
            print(why[-1], file=sys.stderr, flush=True)
    raise RuntimeError("; ".join(why))


def pieces(audio: np.ndarray, piece: int = PIECE, search: int = SEARCH):
    """(start sample, samples) for stretches of about `piece` seconds, cut where it is quietest."""
    total, at = len(audio), 0
    step = RATE // 2
    while total - at > (piece + search) * RATE:
        low, high = at + (piece - search) * RATE, at + (piece + search) * RATE
        window = audio[low:high].astype(np.float32)
        loud = [float(np.square(window[i:i + step]).mean()) for i in range(0, len(window) - step, step // 2)]
        cut = low + int(np.argmin(loud)) * (step // 2) + step // 2
        yield at, audio[at:cut]
        at = cut
    yield at, audio[at:]


def _words(segments, offset: float, words: list):
    """Adds each segment's words, in seconds from the start of the video, and hands the segment's end back."""
    for seg in segments:
        for w in seg.words or []:
            text = w.word.strip()
            if text:
                words.append({"w": text[:80], "s": round(offset + float(w.start), 2),
                              "e": round(offset + float(w.end), 2)})
        yield offset + float(seg.end)


def _listen(model, samples: np.ndarray, language: str, **more):
    sound = samples.astype(np.float32) / 32768.0
    segments, _ = model.transcribe(sound, language=language, task="transcribe", beam_size=5, word_timestamps=True,
                                   condition_on_previous_text=False, hallucination_silence_threshold=2.0, **more)
    return segments


# ---------- two languages in one video ----------
def phrases_of(audio: np.ndarray) -> list:
    """(first sample, last sample) of every stretch of speech between pauses."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    found = []
    for start, part in pieces(audio):
        if len(part) < RATE // 4:
            continue
        for t in get_speech_timestamps(part.astype(np.float32) / 32768.0, VadOptions(**PHRASES)):
            found.append((start + int(t["start"]), start + int(t["end"])))
    return found


def language_of(model, samples: np.ndarray, other: str) -> str:
    """"en" or the other language: whichever this stretch sounds more like."""
    _language, _chance, chances = model.detect_language(audio=samples.astype(np.float32) / 32768.0)
    chances = dict(chances)
    indian = sum(chances.get(k, 0.0) for k in INDIAN) if other in INDIAN else chances.get(other, 0.0)
    return other if indian > chances.get("en", 0.0) else "en"


def steady(phrases: list, spoken: list) -> list:
    """A very short stretch that disagrees with both its neighbours is taken to be in their language."""
    out = list(spoken)
    for i, (a, b) in enumerate(phrases):
        if (b - a) / RATE >= SHORT:
            continue
        around = [out[j] for j in (i - 1, i + 1) if 0 <= j < len(out)]
        if around and all(n == around[0] for n in around):
            out[i] = around[0]
    return out


def runs_of(phrases: list, spoken: list) -> list:
    """(first sample, last sample, language): neighbouring phrases in one language, put together."""
    runs = []
    for (a, b), language in zip(phrases, spoken):
        if runs:
            first, last, before = runs[-1]
            if before == language and (a - last) / RATE < JOIN and (b - first) / RATE <= RUN:
                runs[-1] = (first, b, before)
                continue
        runs.append((a, b, language))
    return runs


def words_in_turns(audio: np.ndarray, folders: dict, ways: list, say, ready) -> list:
    """folders: {"en": model for English, <other>: model for the other language}."""
    other = next(k for k in folders if k != "en")
    phrases = phrases_of(audio)
    if not phrases:
        return []
    model, device, kind, why = load(folders["en"], ways, "en")
    ready(device, kind, why)
    spoken = []
    for i, (a, b) in enumerate(phrases):
        spoken.append(language_of(model, audio[a:b], other))
        say({"progress": round(0.15 * (i + 1) / len(phrases), 3)})
    runs = runs_of(phrases, steady(phrases, spoken))
    total = sum(b - a for a, b, _ in runs) or 1
    done, words = 0, []
    for language in ("en", other):
        mine = [r for r in runs if r[2] == language]
        if not mine:
            continue
        if language != "en":
            model = None
            gc.collect()                                  # the first model's memory is given back before the next
            model, device, kind, why = load(folders[language], ways, language)
        for a, b, _ in mine:
            for _end in _words(_listen(model, audio[a:b], language, vad_filter=False), a / RATE, words):
                pass
            done += b - a
            say({"progress": round(min(0.99, 0.15 + 0.84 * done / total), 3)})
    words.sort(key=lambda w: w["s"])
    return words


def words_of(model, audio: np.ndarray, language: str, say) -> list:
    """audio: whole 16-bit samples. Returns [{"w", "s", "e"}] across the whole recording."""
    long = max(len(audio) / RATE, 0.1)
    words = []
    for start, part in pieces(audio):
        offset = start / RATE
        if len(part) < RATE // 4 or float(np.abs(part.astype(np.float32)).max()) < 60:
            continue                                        # silence: nothing to write
        segments = _listen(model, part, language, vad_filter=True, vad_parameters={"min_silence_duration_ms": 500})
        for end in _words(segments, offset, words):
            say({"progress": round(min(0.99, end / long), 3)})
    return words


def main(argv) -> int:
    # Only our own lines go to the app: anything a library prints goes to the log instead.
    talk = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    sys.stdout = sys.stderr

    def say(message):
        talk.write(json.dumps(message) + "\n")
        talk.flush()

    try:
        job = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
        _find_gpu_libraries()
        if job.get("mixed"):
            from faster_whisper.tokenizer import Tokenizer
            use_mixed_script(Tokenizer, required=job["mixed"] != "optional")
        ways = [tuple(w) for w in job["ways"]]

        def ready(device, kind, why):
            say({"ready": True, "device": device, "kind": kind, "why": why[:600]})

        if job.get("turns"):
            audio = np.fromfile(job["audio"], dtype="<i2")
            say({"words": words_in_turns(audio, job["turns"], ways, say, ready)})
        else:
            model, device, kind, why = load(job["model"], ways, job["language"])
            ready(device, kind, why)
            audio = np.fromfile(job["audio"], dtype="<i2")
            say({"words": words_of(model, audio, job["language"], say)})
    except Exception as e:  # noqa: BLE001 - the app shows the reason
        say({"error": str(e)[:600]})
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
