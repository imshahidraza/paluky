"""The speech models: the ones Paluky suggests, the ones the person adds, and getting them onto this computer.

Each is downloaded once, from its makers' own page on Hugging Face, the first time it is needed. A download that is
cut off carries on where it stopped. To get one ahead of time:

    python -m paluky.models english hinglish tara telugu

A person can add any other Whisper speech model, by its name on huggingface.co or as a folder already on this
computer. It runs here like the suggested ones.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from . import config, settings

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


_REPO = re.compile(r"[A-Za-z0-9][\w.-]{0,95}/[A-Za-z0-9][\w.-]{0,95}")
_OWN = re.compile(r"own-[0-9a-f]{12}")


def own() -> dict:
    """The models the person added."""
    saved = settings.get("own_models", {})
    return {k: m for k, m in saved.items() if _OWN.fullmatch(k) and isinstance(m, dict)} if isinstance(saved, dict) else {}


def find(key: str) -> dict:
    m = MODELS.get(key) or own().get(key)
    if not m:
        raise ModelError("That speech model isn't on Paluky's list any more. Choose another.")
    return m


def folder(key: str) -> Path:
    m = MODELS.get(key) or own().get(key) or {}
    if m.get("kind") == "here":                     # the person's own folder, used where it is
        return Path(m["path"])
    return config.MODELS / key


def ready(key: str) -> bool:
    m = MODELS.get(key) or own().get(key) or {}
    if m.get("kind") == "here":
        return _usable_as_is(Path(m["path"]))
    return all((folder(key) / n).is_file() for n in READY)


def status() -> dict:
    return {k: {"ready": ready(k), "name": m["name"], "download_gb": m["download_gb"], "own": k not in MODELS,
                "source": m.get("repo") or m.get("path", "")} for k, m in {**MODELS, **own()}.items()}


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


# ---------- a model the person adds ----------
def _usable_as_is(path: Path) -> bool:
    """A folder already in the speech engine's own form."""
    return (all((path / n).is_file() for n in ("model.bin", "config.json", "tokenizer.json"))
            and ((path / "vocabulary.json").is_file() or (path / "vocabulary.txt").is_file()))


def _read_config(raw: bytes) -> dict:
    try:
        found = json.loads(raw)
    except ValueError:
        found = None
    if not isinstance(found, dict):
        raise ModelError("That model's description file can't be read.")
    return found


def _form_of(settings_file: dict) -> str:
    """"transformers" or "ct2" from a model's config.json. ModelError if it isn't a Whisper speech model."""
    kind = settings_file.get("model_type")
    if kind == "whisper":
        return "transformers"
    if kind is None and ("alignment_heads" in settings_file or "lang_ids" in settings_file):
        return "ct2"
    raise ModelError("That isn't a Whisper speech model. Paluky can only listen with Whisper models.")


def _base_for(settings_file: dict) -> str:
    """Where to get the word list, for a model published without one."""
    size = settings_file.get("vocab_size") or 0
    if size == 51864:
        return "openai/whisper-tiny.en"
    return "openai/whisper-large-v3" if size >= 51866 else "openai/whisper-large-v2"


def _look(url: str):
    """The size of a file on the model site without downloading it, or None if it isn't there."""
    request = urllib.request.Request(url, headers={"User-Agent": "Paluky", "Range": "bytes=0-0"})
    try:
        with urllib.request.urlopen(request, timeout=WAIT) as r:
            span = r.headers.get("Content-Range", "")
            total = span.rsplit("/", 1)[-1] if "/" in span else r.headers.get("Content-Length", "0")
            return int(total) if str(total).isdigit() else 0
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        if e.code in (401, 403):
            raise ModelError("That model's page asks for permission, so Paluky can't download it.") from None
        raise ModelError(f"huggingface.co answered with error {e.code}.") from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        print(f"Model check: {e}", file=sys.stderr)
        raise ModelError("Couldn't reach huggingface.co. Check your internet connection and try again.") from None


def _from_site(repo: str) -> dict:
    url = _address(repo, "main", "config.json")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Paluky"}), timeout=WAIT) as r:
            raw = r.read(1_000_000)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise ModelError("No public model by that name. It may be private or ask for permission.") from None
        if e.code == 404:
            raise ModelError("No speech model by that name on huggingface.co.") from None
        raise ModelError(f"huggingface.co answered with error {e.code}.") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"Model check: {e}", file=sys.stderr)
        raise ModelError("Couldn't reach huggingface.co. Check your internet connection and try again.") from None
    description = _read_config(raw)
    form = _form_of(description)
    if form == "ct2":
        size = _look(_address(repo, "main", "model.bin"))
    else:
        size = _look(_address(repo, "main", "model.safetensors"))
        if size is None and _look(_address(repo, "main", "model.safetensors.index.json")) is not None:
            size = 0                                      # published in parts: the total isn't known ahead
    if size is None:
        raise ModelError("That model has no files Paluky can open. It needs safetensors or CTranslate2 files "
                         "(the older PyTorch file type is not opened).")
    return {"name": repo.split("/", 1)[1], "maker": repo.split("/", 1)[0], "licence": "see the model's page",
            "repo": repo, "revision": "main", "kind": form, "base": _base_for(description),
            "download_gb": round(size / 1e9, 1)}


def _from_folder(path: Path) -> dict:
    description_file = path / "config.json"
    if not description_file.is_file() or description_file.stat().st_size > 1_000_000:
        raise ModelError("That folder has no speech model in it (config.json is missing).")
    description = _read_config(description_file.read_bytes())
    base = {"name": path.name or "My model", "maker": "your folder", "licence": "yours", "path": str(path),
            "download_gb": 0}
    if _form_of(description) == "ct2":
        if not _usable_as_is(path):
            raise ModelError("That folder is missing model.bin, tokenizer.json or vocabulary.json.")
        return {**base, "kind": "here"}
    if not list(path.glob("*.safetensors")):
        raise ModelError("That folder has no .safetensors file (the older PyTorch file type is not opened).")
    return {**base, "kind": "folder", "base": _base_for(description)}


def add_own(source: str) -> str:
    """source: "maker/model" on huggingface.co, a link to such a page, or the full path of a folder. Returns its key."""
    source = str(source or "").strip().strip('"').strip()
    if not source or len(source) > 400 or "\x00" in source:
        raise ModelError("Type a model's name from huggingface.co, or the full path of a model folder.")
    link = re.fullmatch(r"(?:https?://)?huggingface\.co/([^/?#]+/[^/?#]+)(?:[/?#].*)?", source)
    if link:
        source = link.group(1)
    path = Path(source).expanduser()
    if path.is_absolute():
        # a network share is another computer, not this one (checked before the folder is looked at)
        if source.replace("/", "\\").startswith("\\\\") or not path.is_dir():
            raise ModelError("There's no folder at that place on this computer.")
        path = path.resolve()
        model, mark = _from_folder(path), str(path)
    elif _REPO.fullmatch(source) and ".." not in source:
        for key, m in MODELS.items():
            if m["repo"].lower() == source.lower():
                return key
        model, mark = _from_site(source), source.lower()
    else:
        raise ModelError("Type it like maker/model-name (from huggingface.co), or give the folder's full path.")
    key = "own-" + hashlib.sha256(mark.encode("utf-8")).hexdigest()[:12]
    saved = own()
    if key not in saved and len(saved) >= 30:
        raise ModelError("That's a lot of models. Remove one first.")
    settings.put("own_models", {**saved, key: model})
    return key


def remove_own(key: str) -> None:
    """Forget an added model and delete Paluky's own copy of it. A folder the person pointed to is never touched."""
    saved = own()
    if key not in saved:
        raise ModelError("That model isn't one you added.")
    for name in (key, f"{key}.download", f"{key}.preparing"):
        shutil.rmtree(config.MODELS / name, ignore_errors=True)
    saved.pop(key)
    settings.put("own_models", saved)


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


def _convert(source: Path, out: Path, throw_away: bool = True) -> None:
    """Rewritten in a process of its own, so the memory it takes is given back as soon as it ends."""
    from .convert import BAD_FILES
    r = subprocess.run([sys.executable, "-m", "paluky.convert", str(source), str(out)], cwd=config.ROOT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"}, creationflags=NO_WINDOW)
    if r.returncode == 0:
        return
    why = (r.stderr.strip().splitlines() or [f"it stopped with code {r.returncode}"])[-1][:300]
    if r.returncode == BAD_FILES and throw_away:
        shutil.rmtree(source, ignore_errors=True)          # a bad download is not worth keeping
    raise ModelError(f"The model couldn't be prepared: {why}")


def install(key: str, say=lambda percent, text: None, stop=None) -> Path:
    """Download (and convert if needed). The model's folder appears only when the whole model is there."""
    m = find(key)
    final = folder(key)
    if ready(key):
        return final
    if m["kind"] == "here":
        raise ModelError(f"The model folder is missing or incomplete: {m['path']}")
    if m["kind"] == "folder":
        return _prepare_folder(m, final, say, stop)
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
        if not _get(at("vocabulary.json"), work / "vocabulary.json", optional=True, stop=stop):
            _get(at("vocabulary.txt"), work / "vocabulary.txt", stop=stop)
        if not _get(at("preprocessor_config.json"), work / "preprocessor_config.json", optional=True, stop=stop):
            _usual_preprocessor(work)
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
        _finish(m, work, made, final, f"https://huggingface.co/{m['repo']}  (version {m['revision']})")
        shutil.rmtree(work, ignore_errors=True)
    if not ready(key):
        raise ModelError("The model is incomplete after download.")
    return final


def _usual_preprocessor(work: Path) -> None:
    """How sound is prepared, for a model published without saying: large-v3 and turbo (the longer word lists) hear
    in 128 bands, earlier Whisper models in 80."""
    words = work / "vocabulary.json"
    if words.is_file():
        count = len(json.loads(words.read_text(encoding="utf-8")))
    else:
        count = len((work / "vocabulary.txt").read_text(encoding="utf-8").splitlines())
    (work / "preprocessor_config.json").write_text(json.dumps(
        {"feature_size": 128 if count >= 51866 else 80, "sampling_rate": 16000, "hop_length": 160,
         "chunk_length": 30, "n_fft": 400}), encoding="utf-8")


def _finish(m: dict, source: Path, made: Path, final: Path, where: str) -> None:
    """Convert into a folder beside the final one, which appears only when the conversion has worked."""
    shutil.rmtree(made, ignore_errors=True)
    try:
        _convert(source, made, throw_away=m["kind"] != "folder")
        (made / "SOURCE.txt").write_text(
            f"{m['name']} by {m['maker']}. Licence: {m['licence']}.\n{where}\n"
            "Changed by Paluky only in file format: converted to CTranslate2, 16-bit weights.\n", encoding="utf-8")
        shutil.rmtree(final, ignore_errors=True)
        made.rename(final)
    finally:
        shutil.rmtree(made, ignore_errors=True)


def _prepare_folder(m: dict, final: Path, say, stop) -> Path:
    """The person's own folder in the Transformers form: converted into Paluky's models folder. Theirs is only read."""
    theirs = Path(m["path"])
    if not theirs.is_dir():
        raise ModelError(f"The model folder is missing: {theirs}")
    work = final.with_name(final.name + ".download")
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    try:
        say(0.0, "Preparing your speech model (a few minutes, first time only).")
        for file in theirs.iterdir():
            if file.is_file() and (file.suffix == ".safetensors" or file.name in (
                    "config.json", "generation_config.json", "added_tokens.json", "tokenizer.json")):
                if stop and stop():
                    raise ModelError("Stopped.")
                try:
                    os.link(file, work / file.name)            # no second copy on the same drive
                except OSError:
                    shutil.copyfile(file, work / file.name)
        if not (work / "tokenizer.json").is_file():
            _get(_address(m["base"], "main", "tokenizer.json"), work / "tokenizer.json", stop=stop)
        _finish(m, work, final.with_name(final.name + ".preparing"), final, f"From the folder {theirs.name}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return final


def main(argv) -> int:
    keys = argv or ["english"]
    for key in keys:
        if key not in MODELS and key not in own():
            print(f"Unknown model '{key}'. Choose from: {', '.join([*MODELS, *own()])}")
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
