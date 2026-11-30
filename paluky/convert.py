"""Rewrites a Whisper model published for Transformers (.safetensors files) into the form faster-whisper reads
(CTranslate2). CTranslate2's own converter needs PyTorch and Transformers, a very large install used once, so the
same steps are done here with numpy: read each weight, put it in its place, save at 16-bit precision. Nothing is
retrained.

    python -m paluky.convert <downloaded folder> <new folder>
"""
import json
import re
import struct
import sys
from pathlib import Path

import numpy as np

BAD_FILES = 2                    # exit code: the downloaded files are no good
BEGIN_SUPPRESS = [220, 50257]    # a clip's text never starts with a space or "end of text"
TIME_MARKS = 1501               # <|0.00|> to <|30.00|>

# Which attention heads line words up with the sound, by (decoder layers, heads). OpenAI's own lists, used when a
# model doesn't name its own.
ALIGNMENT_HEADS = {
    (4, 20): [[2, 4], [2, 11], [3, 3], [3, 6], [3, 11], [3, 14]],                                  # large-v3-turbo
    (32, 20): [[7, 0], [10, 17], [12, 18], [13, 12], [16, 1], [17, 14], [19, 11], [21, 4], [24, 1], [25, 6]],  # large-v3
    (24, 16): [[13, 15], [15, 4], [15, 15], [16, 1], [20, 0], [23, 4]],                             # medium
}


def read_weights(path) -> dict:
    """{name: 16-bit array} from a .safetensors file: 8 bytes giving the header's length, a JSON header that says
    where each weight is, then the numbers themselves. Only numbers are read; the file cannot run anything."""
    path = Path(path)
    size = path.stat().st_size
    out = {}
    with open(path, "rb") as f:
        first = f.read(8)
        n = struct.unpack("<Q", first)[0] if len(first) == 8 else 0
        if not 2 <= n <= min(size - 8, 100_000_000):
            raise ValueError(f"{path.name} is not a model file, or it is damaged.")
        header = json.loads(f.read(n))
        start = 8 + n
        for name, info in header.items():
            if name == "__metadata__":
                continue
            a, b = info["data_offsets"]
            if not 0 <= a <= b <= size - start:
                raise ValueError(f"{path.name} is incomplete or damaged.")
            kind = info["dtype"]
            if kind not in ("F16", "F32", "BF16"):
                continue                          # whole numbers (counters) are not weights
            f.seek(start + a)
            raw = f.read(b - a)
            if kind == "F16":
                arr = np.frombuffer(raw, "<f2")
            elif kind == "F32":
                arr = np.frombuffer(raw, "<f4").astype(np.float16)
            else:                                 # numpy has no bfloat16: it is the top half of a 32-bit number
                arr = (np.frombuffer(raw, "<u2").astype(np.uint32) << 16).view(np.float32).astype(np.float16)
            out[name.removeprefix("model.")] = arr.reshape(info["shape"])
    return out


def _read_json(path) -> dict:
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _spare_name(i: int, first_time: int) -> str:
    """The name for an id the word list doesn't cover: a time mark (0.00 to 30.00) or an unused place."""
    at = i - first_time
    return "<|%.2f|>" % (at * 0.02) if 0 <= at < TIME_MARKS else f"<|unused_{i}|>"


def _first_time(tok) -> int:
    last = tok.token_to_id("<|notimestamps|>")
    if last is None:
        raise ValueError("The model's word list isn't a Whisper word list.")
    return last + 1


def tokenizer_for(source: Path):
    """The model's word list. Extra tokens listed beside it (such as Tara's mixed-script mark) are added if the
    main file doesn't carry them, with the places before them filled so that each keeps its own number."""
    from tokenizers import AddedToken, Tokenizer
    tok = Tokenizer.from_file(str(source / "tokenizer.json"))
    extra = _read_json(source / "added_tokens.json")
    missing = sorted((i, t) for t, i in extra.items() if tok.token_to_id(t) is None)
    for wanted, token in missing:
        size = tok.get_vocab_size(with_added_tokens=True)
        if not size <= wanted <= size + 5000:
            continue
        first = _first_time(tok)
        filler = [_spare_name(i, first) for i in range(size, wanted)]
        tok.add_special_tokens([AddedToken(t, special=True) for t in [*filler, token]])
    return tok


def vocabulary(tok, size: int) -> tuple:
    """Every token the model can write, in order, and the ids it must never write (padding and special marks that
    sit after the time marks)."""
    first = _first_time(tok)
    known = {i: t for t, i in tok.get_vocab(with_added_tokens=True).items() if i < size}
    if any(i not in known for i in range(min(first, size))):
        raise ValueError("The model's word list has gaps in it.")
    tokens = [known[i] if i in known else _spare_name(i, first) for i in range(size)]
    return tokens, list(range(first + TIME_MARKS, size))


def _place(spec, weights: dict, enc_layers: int, dec_layers: int):
    """Puts every weight where CTranslate2 expects it."""
    def need(name):
        if name not in weights:
            raise ValueError(f"The model file is missing the part {name}.")
        return weights[name]

    def linear(part, name):
        part.weight = need(name + ".weight")
        if name + ".bias" in weights:
            part.bias = weights[name + ".bias"]

    def norm(part, name):
        part.gamma = need(name + ".weight")
        part.beta = need(name + ".bias")

    def joined(part, names):                      # queries, keys and values are kept as one block
        blocks = [need(n + ".weight") for n in names]
        part.weight = np.concatenate(blocks)
        if any(n + ".bias" in weights for n in names):
            part.bias = np.concatenate([weights[n + ".bias"] if n + ".bias" in weights
                                        else np.zeros(blk.shape[0], blk.dtype) for n, blk in zip(names, blocks)])

    def self_attention(part, at):
        joined(part.linear[0], [f"{at}.self_attn.{x}_proj" for x in "qkv"])
        linear(part.linear[-1], f"{at}.self_attn.out_proj")
        norm(part.layer_norm, f"{at}.self_attn_layer_norm")

    def feed_forward(part, at):
        linear(part.linear_0, f"{at}.fc1")
        linear(part.linear_1, f"{at}.fc2")
        norm(part.layer_norm, f"{at}.final_layer_norm")

    enc, dec = spec.encoder, spec.decoder
    linear(enc.conv1, "encoder.conv1")
    linear(enc.conv2, "encoder.conv2")
    enc.position_encodings.encodings = need("encoder.embed_positions.weight")
    norm(enc.layer_norm, "encoder.layer_norm")
    for i in range(enc_layers):
        at = f"encoder.layers.{i}"
        self_attention(enc.layer[i].self_attention, at)
        feed_forward(enc.layer[i].ffn, at)

    dec.embeddings.weight = need("decoder.embed_tokens.weight")
    dec.position_encodings.encodings = need("decoder.embed_positions.weight")
    norm(dec.layer_norm, "decoder.layer_norm")
    for i in range(dec_layers):
        at = f"decoder.layers.{i}"
        layer = dec.layer[i]
        self_attention(layer.self_attention, at)
        joined(layer.attention.linear[0], [f"{at}.encoder_attn.q_proj"])
        joined(layer.attention.linear[1], [f"{at}.encoder_attn.k_proj", f"{at}.encoder_attn.v_proj"])
        linear(layer.attention.linear[-1], f"{at}.encoder_attn.out_proj")
        norm(layer.attention.layer_norm, f"{at}.encoder_attn_layer_norm")
        feed_forward(layer.ffn, at)
    # the output layer is usually the word embeddings used backwards, and then isn't stored twice
    dec.projection.weight = weights.get("proj_out.weight", weights["decoder.embed_tokens.weight"])


def convert(source, out) -> None:
    """source: a folder with config.json, the .safetensors file(s), tokenizer.json and, if the model has one,
    generation_config.json. out: a new folder, written with everything faster-whisper needs."""
    from ctranslate2.specs import whisper_spec
    source, out = Path(source), Path(out)
    config, gen = _read_json(source / "config.json"), _read_json(source / "generation_config.json")
    if config.get("model_type") != "whisper":
        raise ValueError("The downloaded model is not a Whisper model.")
    files = sorted(source.glob("*.safetensors"))
    if not files:
        raise ValueError("The model's weight files are missing.")
    weights = {}
    for f in files:
        weights.update(read_weights(f))
    enc_layers, dec_layers = config["encoder_layers"], config["decoder_layers"]
    dec_heads = config["decoder_attention_heads"]
    spec = whisper_spec.WhisperSpec(enc_layers, config["encoder_attention_heads"], dec_layers, dec_heads)
    _place(spec, weights, enc_layers, dec_layers)

    tok = tokenizer_for(source)
    tokens, never = vocabulary(tok, config["vocab_size"])
    spec.register_vocabulary(tokens)
    heads = (gen.get("alignment_heads") or ALIGNMENT_HEADS.get((dec_layers, dec_heads))
             or [[l, h] for l in range(dec_layers // 2, dec_layers) for h in range(dec_heads)])
    spec.config.alignment_heads = heads
    suppress = gen.get("suppress_tokens") or config.get("suppress_tokens") or []
    spec.config.suppress_ids = sorted(set(suppress) | set(never))
    spec.config.suppress_ids_begin = gen.get("begin_suppress_tokens") or config.get("begin_suppress_tokens") or BEGIN_SUPPRESS
    spec.config.lang_ids = (sorted(gen["lang_to_id"].values()) if gen.get("lang_to_id") else
                            [i for i, t in enumerate(tokens) if re.fullmatch(r"<\|[a-z]{2,3}\|>", t)])
    spec.validate()
    spec.optimize("float16")
    out.mkdir(parents=True, exist_ok=True)
    spec.save(str(out))
    tok.save(str(out / "tokenizer.json"))
    (out / "preprocessor_config.json").write_text(json.dumps(
        {"feature_size": config.get("num_mel_bins", 80), "sampling_rate": 16000, "hop_length": 160,
         "chunk_length": 30, "n_fft": 400}), encoding="utf-8")


def main(argv) -> int:
    try:
        convert(argv[0], argv[1])
    except (ValueError, KeyError) as e:           # a part missing or damaged
        print(f"The downloaded model can't be used: {e}", file=sys.stderr)
        return BAD_FILES
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
