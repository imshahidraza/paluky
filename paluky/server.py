"""The local web app: serves the screens and answers their requests. It listens on this computer only."""
import re
import threading
from pathlib import Path
from urllib.parse import quote, urlsplit

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import (__version__, captions, config, hardware, impact, jobs, languages, media, models, ollama, projects,
               speech, styles, subtitles, youtube)

VIDEO_TYPES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".flv", ".wmv", ".mpg", ".mpeg", ".3gp", ".ts", ".mts"}
LOCAL = {"127.0.0.1", "localhost", "::1"}

app = FastAPI(title="Paluky", docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def guard(request: Request, call_next):
    """Only this computer's own pages may talk to the app: other websites open in the same browser are refused."""
    host = request.headers.get("host", "")
    if urlsplit(f"//{host}").hostname not in LOCAL:
        return JSONResponse({"detail": "Open Paluky at http://127.0.0.1"}, status_code=403)
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        if (origin and urlsplit(origin).netloc != host) or request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "Requests from other sites are refused."}, status_code=403)
    response = await call_next(request)
    # these two let the caption preview use several processor threads
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Cross-Origin-Embedder-Policy"] = "require-corp"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if not request.url.path.startswith(("/fonts/", "/static/vendor/", "/api/projects/")):
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.exception_handler(projects.Missing)
async def missing(_request, _error):
    return JSONResponse({"detail": "That project doesn't exist."}, status_code=404)


@app.exception_handler(ValueError)
async def bad_value(_request, error):
    return JSONResponse({"detail": str(error)}, status_code=400)


def _card(p: dict) -> dict:
    mode = languages.mode(p["speech"], p["script"])
    return {"id": p["id"], "name": p["name"], "created": p["created"], "status": p["status"], "error": p["error"],
            "speech": p["speech"], "script": p["script"], "writing": mode["writing"], "model": p.get("model", ""),
            "label": f"{languages.SPEECH[p['speech']]['label']} · {mode['label']}",
            "duration": (p.get("info") or {}).get("duration", 0), "width": p["width"], "height": p["height"],
            "has_poster": (projects.folder(p["id"]) / "poster.jpg").is_file(), "job": jobs.view(p["id"])}


def _full(p: dict) -> dict:
    out = _card(p)
    ready = p["status"] == "ready"
    export = p.get("export")
    if export and not (projects.folder(p["id"]) / "export.mp4").is_file():
        export = None
    out.update(notice=p.get("notice", ""), style={**styles.BASE, **p["style"]}, captions=p["captions"] if ready else [], rev=p["rev"],
               export=export and {**export, "current": export["rev"] == p["rev"]},
               ass=subtitles.ass(p["captions"], p["style"], p["width"], p["height"]) if ready else "")
    return out


def _ready(pid: str) -> dict:
    p = projects.load(pid)
    if p["status"] != "ready":
        raise HTTPException(409, "The captions aren't ready yet.")
    return p


@app.get("/api/config")
def get_config():
    return {"version": __version__, "languages": languages.catalogue(), "styles": styles.catalogue(),
            "hardware": hardware.summary(), "models": models.status(), "helper": ollama.status(), "fake": speech.fake()}


# ---------- the person's own models, all on this computer ----------
class NewModel(BaseModel):
    source: str


@app.post("/api/settings/models")
def add_model(ask: NewModel):
    try:
        key = models.add_own(ask.source)
    except models.ModelError as e:
        raise HTTPException(400, str(e)) from None
    return {"key": key, "models": models.status()}


@app.delete("/api/settings/models/{key}")
def remove_model(key: str):
    if any(p.get("model") == key and jobs.busy(p["id"]) for p in projects.every()):
        raise HTTPException(409, "A video is using that model right now. Try again when it has finished.")
    try:
        models.remove_own(key)
    except models.ModelError as e:
        raise HTTPException(400, str(e)) from None
    return {"models": models.status()}


@app.get("/api/helper")
def get_helper():
    return ollama.status()


class Helper(BaseModel):
    model: str = ""


@app.put("/api/settings/helper")
def choose_helper(ask: Helper):
    try:
        ollama.choose(ask.model)
    except ollama.HelperError as e:
        raise HTTPException(400, str(e)) from None
    return ollama.status()


@app.get("/api/projects")
def list_projects():
    return {"projects": [_card(p) for p in projects.every()]}


def _model(key: str) -> str:
    """"" for the suggested speech model, or one on Paluky's list or added by the person."""
    if key and key not in models.status():
        raise HTTPException(400, "That speech model isn't on Paluky's list. Choose another.")
    return key


def _new(name: str, speech_key: str, script: str, model: str = "", **extra) -> dict:
    mode = languages.mode(speech_key, script)
    return projects.create(name, speech_key, script, styles.preset(styles.DEFAULT_PRESET, mode["writing"]),
                           model=_model(model), **extra)


@app.post("/api/projects/upload")
def upload(file: UploadFile = File(...), speech_key: str = Form(..., alias="speech"), script: str = Form(...),
           model: str = Form("")):
    name = Path((file.filename or "video.mp4").replace("\\", "/")).name
    suffix = Path(name).suffix.lower()
    if suffix not in VIDEO_TYPES:
        raise HTTPException(400, "That isn't a video file. Use MP4, MOV, MKV, WebM or similar.")
    p = _new(Path(name).stem, speech_key, script, model)
    target = projects.folder(p["id"]) / f"source{suffix}"
    try:
        size = 0
        with open(target, "wb") as out:
            while chunk := file.file.read(4 * 1024 * 1024):
                size += len(chunk)
                if size > config.MAX_BYTES:
                    raise HTTPException(413, f"That file is larger than {config.MAX_BYTES // 1024 ** 3} GB.")
                out.write(chunk)
        if not size:
            raise HTTPException(400, "That file is empty.")
    except BaseException:
        projects.delete(p["id"])
        raise
    p = projects.update(p["id"], source=target.name)
    jobs.add(p["id"], "make")
    return _card(p)


class LinkAsk(BaseModel):
    url: str
    speech: str
    script: str
    model: str = ""


@app.post("/api/projects/youtube")
def from_link(ask: LinkAsk):
    try:
        link = youtube.clean(ask.url)
    except youtube.LinkError as e:
        raise HTTPException(400, str(e)) from None
    p = _new("YouTube video", ask.speech, ask.script, ask.model, link=link)
    jobs.add(p["id"], "make")
    return _card(p)


@app.get("/api/projects/{pid}")
def get_project(pid: str):
    return _full(projects.load(pid))


@app.delete("/api/projects/{pid}")
def delete_project(pid: str):
    projects.load(pid)
    jobs.cancel(pid)
    if not jobs.wait(pid, 30):
        raise HTTPException(409, "It is still stopping. Try again in a moment.")
    projects.delete(pid)
    return {"ok": True}


class Redo(BaseModel):
    speech: str
    script: str
    model: str = ""


@app.post("/api/projects/{pid}/redo")
def redo(pid: str, ask: Redo):
    """Write the captions again (after a failure, or in another language). Edits made so far are replaced."""
    p = projects.load(pid)
    mode = languages.mode(ask.speech, ask.script)
    model = _model(ask.model)
    if jobs.busy(pid):
        raise HTTPException(409, "This video is already being worked on.")
    projects.update(pid, speech=ask.speech, script=ask.script, model=model, status="working", error="", notice="",
                    captions=[], style=styles.check(p["style"], mode["writing"]), rev=p["rev"] + 1)
    jobs.add(pid, "make")
    return _card(projects.load(pid))


@app.post("/api/projects/{pid}/cancel")
def cancel(pid: str):
    projects.load(pid)
    return {"ok": jobs.cancel(pid)}


class Edit(BaseModel):
    captions: list | None = None
    style: dict | None = None
    resplit: bool = False


@app.put("/api/projects/{pid}")
def save(pid: str, edit: Edit):
    p = _ready(pid)
    writing = languages.mode(p["speech"], p["script"])["writing"]

    def change(now):
        if edit.captions is not None:
            now["captions"] = captions.check(edit.captions, now["info"]["duration"])
        if edit.style is not None:
            now["style"] = styles.check(edit.style, writing)
        if edit.resplit:
            limit = 22 if now["height"] > now["width"] else 38
            wanted = now["style"]["max_words"]
            now["captions"] = captions.split(captions.flatten(now["captions"]), wanted, max(limit, wanted * 7))
        now["rev"] += 1

    p = projects.update(pid, change)
    out = {"rev": p["rev"], "style": p["style"], "ass": subtitles.ass(p["captions"], p["style"], p["width"], p["height"])}
    if edit.captions is not None or edit.resplit:
        out["captions"] = p["captions"]
    return out


@app.post("/api/projects/{pid}/pick")
def pick_words(pid: str):
    """Which words should be special, for the captions as saved. Nothing is changed here: the editor applies the
    answer, so Undo works."""
    p = _ready(pid)
    helper = ollama.chosen()
    if helper and jobs.working():
        raise HTTPException(409, "A video is being worked on. Try again when it has finished.")
    chosen, note = impact.choose(p["captions"], p["style"].get("impact_often", "normal"), helper)
    return {"keys": [[p["captions"][line]["id"], word] for line, word in sorted(chosen.items())],
            "by": "ai" if helper and not note else "rules", "note": note}


@app.post("/api/projects/{pid}/export")
def start_export(pid: str):
    p = _ready(pid)
    if not p["captions"]:
        raise HTTPException(400, "There are no captions to put in the video.")
    if not jobs.add(pid, "export"):
        raise HTTPException(409, "This video is already being worked on.")
    return {"ok": True}


def _download_name(p: dict, ending: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", p["name"]).strip()[:80] or "captions"
    return f"{stem}{ending}"


@app.get("/api/projects/{pid}/export.mp4")
def get_export(pid: str):
    p = projects.load(pid)
    path = projects.folder(pid) / "export.mp4"
    if not path.is_file():
        raise HTTPException(404, "Export the video first.")
    return FileResponse(path, media_type="video/mp4", filename=_download_name(p, " - captioned.mp4"))


@app.get("/api/projects/{pid}/captions.{kind}")
def get_captions(pid: str, kind: str):
    p = _ready(pid)
    if kind == "srt":
        text = subtitles.srt(p["captions"], p["style"].get("no_punct", False))
    elif kind == "vtt":
        text = subtitles.vtt(p["captions"], p["style"].get("no_punct", False))
    elif kind == "ass":
        text = subtitles.ass(p["captions"], p["style"], p["width"], p["height"])
    else:
        raise HTTPException(404, "Choose srt, vtt or ass.")
    name = _download_name(p, f".{kind}")
    plain = name.encode("ascii", "ignore").decode().strip() or f"captions.{kind}"
    return Response(text.encode("utf-8"), media_type="text/plain; charset=utf-8", headers={
        "Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name)}"})


@app.get("/api/projects/{pid}/video")
def get_video(pid: str):
    p = projects.load(pid)
    path = projects.folder(pid) / (p["preview"] or "none")
    if not p["preview"] or not path.is_file():
        raise HTTPException(404, "The preview isn't ready.")
    kind = "video/webm" if path.suffix.lower() == ".webm" else "video/mp4"
    return FileResponse(path, media_type=kind)


_wave_making = threading.Lock()


@app.get("/api/projects/{pid}/wave")
def get_wave(pid: str):
    """How loud the sound is, 100 values a second (one byte each), for the timeline."""
    p = projects.load(pid)
    home = projects.folder(pid)
    path = home / "wave.bin"
    if not path.is_file():
        source = home / (p["source"] or "none")
        if not (p.get("info") or {}).get("acodec") or not source.is_file():
            raise HTTPException(404, "There is no sound to show.")
        with _wave_making:
            if not path.is_file():
                try:
                    media.wave(source, path)
                except (media.MediaError, OSError) as e:
                    raise HTTPException(500, str(e)) from None
    return FileResponse(path, media_type="application/octet-stream")


@app.get("/api/projects/{pid}/poster.jpg")
def get_poster(pid: str):
    path = projects.folder(pid) / "poster.jpg"
    if not path.is_file():
        raise HTTPException(404, "No picture yet.")
    return FileResponse(path, media_type="image/jpeg")


@app.get("/")
def home():
    return FileResponse(config.WEB / "index.html", media_type="text/html")


@app.get("/favicon.ico")
def icon():
    return FileResponse(config.WEB / "img" / "icon.png", media_type="image/png")


app.mount("/fonts", StaticFiles(directory=config.FONTS), name="fonts")
app.mount("/static", StaticFiles(directory=config.WEB), name="static")
