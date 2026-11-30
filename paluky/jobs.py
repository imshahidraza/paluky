"""The work queue. Heavy work (downloading, listening, writing video) is done one job at a time, so two speech
models never fight over the graphics card's memory."""
import collections
import logging
import threading
import time

from . import captions, groq, languages, media, models, projects, speech, styles, subtitles, youtube

log = logging.getLogger("paluky")

_waiting = collections.deque()
_state = {}                      # project id -> {"kind", "state", "stage", "progress", "stop"}
_cond = threading.Condition()
_worker = None


def view(pid: str):
    """What the screen is told about a project's job, or None."""
    with _cond:
        s = _state.get(pid)
        if not s:
            return None
        ahead = next((i for i, (p, _k) in enumerate(_waiting) if p == pid), 0)
        return {"kind": s["kind"], "state": s["state"], "stage": s["stage"], "progress": round(s["progress"], 3),
                "ahead": ahead + 1 if s["state"] == "queued" else 0}


def busy(pid: str) -> bool:
    with _cond:
        return pid in _state


def add(pid: str, kind: str) -> bool:
    """kind: "make" (new video to captions) or "export". False if the project already has a job."""
    global _worker
    with _cond:
        if pid in _state:
            return False
        _state[pid] = {"kind": kind, "state": "queued", "stage": "Waiting", "progress": 0.0, "stop": threading.Event()}
        _waiting.append((pid, kind))
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_loop, daemon=True, name="jobs")
            _worker.start()
        _cond.notify_all()
    return True


def cancel(pid: str) -> bool:
    with _cond:
        s = _state.get(pid)
        if not s:
            return False
        s["stop"].set()
        waiting = (pid, s["kind"]) in _waiting
        if waiting:
            _waiting.remove((pid, s["kind"]))
            _state.pop(pid)
    if waiting:
        _stopped(pid, s["kind"])
    return True


def wait(pid: str, seconds: float = 60) -> bool:
    """Until the project's job is over. Used by tests and before a project is deleted."""
    end = time.time() + seconds
    while busy(pid):
        if time.time() > end:
            return False
        time.sleep(0.05)
    return True


def _stopped(pid: str, kind: str) -> None:
    try:
        if kind == "make":
            projects.update(pid, status="error", error="Stopped. Press Try again to start over.")
        else:
            projects.update(pid, notice="Export stopped.")
    except projects.Missing:
        pass


def _loop() -> None:
    while True:
        with _cond:
            while not _waiting:
                _cond.wait()
            pid, kind = _waiting.popleft()
            s = _state[pid]
            s["state"] = "running"
        stop = s["stop"].is_set

        def say(stage: str, progress: float = 0.0, s=s):
            s["stage"], s["progress"] = stage, max(0.0, min(1.0, progress))

        try:
            (_make if kind == "make" else _export)(pid, say, stop)
        except Exception as e:  # noqa: BLE001 - every failure is shown on the project
            if stop():
                _stopped(pid, kind)
            else:
                known = isinstance(e, (media.MediaError, models.ModelError, speech.SpeechError, youtube.LinkError,
                                       groq.GroqError, ValueError))
                if not known:
                    log.exception("job %s failed", kind)
                text = str(e) if known else f"Something went wrong: {e}"
                try:
                    if kind == "make":
                        projects.update(pid, status="error", error=text[:600])
                    else:
                        projects.update(pid, notice=f"Export failed. {text}"[:600])
                except projects.Missing:
                    pass
        finally:
            with _cond:
                _state.pop(pid, None)


def _check(stop) -> None:
    if stop():
        raise speech.SpeechError("Stopped.")


def _make(pid: str, say, stop) -> None:
    """A new video, from file or link, to finished captions. Steps already done are not repeated."""
    p = projects.update(pid, status="working", error="", notice="")
    home = projects.folder(pid)
    source = home / p["source"] if p["source"] else None

    if not source or not source.is_file():
        if not p.get("link"):
            raise media.MediaError("The video file is missing. Delete this project and add the video again.")
        say("Downloading from YouTube", 0)
        source, title = youtube.download(p["link"], home, lambda v: say("Downloading from YouTube", v), stop)
        p = projects.update(pid, source=source.name, name=title[:150])
    _check(stop)

    if not p.get("info"):
        say("Reading the video", 0)
        info = media.probe(source)
        width, height = media.poster(source, home / "poster.jpg", info["duration"])
        p = projects.update(pid, info=info, width=width, height=height)
    info = p["info"]

    if not p["preview"] or not (home / p["preview"]).is_file():
        if media.plays_in_browser(info, source.suffix.lower()):
            p = projects.update(pid, preview=source.name)
        else:
            say("Making a preview copy", 0)
            media.preview_copy(source, home / "preview.mp4", info["duration"],
                               lambda v: say("Making a preview copy", v), stop)
            p = projects.update(pid, preview="preview.mp4")
    _check(stop)

    if not info["acodec"]:
        raise media.MediaError("This video has no sound, so there is nothing to write captions from.")
    mode = languages.mode(p["speech"], p["script"])
    engine = p.get("engine", "local")
    if engine == "local" and not speech.fake() and not models.ready(mode["model"]):
        say("Downloading the speech model, first time only", 0)
        models.install(mode["model"], lambda v, text: say(text, v), stop)
    _check(stop)

    audio = home / "audio.pcm"
    try:
        say("Getting the sound", 0)
        media.sound(source, audio, info["duration"], lambda v: say("Getting the sound", v), stop)
        say("Loading the speech model" if engine == "local" else "Sending the sound to Groq", 0)
        used = {"text": "Listening and writing captions" if engine == "local" else "Groq is writing the captions"}

        def ready(device, why):
            used["text"] = ("Writing captions on the graphics card" if device == "cuda"
                            else "Writing captions on the processor (slower)")
            say(used["text"], 0)

        words = speech.transcribe(audio, p["speech"], p["script"], info["duration"], home,
                                  lambda v: say(used["text"], v), ready, stop, engine)
    finally:
        audio.unlink(missing_ok=True)
    _check(stop)
    style = styles.check(p["style"], mode["writing"])
    limit = 22 if p["height"] > p["width"] else 38
    made = captions.split(words, style["max_words"], limit)
    notice = "" if made else "No speech was found in this video. Check that the right spoken language is chosen."
    projects.update(pid, captions=made, style=style, status="ready", notice=notice, rev=p["rev"] + 1)


def _export(pid: str, say, stop) -> None:
    p = projects.update(pid, notice="")
    home = projects.folder(pid)
    source = home / p["source"]
    if not source.is_file():
        raise media.MediaError("The original video is missing.")
    text = subtitles.ass(p["captions"], p["style"], p["width"], p["height"])
    say("Writing your video", 0)
    media.export(source, text, home / "export.mp4", home / "export-work", p["info"],
                 lambda v: say("Writing your video", v), stop)
    projects.update(pid, export={"rev": p["rev"], "created": time.time(), "size": (home / "export.mp4").stat().st_size})
