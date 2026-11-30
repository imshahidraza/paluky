"""Projects on disk: one folder per video, holding the video, its captions and its style in project.json."""
import json
import os
import re
import shutil
import threading
import time
import uuid
from pathlib import Path

from . import config

_ID = re.compile(r"[0-9a-f]{12}")
_lock = threading.RLock()


class Missing(KeyError):
    pass


def folder(pid: str) -> Path:
    if not isinstance(pid, str) or not _ID.fullmatch(pid):
        raise Missing(pid)
    return config.PROJECTS / pid


def _write(project: dict) -> None:
    home = folder(project["id"])
    part = home / "project.json.part"
    part.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")
    for attempt in range(20):                  # Windows: a virus scanner may hold the old file for a moment
        try:
            os.replace(part, home / "project.json")
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05)


def create(name: str, speech: str, script: str, style: dict, **extra) -> dict:
    pid = uuid.uuid4().hex[:12]
    project = {"id": pid, "name": (name or "Untitled video").strip()[:150] or "Untitled video",
               "created": time.time(), "speech": speech, "script": script, "style": style, "status": "working",
               "error": "", "notice": "", "captions": [], "rev": 0, "export": None, "source": "", "preview": "",
               "info": None, "width": 0, "height": 0, **extra}
    with _lock:
        folder(pid).mkdir(parents=True)
        _write(project)
    return project


def load(pid: str) -> dict:
    with _lock:
        try:
            return json.loads((folder(pid) / "project.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise Missing(pid) from None


def update(pid: str, change=None, **fields) -> dict:
    """Read, change and save as one step, so two changes at once can't undo each other."""
    with _lock:
        project = load(pid)
        project.update(fields)
        if change:
            change(project)
        _write(project)
        return project


def delete(pid: str) -> None:
    with _lock:
        home = folder(pid)
        if not home.is_dir():
            raise Missing(pid)
        shutil.rmtree(home)


def every() -> list:
    out = []
    if config.PROJECTS.is_dir():
        for home in config.PROJECTS.iterdir():
            try:
                out.append(load(home.name))
            except Missing:
                continue
    return sorted(out, key=lambda p: p.get("created", 0), reverse=True)


def recover() -> None:
    """At start-up: anything that was half done when the app closed is marked, so it can be tried again."""
    for p in every():
        if p.get("status") == "working":
            update(p["id"], status="error", error="Paluky was closed before this finished. Press Try again.")
