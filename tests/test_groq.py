"""The optional Groq choice, against a stand-in server on this computer. Nothing here contacts Groq."""
import http.server
import json
import threading

import pytest

from paluky import groq, jobs, projects, speech
from test_app import client, make_video

GOOD = "gsk_test_0123456789abcdefghijklmnop"


class Stand(http.server.BaseHTTPRequestHandler):
    sent = []
    answers = []          # (status, headers, body) used before the normal answer

    def log_message(self, *args):
        pass

    def reply(self, status, body, headers=()):
        data = json.dumps(body).encode()
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        return self.headers.get("Authorization") == f"Bearer {GOOD}"

    def do_GET(self):
        self.reply(200 if self.allowed() else 401, {"data": []})

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        type(self).sent.append(body)
        if not self.allowed():
            return self.reply(401, {"error": {"message": "bad key"}})
        if type(self).answers:
            status, headers, answer = type(self).answers.pop(0)
            return self.reply(status, answer, headers)
        self.reply(200, {"text": " నమస్కారం అందరికీ. వీడియో చూడండి",
                         "words": [{"word": "నమస్కారం", "start": 0.2, "end": 0.9},
                                   {"word": "అందరికీ", "start": 1.0, "end": 1.5},
                                   {"word": "వీడియో", "start": 2.0, "end": 2.5},
                                   {"word": "చూడండి", "start": 2.6, "end": 99}]})


@pytest.fixture
def stand(monkeypatch):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Stand)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(groq, "SITE", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setattr(speech, "fake", lambda: False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    Stand.sent.clear()
    Stand.answers.clear()
    groq.remove_key()
    yield Stand
    groq.remove_key()
    server.shutdown()


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    return make_video(tmp_path_factory.mktemp("g") / "g.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac")


def upload(clip, speech_key="telugu", script="latin", engine="groq"):
    with open(clip, "rb") as f:
        return client.post("/api/projects/upload", files={"file": ("g.mp4", f)},
                           data={"speech": speech_key, "script": script, "engine": engine})


def test_key_is_checked_kept_and_never_shown(stand, clip):
    assert upload(clip).status_code == 400                                  # no key yet
    assert client.put("/api/settings/groq", json={"key": "short"}).status_code == 400
    wrong = client.put("/api/settings/groq", json={"key": "gsk_" + "x" * 30})
    assert wrong.status_code == 400 and not groq.key()
    saved = client.put("/api/settings/groq", json={"key": f"  {GOOD} "})
    assert saved.status_code == 200 and saved.json()["ready"] and saved.json()["ends"] == GOOD[-4:]
    assert GOOD not in saved.text and GOOD not in client.get("/api/config").text
    assert client.delete("/api/settings/groq").json()["ready"] is False


def test_another_website_cannot_set_the_key(stand):
    r = client.put("/api/settings/groq", json={"key": GOOD}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and not groq.key()


def test_captions_through_groq(stand, clip):
    groq.save_key(GOOD)
    stand.answers.append((429, [("retry-after", "0")], {"error": {"message": "slow down"}}))
    made = upload(clip)
    assert made.status_code == 200, made.text
    pid = made.json()["id"]
    assert jobs.wait(pid, 60)
    p = client.get(f"/api/projects/{pid}").json()
    assert p["status"] == "ready", p["error"]
    words = [w for c in p["captions"] for w in c["words"]]
    assert [w["w"] for w in words] == ["namaskaram", "andarikee.", "video", "choodandi"]
    assert words[-1]["e"] <= 4.05                                           # never past the end of the sound
    assert len(stand.sent) == 2                                             # asked again after "slow down"
    body = stand.sent[-1]
    assert b"whisper-large-v3" in body and b"\r\n\r\nte\r\n" in body and b"fLaC" in body
    assert GOOD not in (projects.folder(pid) / "project.json").read_text(encoding="utf-8")
    assert not list(projects.folder(pid).glob("groq-part*"))


def test_choices_groq_does_not_write(stand, clip):
    groq.save_key(GOOD)
    for choice in (("hinglish", "latin"), ("hinglish", "mixed"), ("hindi", "latin")):
        assert upload(clip, *choice).status_code == 400
    assert upload(clip, engine="elsewhere").status_code == 400


@pytest.mark.parametrize("status, headers, expected", [
    (429, [("retry-after", "3600")], "60 min"), (400, [], "error 400")])
def test_groq_problems_are_explained(stand, clip, status, headers, expected):
    groq.save_key(GOOD)
    stand.answers.append((status, headers, {"error": {"message": f"nope {GOOD}"}}))
    pid = upload(clip).json()["id"]
    assert jobs.wait(pid, 60)
    p = client.get(f"/api/projects/{pid}").json()
    assert p["status"] == "error" and expected in p["error"] and GOOD not in p["error"]


def test_full_stops_come_back_from_the_text():
    reply = {"text": "ठीक है। चलो, yes!", "words": [{"word": w, "start": i, "end": i + 0.5}
                                                    for i, w in enumerate(["ठीक", "है", "चलो", "yes"])]}
    assert [w["w"] for w in groq.words_from(reply, 10, 5)] == ["ठीक", "है।", "चलो,", "yes!"]
    only_sentences = {"segments": [{"text": "one two", "start": 0, "end": 1}]}
    assert [(w["w"], w["s"], w["e"]) for w in groq.words_from(only_sentences, 0, 5)] == [("one", 0, 0.5), ("two", 0.5, 1)]
    with pytest.raises(groq.GroqError):
        groq.words_from({"words": [{"nothing": 1}]}, 0, 5)
