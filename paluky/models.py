"""The speech models: where each one comes from, and getting it onto this computer.

Each is downloaded once, from its makers' own page on Hugging Face, the first time a language needs it. A download
that is cut off carries on where it stopped. To get one ahead of time:

    python -m paluky.models english hinglish tara telugu
"""
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from . import config

SITE = os.environ.get("PALUKY_MODEL_SITE", "https://huggingface.co").rstrip("/")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
READY = ("model.bin", "config.json", "tokenizer.json", "preprocessor_config.json")
WAIT = 60

# kind "ct2": already in faster-whisper's form. kind "transformers": rewritten here after download.
# "download_gb" is only used to warn about disk space; the screen shows the real size while downloading.
MODELS = {
    "english": {
        "name": "Whisper large-v3-turbo", "maker": "OpenAI (converted by Mobius Labs)", "licence": "MIT",
        "repo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo", "revision": "main", "kind": "ct2", "download_gb": 1.7},
    "hinglish": {
        "name": "Whisper-Hindi2Hinglish-Apex", "maker": "Oriserve", "licence": "Apache-2.0",
        "repo": "Oriserve/Whisper-Hindi2Hinglish-Apex", "revision": "f3214eed20b4e4d4144e739982d911f87b9cb223",
        "kind": "transformers", "base": "openai/whisper-large-v3-turbo", "download_gb": 3.3},
    "tara": {
        "name": "Tara", "maker": "Trelis Research", "licence": "Apache-2.0",
        "repo": "Trelis/tara", "revision": "4dd4782d65ed8c9690b52478e4419d577fff40be",
        "kind": "transformers", "base": "openai/whisper-large-v3", "download_gb": 6.3},
    "telugu": {
        "name": "Whisper large-v3 Vaani Telugu", "maker": "ARTPARK-IISc", "licence": "see the model's page",
        "repo": "ARTPARK-IISc/whisper-large-v3-vaani-telugu", "revision": "main",
        "kind": "transformers", "base": "openai/whisper-large-v3", "download_gb": 6.3},
}


class ModelError(RuntimeError):
    pass


def folder(key: str) -> Path:
    return config.MODELS / key


def ready(key: str) -> bool:
    return all((folder(key) / n).is_file() for n in READY)


def status() -> dict:
    return {k: {"ready": ready(k), "name": m["name"], "download_gb": m["download_gb"]} for k, m in MODELS.items()}


def _address(repo: str, revision: str, name: str) -> str:
    return f"{SITE}/{repo}/resolve/{revision}/{name}"


def _get(url: str, dest: Path, progress=None, optional=False, stop=None) -> bool:
    """One file, resumed if part of it is already here. False for an optional file that doesn't exist."""
    if dest.is_file():
        return True
    part = dest.with_name(dest.name + ".part")
    have = part.stat().st_size if part.is_file() else 0
    headers = {"User-Agent": "Paluky", **({"Range": f"bytes={have}-"} if have else {})}
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=WAIT)
    except urllib.error.HTTPError as e:
        if e.code == 404 and optional:
            return False
        if e.code == 416 and have:            # the part on disk doesn't fit the file any more: start it again
            part.unlink()
            return _get(url, dest, progress, optional, stop)
        if e.code in (401, 403):
            raise ModelError("The model's page asks for permission. Open it on huggingface.co to see why.") from None
        raise ModelError(f"The download failed (error {e.code}).") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"Model download: {e}", file=sys.stderr)
        raise ModelError("Couldn't reach huggingface.co. Check your internet connection and try again.") from None
    with r:
        resumed = bool(have) and r.status == 206
        got = have if resumed else 0
        length = int(r.headers.get("Content-Length") or 0)
        total = got + length if length else 0
        try:
            with open(part, "ab" if resumed else "wb") as f:
                while chunk := r.read(1 << 20):
                    if stop and stop():
                        raise ModelError("Stopped.")
                    f.write(chunk)
                    got += len(chunk)
                    if progress:
                        progress(got, total)
        except (TimeoutError, ConnectionError) as e:
            print(f"Model download: {e}", file=sys.stderr)
            raise ModelError("The download was cut off. Try again and it carries on where it stopped.") from None
    if total and got < total:
        raise ModelError("The download stopped early. Try again and it carries on from there.")
    part.replace(dest)
    return True


def _weights(m: dict, work: Path, progress, stop) -> None:
    """model.safetensors, or the numbered parts when a model is published in several."""
    def at(name):
        return _address(m["repo"], m["revision"], name)

    if _get(at("model.safetensors"), work / "model.safetensors", progress, optional=True, stop=stop):
        return
    index = work / "index.json"
    if not _get(at("model.safetensors.index.json"), index, optional=True, stop=stop):
        raise ModelError("The model's weight files weren't found on its page.")
    names = sorted(set(json.loads(index.read_text(encoding="utf-8"))["weight_map"].values()))
    for i, name in enumerate(names):
        if Path(name).name != name or not name.endswith(".safetensors"):
            raise ModelError("The model's list of files isn't usable.")
        _get(at(name), work / name,
             lambda got, total, i=i: progress and progress((i + (got / total if total else 0)) * 1e9, len(names) * 1e9),
             stop=stop)


def _convert(source: Path, out: Path) -> None:
    """Rewritten in a process of its own, so the memory it takes is given back as soon as it ends."""
    from .convert import BAD_FILES
    r = subprocess.run([sys.executable, "-m", "paluky.convert", str(source), str(out)], cwd=config.ROOT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"}, creationflags=NO_WINDOW)
    if r.returncode == 0:
        return
    why = (r.stderr.strip().splitlines() or [f"it stopped with code {r.returncode}"])[-1][:300]
    if r.returncode == BAD_FILES:
        shutil.rmtree(source, ignore_errors=True)          # a bad download is not worth keeping
    raise ModelError(f"The model couldn't be prepared: {why}")


def install(key: str, say=lambda percent, text: None, stop=None) -> Path:
    """Download (and convert if needed). The model's folder appears only when the whole model is there."""
    m = MODELS[key]
    final = folder(key)
    if ready(key):
        return final
    work = final.with_name(final.name + ".download")
    made = final.with_name(final.name + ".preparing")
    work.mkdir(parents=True, exist_ok=True)
    started = any(work.iterdir())
    need = m["download_gb"] * (1.7 if m["kind"] == "transformers" else 1.1)
    free = shutil.disk_usage(work).free / 1e9
    if free < need and not started:
        raise ModelError(f"This language needs about {need:.0f} GB of free disk space and the drive has {free:.1f} GB.")

    def progress(got, total):
        if total >= 50_000_000:                      # only the large files are worth a progress bar
            size = f"{got / 1e9:.1f} of {total / 1e9:.1f} GB" if total != 1e9 * round(total / 1e9) else ""
            say(min(1.0, got / total), f"Downloading the speech model, first time only. {size}".strip())

    def at(name):
        return _address(m["repo"], m["revision"], name)

    say(0.0, "Downloading the speech model, first time only.")
    _get(at("config.json"), work / "config.json", stop=stop)
    if m["kind"] == "ct2":
        _get(at("tokenizer.json"), work / "tokenizer.json", stop=stop)
        _get(at("preprocessor_config.json"), work / "preprocessor_config.json", stop=stop)
        if not _get(at("vocabulary.json"), work / "vocabulary.json", optional=True, stop=stop):
            _get(at("vocabulary.txt"), work / "vocabulary.txt", stop=stop)
        _get(at("model.bin"), work / "model.bin", progress, stop=stop)
        shutil.rmtree(final, ignore_errors=True)
        work.rename(final)
    else:
        _get(at("generation_config.json"), work / "generation_config.json", optional=True, stop=stop)
        _get(at("added_tokens.json"), work / "added_tokens.json", optional=True, stop=stop)
        if not _get(at("tokenizer.json"), work / "tokenizer.json", optional=True, stop=stop):
            _get(_address(m["base"], "main", "tokenizer.json"), work / "tokenizer.json", stop=stop)
        _weights(m, work, progress, stop)
        say(1.0, "Preparing the speech model (a few minutes, first time only).")
        shutil.rmtree(made, ignore_errors=True)
        try:
            _convert(work, made)
            (made / "SOURCE.txt").write_text(
                f"{m['name']} by {m['maker']}. Licence: {m['licence']}.\n"
                f"https://huggingface.co/{m['repo']}  (version {m['revision']})\n"
                "Changed by Paluky only in file format: converted to CTranslate2, 16-bit weights.\n", encoding="utf-8")
            shutil.rmtree(final, ignore_errors=True)
            made.rename(final)
        finally:
            shutil.rmtree(made, ignore_errors=True)
        shutil.rmtree(work, ignore_errors=True)
    if not ready(key):
        raise ModelError("The model is incomplete after download.")
    return final


def main(argv) -> int:
    keys = argv or ["english"]
    for key in keys:
        if key not in MODELS:
            print(f"Unknown model '{key}'. Choose from: {', '.join(MODELS)}")
            return 1
        last = [-1]

        def say(percent, text, last=last):
            step = int(percent * 20)
            if step != last[0]:
                last[0] = step
                print(f"  {key}: {percent:.0%}  {text}", flush=True)

        try:
            install(key, say)
        except ModelError as e:
            print(f"  {e}")
            return 1
        print(f"  {key}: ready in {folder(key)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
