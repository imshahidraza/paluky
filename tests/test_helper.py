"""The AI helper (a stand-in for Ollama), the choice of special words, and the repair of mixed-up letters."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from paluky import captions, impact, letters, ollama, settings


class Stand(BaseHTTPRequestHandler):
    """Answers like Ollama. `reply` decides what the chat says; `asked` keeps what was sent."""
    asked = []
    reply = staticmethod(lambda body: {})
    redirect = None
    no_thinking = False

    def log_message(self, *args):
        pass

    def send(self, body, status=200):
        data = json.dumps(body).encode()
        self.send_response(status)
        if status == 302:
            self.send_header("Location", type(self).redirect)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if type(self).redirect:
            return self.send({}, 302)
        self.send({"models": [
            {"name": "small:4b", "size": 2_600_000_000, "details": {"family": "qwen"}},
            {"name": "away:cloud", "size": 1}, {"name": "far:120b-cloud", "size": 1},
            {"name": "proxy:1b", "size": 1, "remote_host": "https://elsewhere"},
            {"name": "proxy:2b", "size": 1, "remote_model": "x"},
            {"name": "nomic-embed-text", "size": 1}, {"name": "mini", "size": 1, "details": {"family": "bert"}}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).asked.append((self.path, body))
        if self.path == "/api/generate":
            return self.send({})
        if type(self).no_thinking and "think" in body:
            return self.send({"error": "this model does not support thinking"}, 400)
        said = type(self).reply(body)
        self.send({"message": {"content": said if isinstance(said, str) else json.dumps(said)}})


@pytest.fixture
def helper(monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stand)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("PALUKY_OLLAMA_URL", f"http://127.0.0.1:{server.server_port}")
    Stand.asked, Stand.reply, Stand.redirect, Stand.no_thinking = [], staticmethod(lambda body: {}), None, False
    yield Stand
    settings.put("helper", "")
    server.shutdown()
    server.server_close()


def says(answer):
    return staticmethod(lambda body: answer)


# ---------- talking to Ollama ----------
def test_only_models_that_run_here_are_offered(helper):
    assert ollama.models() == [{"name": "small:4b", "gb": 2.6}]
    assert ollama.status()["running"] is True


def test_choosing(helper):
    ollama.choose("small:4b")
    assert ollama.chosen() == "small:4b"
    for name in ("away:cloud", "made-up"):
        with pytest.raises(ollama.HelperError):
            ollama.choose(name)
    ollama.choose("")
    assert ollama.chosen() == ""


def test_a_model_that_would_run_elsewhere_is_never_asked(helper):
    with pytest.raises(ollama.HelperError):
        ollama.ask("proxy:1b", "task", "words", {})
    assert not helper.asked


@pytest.mark.parametrize("address", ["http://example.com:11434", "https://127.0.0.1:11434",
                                     "http://127.0.0.1.example.com", "file:///etc/passwd", "http://me@10.0.0.2"])
def test_only_this_computer(monkeypatch, address):
    monkeypatch.setenv("PALUKY_OLLAMA_URL", address)
    with pytest.raises(ollama.HelperError, match="this computer"):
        ollama.models()
    assert ollama.status()["running"] is False


def test_redirects_are_not_followed(helper):
    helper.redirect = "http://example.com/api/tags"
    with pytest.raises(ollama.HelperError):
        ollama.models()


def test_models_without_a_thinking_switch(helper):
    helper.no_thinking, helper.reply = True, says({"ok": 1})
    assert ollama.ask("small:4b", "t", "m", {}) == {"ok": 1}
    assert "think" not in helper.asked[-1][1]


def test_an_answer_that_is_not_data(helper):
    helper.reply = says("Sure! Here you go.")
    with pytest.raises(ollama.HelperError, match="usable"):
        ollama.ask("small:4b", "t", "m", {})


def test_the_old_key_is_removed(tmp_path):
    settings.put("groq_key", "not-a-real-key")
    settings.put("helper", "")
    settings.forget_old()
    assert "groq_key" not in settings.load() and "helper" in settings.load()


# ---------- which words are special ----------
def caption(n, text, gap=2.5):
    start = n * gap
    ws = [{"w": w, "s": start + i * 0.3, "e": start + i * 0.3 + 0.28} for i, w in enumerate(text.split())]
    return {"id": f"c{n}", "s": start, "e": start + gap, "words": ws}


def talk(count=40):
    texts = ["this is the thing", "we never give up", "and then you see", "it costs 500 rupees",
             "so that is how", "a huge secret today", "you can do it", "the biggest mistake ever"]
    return [caption(i, texts[i % len(texts)]) for i in range(count)]


@pytest.mark.parametrize("often, share", [("rare", 8), ("normal", 5), ("often", 3)])
def test_only_main_lines_get_a_special_word(often, share):
    made = talk(60)
    chosen = impact.pick(made, often)
    assert 0 < len(chosen) <= -(-60 // share)
    at = sorted(chosen)
    assert all(b - a >= 2 for a, b in zip(at, at[1:]))
    for line, word in chosen.items():
        assert impact.bare(made[line]["words"][word]["w"]) not in impact.PLAIN


def test_numbers_and_strong_words_win():
    made = [caption(0, "it costs 500 only"), caption(1, "and so on"), caption(2, "ఇది పెద్ద రహస్యం")]
    chosen = impact.pick(made, "often")
    assert made[0]["words"][chosen[0]]["w"] == "500"


def test_nothing_worth_showing():
    assert impact.pick([caption(0, "and so it is"), caption(1, "to be or")]) == {}
    assert impact.pick([]) == {}


def test_helper_choice_is_checked(helper):
    made = talk(10)
    helper.reply = says({"picks": [
        {"line": 99, "word": "never"}, {"line": "2", "word": "never"}, {"line": 1, "word": "the"},
        {"line": 2, "word": "NEVER"}, {"line": 3, "word": "see"}, {"line": 4, "word": "made-up"},
        {"line": 6, "word": "secret"}, "nonsense", {"line": 10, "word": "do"}]})
    chosen, note = impact.choose(made, "normal", "small:4b")
    assert note == "" and chosen == {1: 1, 5: 2}
    assert helper.asked[-1] == ("/api/generate", {"model": "small:4b", "keep_alive": 0})     # memory given back


def test_rules_take_over_when_the_helper_fails(helper):
    helper.reply = says("no idea")
    chosen, note = impact.choose(talk(10), "normal", "small:4b")
    assert chosen and "own rules" in note


def test_marks_replace_old_ones_and_survive_checking():
    made = talk(6)
    made[0]["words"][0]["key"] = True
    impact.mark(made, {0: 2, 3: 1})
    assert [w.get("key", False) for w in made[0]["words"]] == [False, False, True, False]
    checked = captions.check(made, 100)
    assert [i for i, w in enumerate(checked[3]["words"]) if w.get("key")] == [1]


def test_one_special_word_in_a_line():
    ws = [{"w": "a", "s": 0, "e": 1, "key": True}, {"w": "b", "s": 1, "e": 2, "key": True}]
    assert sum(bool(w.get("key")) for w in captions.split(ws, 4)[0]["words"]) == 1
    odd = captions.check([{"id": "x", "s": 0, "e": 2, "words": [{"w": "a", "s": 0, "e": 1, "key": "yes"}]}], 5)
    assert "key" not in odd[0]["words"][0]


# ---------- each word in its own letters ----------
@pytest.mark.parametrize("heard, written", [
    ("వీడియో", "video"), ("వీడియోలో", "videoలో"), ("ఛానల్‌ని", "channelని"), ("క్లాసులో", "classలో"),
    ("సబ్‌స్క్రైబ్,", "subscribe,"), ("(లైక్)", "(like)"), ("chala", "చాలా"), ("Bagundi!", "బాగుంది!"),
    ("ఉన్నారు", "ఉన్నారు"), ("సినిమా", "సినిమా"), ("super", "super"), ("hello", "hello"), ("2024", "2024"),
    ("...", "..."),
])
def test_listed_words(heard, written):
    assert letters.repair_word(heard) == written


def test_repair_keeps_times():
    out = letters.repair([{"w": "వీడియో", "s": 1.0, "e": 2.0}])
    assert out == [{"w": "video", "s": 1.0, "e": 2.0}]


@pytest.mark.parametrize("old, new, accepted", [
    ("ఇంజినీర్", "engineer", True), ("మేనేజర్", "manager", True), ("manchi", "మంచి", True),
    ("బాగుంది", "good", False),                    # a translation
    ("నీరు", "water", False), ("manchi", "good", False), ("ఇంజినీర్", "engineer today", False),
    ("ఇంజినీర్", "", False), ("video", "movie", False), ("500", "five", False),
])
def test_the_helper_may_change_letters_only(old, new, accepted):
    assert (letters.accept(old, new) is not None) is accepted


def test_helper_repair(helper):
    helper.reply = says({"changes": [{"n": 1, "word": "engineer"}, {"n": 2, "word": "good"}, {"n": 9, "word": "x"},
                                     {"n": "2", "word": "y"}]})
    heard = [{"w": "ఇంజినీర్.", "s": 0, "e": 1}, {"w": "బాగుంది", "s": 1, "e": 2}]
    out = letters.repair_with_ai(heard, "small:4b")
    assert [w["w"] for w in out] == ["engineer.", "బాగుంది"] and heard[0]["w"] == "ఇంజినీర్."
