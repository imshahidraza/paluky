"""Speech to timed words, on this computer: starts the worker (paluky/worker.py) and follows what it reports.

PALUKY_FAKE_SPEECH=1 skips the models and writes made-up words, for testing the rest of the app."""
import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

from . import config, hardware, languages, letters, models, romanize_te

QUIET_WAIT = 1800           # longest silence while it works before it counts as stuck


class SpeechError(RuntimeError):
    pass


def fake() -> bool:
    return os.environ.get("PALUKY_FAKE_SPEECH", "") == "1"


SAMPLES = {
    ("english", "latin"): "Hello everyone and welcome back to the channel. Today we are building something new together.",
    ("hindi", "native"): "नमस्ते दोस्तों आपका स्वागत है। आज हम कुछ नया बनाने वाले हैं।",
    ("hindi", "latin"): "Namaste doston aapka swagat hai. Aaj hum kuchh naya banane wale hain.",
    ("hinglish", "latin"): "Hello doston aaj ka plan thoda different hai. Hum ek naya project start karenge.",
    ("hinglish", "mixed"): "Hello दोस्तों आज का plan थोड़ा different है। हम एक नया project start करेंगे।",
    ("telugu", "native"): "నమస్కారం అందరికీ స్వాగతం. ఈ రోజు మనం కొత్త వీడియో చేద్దాం.",
    ("telugu", "latin"): "నమస్కారం అందరికీ స్వాగతం. ఈ రోజు మనం కొత్త వీడియో చేద్దాం.",
    ("telugu", "mixed"): "Hello అందరికీ welcome. ఈ రోజు మనం ఒక new వీడియో చేద్దాం.",
}


def _fake_words(speech: str, script: str, duration: float) -> list:
    base = SAMPLES[(speech, script)].split()
    words, t, i = [], 0.3, 0
    while t < duration - 0.2:
        text = base[i % len(base)]
        words.append({"w": text, "s": round(t, 2), "e": round(min(duration, t + 0.34), 2)})
        t += 0.4 + (0.7 if text.endswith((".", "।")) else 0)
        i += 1
    return words


def _run_worker(job: dict, job_file: Path, log_file: Path, on_progress, on_ready, stop) -> list:
    job_file.write_text(json.dumps(job), encoding="utf-8")
    lines = queue.Queue()
    with open(log_file, "ab") as log:
        proc = subprocess.Popen([sys.executable, "-m", "paluky.worker", str(job_file)], cwd=config.ROOT,
                                stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8",
                                env={**os.environ, "PYTHONIOENCODING": "utf-8"}, creationflags=hardware.NO_WINDOW)

    def read():
        for line in proc.stdout:
            try:
                lines.put(json.loads(line))
            except ValueError:
                pass
        lines.put(None)

    threading.Thread(target=read, daemon=True).start()
    waited = 0.0
    try:
        while True:
            if stop():
                raise SpeechError("Stopped.")
            try:
                got = lines.get(timeout=0.5)
            except queue.Empty:
                waited += 0.5
                if waited > QUIET_WAIT:
                    raise SpeechError("The speech model stopped answering.")
                continue
            waited = 0.0
            if got is None:
                raise SpeechError("The speech model closed unexpectedly. The log file in the project folder may say why.")
            if "ready" in got:
                on_ready(got.get("device", "cpu"), got.get("why", ""))
            elif "progress" in got:
                on_progress(got["progress"])
            elif "words" in got:
                return got["words"]
            elif "error" in got:
                raise SpeechError(got["error"])
    finally:
        if proc.poll() is None:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
        job_file.unlink(missing_ok=True)


def models_for(speech: str, script: str, chosen: str = "") -> list:
    """The models this video needs: the one the person picked, or the one or two Paluky suggests."""
    return [chosen] if chosen else languages.suggested(speech, script)


def _job(mode: dict, chosen: str) -> dict:
    """What the worker is asked to do."""
    if not chosen and "turns" in mode:
        return {"turns": {language: str(models.folder(key)) for language, key in mode["turns"].items()},
                "language": mode["language"], "mixed": False}
    mixed = False
    if mode.get("mixed"):                       # a model Paluky didn't suggest may not know the mixed-script mark
        mixed = "optional" if chosen else "required"
    return {"model": str(models.folder(chosen or mode["model"])), "language": mode["language"], "mixed": mixed}


def transcribe(audio_file: Path, speech: str, script: str, duration: float, work: Path,
               on_progress=lambda p: None, on_ready=lambda device, why: None, stop=lambda: False,
               chosen: str = "") -> list:
    """Timed words, in the script asked for. The models it needs must already be installed."""
    mode = languages.mode(speech, script)
    if fake():
        on_ready("cpu", "")
        words = _fake_words(speech, script, duration)
        on_progress(0.99)
    else:
        job = {**_job(mode, chosen), "audio": str(audio_file), "ways": hardware.plan()}
        log = work / "speech.log"
        log.unlink(missing_ok=True)
        try:
            words = _run_worker(job, work / "speech.json", log, on_progress, on_ready, stop)
        except SpeechError as e:
            if stop() or job["ways"][0][0] == "cpu":
                raise
            # the graphics card can fail part way (full memory, a driver problem): once more on the processor
            on_ready("cpu", str(e))
            job["ways"] = [("cpu", "int8")]
            words = _run_worker(job, work / "speech.json", log, on_progress, on_ready, stop)
    if mode.get("romanize") == "telugu":
        words = [{**w, "w": romanize_te.romanize(w["w"])} for w in words]
    if mode.get("letters") == "telugu":
        words = letters.repair(words)
    return words
