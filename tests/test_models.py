"""Getting a model ready and running it, with a tiny made-up Whisper model served from this computer."""
import functools
import http.server
import json
import struct
import threading

import numpy as np
import pytest
from tokenizers import AddedToken, Tokenizer, decoders, models as token_models, pre_tokenizers

from paluky import config, convert, models, worker

D, FFN, MEL, LAYERS = 16, 32, 80, 2
SPECIALS = ["<|endoftext|>", "<|startoftranscript|>", "<|en|>", "<|hi|>", "<|te|>", "<|translate|>",
            "<|transcribe|>", "<|startoflm|>", "<|startofprev|>", "<|nospeech|>", "<|notimestamps|>"]


def word_list() -> Tokenizer:
    letters = sorted(pre_tokenizers.ByteLevel.alphabet())
    tok = Tokenizer(token_models.BPE(vocab={c: i for i, c in enumerate(letters)}, merges=[]))
    tok.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    tok.decoder = decoders.ByteLevel()
    tok.add_special_tokens([AddedToken(t, special=True) for t in SPECIALS])
    return tok


FIRST_TIME = word_list().token_to_id("<|notimestamps|>") + 1
MIXED = FIRST_TIME + 1501
VOCAB = MIXED + 5


def made_up_weights() -> dict:
    rng = np.random.default_rng(1)
    w = {}

    def add(name, *shape):
        w["model." + name] = (rng.standard_normal(shape) * 0.05).astype(np.float32)

    def linear(name, out, inside, bias=True):
        add(name + ".weight", out, inside)
        if bias:
            add(name + ".bias", out)

    def norm(name):
        add(name + ".weight", D)
        add(name + ".bias", D)

    def attention(name):
        for x in ("q", "v", "out"):
            linear(f"{name}.{x}_proj", D, D)
        linear(f"{name}.k_proj", D, D, bias=False)

    for side in ("encoder", "decoder"):
        norm(f"{side}.layer_norm")
        for i in range(LAYERS):
            at = f"{side}.layers.{i}"
            attention(f"{at}.self_attn")
            norm(f"{at}.self_attn_layer_norm")
            if side == "decoder":
                attention(f"{at}.encoder_attn")
                norm(f"{at}.encoder_attn_layer_norm")
            linear(f"{at}.fc1", FFN, D)
            linear(f"{at}.fc2", D, FFN)
            norm(f"{at}.final_layer_norm")
    add("encoder.conv1.weight", D, MEL, 3)
    add("encoder.conv1.bias", D)
    add("encoder.conv2.weight", D, D, 3)
    add("encoder.conv2.bias", D)
    add("encoder.embed_positions.weight", 1500, D)
    add("decoder.embed_positions.weight", 448, D)
    add("decoder.embed_tokens.weight", VOCAB, D)
    return w


def safetensors(weights: dict) -> bytes:
    header, blobs, at = {}, [], 0
    for name, value in weights.items():
        raw = value.tobytes()
        kind = {np.float32: "F32", np.float16: "F16"}[value.dtype.type]
        header[name] = {"dtype": kind, "shape": list(value.shape), "data_offsets": [at, at + len(raw)]}
        blobs.append(raw)
        at += len(raw)
    head = json.dumps(header).encode()
    return struct.pack("<Q", len(head)) + head + b"".join(blobs)


def write_model(folder):
    folder.mkdir(parents=True)
    (folder / "config.json").write_text(json.dumps({
        "model_type": "whisper", "encoder_layers": LAYERS, "decoder_layers": LAYERS, "encoder_attention_heads": 2,
        "decoder_attention_heads": 2, "vocab_size": VOCAB, "num_mel_bins": MEL}))
    (folder / "generation_config.json").write_text(json.dumps({
        "alignment_heads": [[1, 0], [1, 1]], "suppress_tokens": [1, 2], "begin_suppress_tokens": [220, 256],
        "lang_to_id": {"<|en|>": 258, "<|hi|>": 259, "<|te|>": 260}}))
    word_list().save(str(folder / "tokenizer.json"))
    (folder / "added_tokens.json").write_text(json.dumps({"<|mixedcode|>": MIXED}))
    (folder / "model.safetensors").write_bytes(safetensors(made_up_weights()))


class Site(http.server.SimpleHTTPRequestHandler):
    """A small stand-in for the model site that can resume downloads."""
    asked = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.translate_path(self.path)
        wanted = self.headers.get("Range")
        type(self).asked.append((self.path, wanted))
        try:
            data = open(path, "rb").read()
        except OSError:
            self.send_error(404)
            return
        start = int(wanted.split("=")[1].rstrip("-")) if wanted else 0
        self.send_response(206 if wanted else 200)
        self.send_header("Content-Length", str(len(data) - start))
        self.end_headers()
        self.wfile.write(data[start:])


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    root = tmp_path_factory.mktemp("site")
    write_model(root / "someone" / "tiny" / "resolve" / "v1")
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Site, directory=str(root)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield root, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture
def tiny(site, monkeypatch):
    root, address = site
    monkeypatch.setattr(models, "SITE", address)
    monkeypatch.setitem(models.MODELS, "tiny", {
        "name": "Tiny", "maker": "tests", "licence": "none", "repo": "someone/tiny", "revision": "v1",
        "kind": "transformers", "base": "someone/tiny", "download_gb": 0.001})
    import shutil
    for path in config.MODELS.glob("tiny*"):
        shutil.rmtree(path)
    Site.asked.clear()
    return root / "someone" / "tiny" / "resolve" / "v1"


def test_download_resume_convert_and_run(tiny):
    # half of the weights are "already here" from an interrupted run
    work = config.MODELS / "tiny.download"
    work.mkdir(parents=True)
    whole = (tiny / "model.safetensors").read_bytes()
    (work / "model.safetensors.part").write_bytes(whole[:1000])
    assert not models.ready("tiny")
    folder = models.install("tiny")
    assert models.ready("tiny") and not work.exists()
    assert ("/someone/tiny/resolve/v1/model.safetensors", "bytes=1000-") in Site.asked
    assert "Tiny by tests" in (folder / "SOURCE.txt").read_text()

    vocabulary = json.loads((folder / "vocabulary.json").read_text(encoding="utf-8"))
    assert len(vocabulary) == VOCAB
    assert vocabulary[FIRST_TIME] == "<|0.00|>" and vocabulary[FIRST_TIME + 1500] == "<|30.00|>"
    assert vocabulary[MIXED] == "<|mixedcode|>"
    assert Tokenizer.from_file(str(folder / "tokenizer.json")).token_to_id("<|mixedcode|>") == MIXED
    settings = json.loads((folder / "config.json").read_text())
    assert settings["alignment_heads"] == [[1, 0], [1, 1]] and MIXED in settings["suppress_ids"]

    from faster_whisper import WhisperModel
    model = WhisperModel(str(folder), device="cpu", compute_type="int8")
    noise = (np.random.default_rng(0).standard_normal(16000) * 0.1).astype(np.float32)
    segments, _ = model.transcribe(noise, language="en", beam_size=1, temperature=0.0, word_timestamps=True,
                                   max_new_tokens=8)
    list(segments)


def test_a_damaged_download_is_thrown_away(tiny):
    good = (tiny / "model.safetensors").read_bytes()
    (tiny / "model.safetensors").write_bytes(good[:-5000])
    try:
        with pytest.raises(models.ModelError, match="prepared"):
            models.install("tiny")
        assert not models.ready("tiny") and not (config.MODELS / "tiny.download").exists()
    finally:
        (tiny / "model.safetensors").write_bytes(good)


def test_weights_in_every_precision(tmp_path):
    values = np.array([[1.0, -2.5], [0.25, 100.0]], np.float32)
    brain = (values.view(np.uint32) >> 16).astype(np.uint16)           # bfloat16 keeps the top half
    header = {"a": {"dtype": "BF16", "shape": [2, 2], "data_offsets": [0, 8]}}
    head = json.dumps(header).encode()
    path = tmp_path / "x.safetensors"
    path.write_bytes(struct.pack("<Q", len(head)) + head + brain.tobytes())
    assert np.array_equal(convert.read_weights(path)["a"], values.astype(np.float16))
    path.write_bytes(b"garbage")
    with pytest.raises(ValueError):
        convert.read_weights(path)


def test_long_recordings_are_cut_where_it_is_quiet():
    rate = worker.RATE
    audio = (np.random.default_rng(0).integers(-3000, 3000, rate * 130)).astype(np.int16)
    audio[rate * 57:rate * 59] = 0
    parts = list(worker.pieces(audio, piece=60, search=10))
    assert 57 * rate <= parts[1][0] <= 59 * rate
    assert np.array_equal(np.concatenate([p for _s, p in parts]), audio)
    assert all(parts[i][0] + len(parts[i][1]) == parts[i + 1][0] for i in range(len(parts) - 1))


def test_mixed_script_mark_follows_the_language():
    from faster_whisper.tokenizer import Tokenizer as Whisper
    original = Whisper.sot_sequence
    try:
        worker.use_mixed_script(Whisper)
        tok = word_list()
        tok.add_special_tokens([AddedToken("<|mixedcode|>", special=True)])
        opening = Whisper(tok, True, task="transcribe", language="hi").sot_sequence
        assert [tok.id_to_token(i) for i in opening] == [
            "<|startoftranscript|>", "<|hi|>", "<|mixedcode|>", "<|transcribe|>"]
        with pytest.raises(RuntimeError):
            Whisper(word_list(), True, task="transcribe", language="hi").sot_sequence
    finally:
        Whisper.sot_sequence = original


def test_graphics_card_plan():
    from paluky import hardware
    assert hardware.plan({"cuda": True, "vram_gb": 8.0})[0] == ("cuda", "float16")
    assert hardware.plan({"cuda": True, "vram_gb": 4.0})[0] == ("cuda", "int8_float16")
    assert hardware.plan({"cuda": True, "vram_gb": 2.0}) == [("cpu", "int8")]
    assert hardware.plan({"cuda": False, "vram_gb": 8.0}) == [("cpu", "int8")]
