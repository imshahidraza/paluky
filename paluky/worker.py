"""Runs one speech model on one sound file, in a process of its own. When it ends, all of the memory it took (on
the graphics card too) is given back, and a crash in the speech libraries can't take the app down.

    python -m paluky.worker <job.json>

The job names the model folder, the sound (raw 16 kHz 16-bit), the language and the ways of running to try.
It answers in lines of JSON: {"ready": ...}, {"progress": 0..1} and at the end {"words": [...]} or {"error": ...}.
"""
import ctypes
import json
import os
import sys
from pathlib import Path

import numpy as np

RATE = 16000
PIECE = 600           # long recordings are worked through about ten minutes at a time
SEARCH = 20           # each cut is made at the quietest moment this many seconds around the mark
MIXED_MARK = "<|mixedcode|>"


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


def use_mixed_script(tokenizer_class):
    """Tara writes Hindi in Devanagari and English in Roman letters when its mixed-script mark follows the language
    in the opening of every request. faster-whisper has no setting for that, so the opening is extended here."""
    original = tokenizer_class.sot_sequence.fget

    def with_mark(self):
        sequence = list(original(self))
        mark = self.tokenizer.token_to_id(MIXED_MARK)
        if mark is None:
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


def words_of(model, audio: np.ndarray, language: str, say) -> list:
    """audio: whole 16-bit samples. Returns [{"w", "s", "e"}] across the whole recording."""
    long = max(len(audio) / RATE, 0.1)
    words = []
    for start, part in pieces(audio):
        offset = start / RATE
        if len(part) < RATE // 4 or float(np.abs(part.astype(np.float32)).max()) < 60:
            continue                                        # silence: nothing to write
        sound = part.astype(np.float32) / 32768.0
        segments, _ = model.transcribe(sound, language=language, task="transcribe", beam_size=5,
                                       word_timestamps=True, vad_filter=True,
                                       vad_parameters={"min_silence_duration_ms": 500},
                                       condition_on_previous_text=False, hallucination_silence_threshold=2.0)
        for seg in segments:
            for w in seg.words or []:
                text = w.word.strip()
                if text:
                    words.append({"w": text[:80], "s": round(offset + float(w.start), 2),
                                  "e": round(offset + float(w.end), 2)})
            say({"progress": round(min(0.99, (offset + float(seg.end)) / long), 3)})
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
            use_mixed_script(Tokenizer)
        model, device, kind, why = load(job["model"], [tuple(w) for w in job["ways"]], job["language"])
        say({"ready": True, "device": device, "kind": kind, "why": why[:600]})
        audio = np.fromfile(job["audio"], dtype="<i2")
        say({"words": words_of(model, audio, job["language"], say)})
    except Exception as e:  # noqa: BLE001 - the app shows the reason
        say({"error": str(e)[:600]})
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
