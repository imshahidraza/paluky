"""The whole app through its web interface, with stand-in speech: add a video, edit, export, delete."""
import subprocess

import pytest
from fastapi.testclient import TestClient

from paluky import config, jobs, media, projects
from paluky.server import app

client = TestClient(app, base_url="http://127.0.0.1:7860")


def make_video(path, *extra, sound=True, size="320x568", seconds=4):
    sources = ["-f", "lavfi", "-i", f"testsrc2=s={size}:d={seconds}:r=25"]
    if sound:
        sources += ["-f", "lavfi", "-i", f"sine=f=300:d={seconds}"]
    subprocess.run([media.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", *sources, *extra, "-shortest", str(path)],
                   check=True)
    return path


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    return make_video(tmp_path_factory.mktemp("v") / "clip.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac")


def add(path, speech="hinglish", script="latin", name=None):
    with open(path, "rb") as f:
        r = client.post("/api/projects/upload", files={"file": (name or path.name, f)},
                        data={"speech": speech, "script": script})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    assert jobs.wait(pid, 90)
    return client.get(f"/api/projects/{pid}").json()


def test_config():
    c = client.get("/api/config").json()
    assert len(c["languages"]) == 4 and len(c["styles"]["presets"]) == 11 and c["fake"] is True
    assert "helper" in c and "english" in c["models"] and c["styles"]["impact"]["fonts"]
    assert "groq" not in str(c).lower()


def test_video_to_captions_to_export(clip):
    p = add(clip, "telugu", "native")
    assert p["status"] == "ready", p["error"]
    assert (p["width"], p["height"]) == (320, 568) and p["captions"] and p["style"]["font"] == "hind-guntur"
    pid = p["id"]
    assert client.get(f"/api/projects/{pid}/video", headers={"Range": "bytes=0-99"}).status_code == 206
    assert client.get(f"/api/projects/{pid}/poster.jpg").status_code == 200

    p["captions"][0]["words"][0]["w"] = "మార్చిన"
    r = client.put(f"/api/projects/{pid}", json={"captions": p["captions"], "style": {**p["style"], "y": 40}})
    assert r.status_code == 200 and "మార్చిన" in r.json()["ass"] and r.json()["style"]["y"] == 40
    assert "మార్చిన" in client.get(f"/api/projects/{pid}/captions.srt").content.decode("utf-8")
    assert client.get(f"/api/projects/{pid}/captions.vtt").text.startswith("WEBVTT")
    assert client.get(f"/api/projects/{pid}/captions.exe").status_code == 404

    assert client.post(f"/api/projects/{pid}/export").status_code == 200
    assert jobs.wait(pid, 120)
    done = client.get(f"/api/projects/{pid}").json()
    assert done["export"]["current"], done["notice"]
    out = projects.folder(pid) / "export.mp4"
    info = media.probe(out)
    assert info["vcodec"] == "h264" and abs(info["duration"] - 4) < 0.4
    assert not (projects.folder(pid) / "export-work").exists()
    client.put(f"/api/projects/{pid}", json={"style": {**done["style"], "y": 60}})
    assert client.get(f"/api/projects/{pid}").json()["export"]["current"] is False


def test_captions_are_really_drawn_into_the_video(clip):
    p = add(clip, "english", "latin")
    pid = p["id"]
    # a thick coloured strip is easy to find in the picture
    style = {**p["style"], "background": True, "bg_color": "#00FF00", "bg_opacity": 100, "color": "#00FF00",
             "highlight": "#00FF00", "animation": "none", "y": 50, "size": 10}
    client.put(f"/api/projects/{pid}", json={"style": style})
    client.post(f"/api/projects/{pid}/export")
    assert jobs.wait(pid, 120)
    t = p["captions"][0]["s"] + 0.2
    frame = subprocess.run([media.ffmpeg(), "-loglevel", "error", "-ss", str(t), "-i", str(projects.folder(pid) / "export.mp4"),
                            "-frames:v", "1", "-vf", "crop=4:4:158:282", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           capture_output=True, check=True).stdout
    r, g, b = frame[0], frame[1], frame[2]
    assert g > 180 and r < 90 and b < 90, (r, g, b)


def test_resplit_keeps_words(clip):
    p = add(clip, "hinglish", "mixed")
    before = [w["w"] for c in p["captions"] for w in c["words"]]
    r = client.put(f"/api/projects/{p['id']}", json={"style": {**p["style"], "max_words": 1}, "resplit": True}).json()
    assert [len(c["words"]) for c in r["captions"]] == [1] * len(before)


def test_unplayable_video_gets_a_preview_copy_and_rotation_is_respected(tmp_path):
    avi = make_video(tmp_path / "old.avi", "-c:v", "mpeg4", "-c:a", "mp3", size="640x360")
    p = add(avi)
    assert p["status"] == "ready", p["error"]
    saved = projects.load(p["id"])
    assert saved["preview"] == "preview.mp4" and media.probe(projects.folder(p["id"]) / "preview.mp4")["vcodec"] == "h264"
    flat = make_video(tmp_path / "flat.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", size="640x360")
    turned = tmp_path / "turned.mp4"
    subprocess.run([media.ffmpeg(), "-loglevel", "error", "-y", "-display_rotation:v:0", "90", "-i", str(flat),
                    "-c", "copy", str(turned)], check=True)
    p = add(turned)
    assert (p["width"], p["height"]) == (360, 640)


def test_silent_video_explains(tmp_path):
    silent = make_video(tmp_path / "silent.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p", sound=False)
    p = add(silent)
    assert p["status"] == "error" and "no sound" in p["error"]


def test_not_a_video(tmp_path):
    fake = tmp_path / "fake.mp4"
    fake.write_text("not a video")
    assert add(fake)["status"] == "error"
    playlist = tmp_path / "list.mp4"
    playlist.write_text("#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nhttp://example.com/a.ts\n#EXT-X-ENDLIST\n")
    assert add(playlist)["status"] == "error"
    r = client.post("/api/projects/upload", files={"file": ("a.txt", b"x")}, data={"speech": "english", "script": "latin"})
    assert r.status_code == 400
    r = client.post("/api/projects/upload", files={"file": ("a.mp4", b"")}, data={"speech": "english", "script": "latin"})
    assert r.status_code == 400


def test_bad_choices_leave_nothing_behind(clip):
    before = len(projects.every())
    with open(clip, "rb") as f:
        r = client.post("/api/projects/upload", files={"file": ("a.mp4", f)}, data={"speech": "french", "script": "latin"})
    assert r.status_code == 400 and len(projects.every()) == before
    r = client.post("/api/projects/youtube", json={"url": "https://example.com", "speech": "english", "script": "latin"})
    assert r.status_code == 400 and len(projects.every()) == before


def test_redo_in_another_script(clip):
    p = add(clip, "hindi", "native")
    r = client.post(f"/api/projects/{p['id']}/redo", json={"speech": "telugu", "script": "latin"})
    assert r.status_code == 200
    assert jobs.wait(p["id"], 60)
    q = client.get(f"/api/projects/{p['id']}").json()
    assert q["status"] == "ready" and q["captions"][0]["words"][0]["w"] == "namaskaram"


def test_delete(clip):
    pid = add(clip)["id"]
    assert client.delete(f"/api/projects/{pid}").status_code == 200
    assert client.get(f"/api/projects/{pid}").status_code == 404
    assert not (config.PROJECTS / pid).exists()


def test_interrupted_work_is_marked_at_start(clip):
    pid = add(clip)["id"]
    projects.update(pid, status="working")
    projects.recover()
    assert client.get(f"/api/projects/{pid}").json()["status"] == "error"


@pytest.mark.parametrize("pid", ["..", "../../etc", "zzzzzzzzzzzz", "0123456789ab"])
def test_unknown_or_odd_ids(pid):
    assert client.get(f"/api/projects/{pid}").status_code == 404


def test_other_websites_are_refused():
    assert client.get("/api/projects", headers={"Host": "evil.example:7860"}).status_code == 403
    assert client.delete("/api/projects/0123456789ab", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.delete("/api/projects/0123456789ab", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert client.delete("/api/projects/0123456789ab", headers={"Origin": "http://127.0.0.1:7860"}).status_code == 404
    page = client.get("/")
    assert page.headers["cross-origin-embedder-policy"] == "require-corp"


def test_pages_and_files_are_served():
    for path in ("/", "/static/js/app.js", "/static/css/app.css", "/static/vendor/jassub/jassub.js",
                 "/static/vendor/jassub/jassub-worker.wasm", "/fonts/Anton-Regular.ttf", "/favicon.ico"):
        assert client.get(path).status_code == 200, path
    assert client.get("/static/../paluky/config.py").status_code == 404


def test_telugu_and_english_with_a_special_word(clip):
    p = add(clip, "telugu", "mixed")
    assert p["status"] == "ready", p["error"]
    assert p["writing"] == "telugu" and p["style"]["preset"] == "spotlight" and p["style"]["impact"] is True
    keys = [w["w"] for c in p["captions"] for w in c["words"] if w.get("key")]
    assert keys and ("Bebas Neue" in p["ass"] or "Timmana" in p["ass"])
    # what was picked can be asked for again, and nothing is changed by asking
    picked = client.post(f"/api/projects/{p['id']}/pick").json()
    assert picked["by"] == "rules" and picked["keys"]
    ids = {c["id"] for c in p["captions"]}
    assert all(cid in ids and isinstance(word, int) for cid, word in picked["keys"])
    assert client.get(f"/api/projects/{p['id']}").json()["rev"] == p["rev"]
    # choosing a plain look keeps the marks for later, and draws nothing special
    plain = client.put(f"/api/projects/{p['id']}", json={"style": {**p["style"], "impact": False},
                                                         "captions": p["captions"]}).json()
    assert "Bebas" not in plain["ass"] and any(w.get("key") for c in plain["captions"] for w in c["words"])


def test_a_video_saved_by_the_older_version_opens(clip):
    p = add(clip, "english", "latin")
    old = {k: v for k, v in p["style"].items() if not k.startswith("impact")}
    projects.update(p["id"], style={**old, "preset": "pop"}, engine="groq")
    again = client.get(f"/api/projects/{p['id']}")
    assert again.status_code == 200 and again.json()["style"]["impact"] is False
    assert client.post(f"/api/projects/{p['id']}/export").status_code == 200
    assert jobs.wait(p["id"], 120)
    assert client.get(f"/api/projects/{p['id']}").json()["export"]["current"]


def test_nothing_online_is_left():
    assert client.put("/api/settings/groq", json={"key": "x"}).status_code in (404, 405)


def test_only_known_speech_models(clip):
    before = len(projects.every())
    with open(clip, "rb") as f:
        r = client.post("/api/projects/upload", files={"file": ("a.mp4", f)},
                        data={"speech": "english", "script": "latin", "model": "own-000000000000"})
    assert r.status_code == 400 and "list" in r.json()["detail"] and len(projects.every()) == before


def test_a_model_of_your_own(clip, tmp_path):
    mine = tmp_path / "my-whisper"
    mine.mkdir()
    (mine / "config.json").write_text('{"alignment_heads": [[1, 0]], "lang_ids": [1]}')
    for name in ("model.bin", "tokenizer.json", "vocabulary.json"):
        (mine / name).write_text("{}")
    r = client.post("/api/settings/models", json={"source": str(mine)})
    assert r.status_code == 200, r.text
    key = r.json()["key"]
    assert r.json()["models"][key] == {"ready": True, "name": "my-whisper", "download_gb": 0, "own": True,
                                       "source": str(mine.resolve())}
    with open(clip, "rb") as f:
        made = client.post("/api/projects/upload", files={"file": ("a.mp4", f)},
                           data={"speech": "telugu", "script": "mixed", "model": key}).json()
    assert jobs.wait(made["id"], 90)
    assert client.get(f"/api/projects/{made['id']}").json()["model"] == key
    assert client.delete(f"/api/settings/models/{key}").status_code == 200
    assert (mine / "model.bin").is_file()                           # the person's folder is never touched
    assert client.delete("/api/settings/models/english").status_code == 400
    bad = client.post("/api/settings/models", json={"source": "not a model"})
    assert bad.status_code == 400 and "maker/model-name" in bad.json()["detail"]


def test_choosing_a_helper_that_is_not_there(monkeypatch):
    monkeypatch.setenv("PALUKY_OLLAMA_URL", "http://127.0.0.1:9")
    assert client.get("/api/helper").json()["running"] is False
    assert client.put("/api/settings/helper", json={"model": "made-up"}).status_code == 400
    assert client.put("/api/settings/helper", json={"model": ""}).status_code == 200


def test_other_websites_cannot_change_settings():
    r = client.put("/api/settings/helper", json={"model": ""}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    r = client.post("/api/settings/models", json={"source": "a/b"}, headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403
