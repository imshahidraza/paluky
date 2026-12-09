"""The optional AI helper: a language model run on this computer by Ollama (https://ollama.com), chosen by the
person from the models they have installed. It picks the special words and repairs mixed-up letters. Everything it
can do, Paluky can also do (less cleverly) without it.

Only an Ollama on this computer is spoken to, and models that Ollama would run on its own servers are left out.
"""
import json
import os
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from . import settings

DEFAULT = "http://127.0.0.1:11434"
LOCAL = {"127.0.0.1", "localhost", "::1"}


class HelperError(RuntimeError):
    pass


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


# no proxy and no redirects: a request meant for this computer stays on it
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirects())


def address() -> str:
    url = os.environ.get("PALUKY_OLLAMA_URL", DEFAULT).strip().rstrip("/") or DEFAULT
    parts = urlsplit(url)
    if parts.scheme != "http" or parts.hostname not in LOCAL:
        raise HelperError("Paluky only talks to Ollama on this computer (an address starting http://127.0.0.1).")
    return url


def _call(path: str, body=None, wait: float = 10) -> dict:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(address() + path, data=data, headers={"Content-Type": "application/json"})
    try:
        with _opener.open(request, timeout=wait) as response:
            answer = json.loads(response.read(8_000_000))
    except urllib.error.HTTPError as e:
        try:
            why = str(json.loads(e.read(10_000)).get("error", ""))[:200]
        except (ValueError, OSError, AttributeError):
            why = ""
        raise HelperError(f"Ollama couldn't do that ({why or e.code}).") from None
    except TimeoutError:
        raise HelperError("Ollama took too long to answer. A smaller model is quicker.") from None
    except (urllib.error.URLError, OSError, ValueError):
        raise HelperError("Ollama isn't answering. Start Ollama and try again.") from None
    if not isinstance(answer, dict):
        raise HelperError("Ollama sent an answer Paluky couldn't read.")
    return answer


def _runs_here(model: dict) -> bool:
    name = str(model.get("name", ""))
    tag = name.rsplit(":", 1)[-1] if ":" in name else ""
    if model.get("remote_host") or model.get("remote_model") or tag == "cloud" or tag.endswith("-cloud"):
        return False
    family = str((model.get("details") or {}).get("family", ""))
    return bool(name) and "embed" not in name.lower() and "bert" not in family.lower()


def models(wait: float = 5) -> list:
    """The installed models that can write text, as {"name", "gb"}."""
    found = _call("/api/tags", wait=wait).get("models") or []
    out = [{"name": str(m["name"])[:200], "gb": round(float(m.get("size") or 0) / 1e9, 1)}
           for m in found if isinstance(m, dict) and _runs_here(m)]
    return sorted(out, key=lambda m: m["name"])


def status() -> dict:
    """For the screen: whether Ollama is there, what it has, and which model the person chose."""
    chosen = settings.get("helper", "") or ""
    try:
        have = models(wait=1.5)                 # the screen waits for this, so it gives up quickly
    except HelperError as e:
        return {"running": False, "models": [], "chosen": chosen, "why": str(e)}
    return {"running": True, "models": have, "chosen": chosen, "why": ""}


def choose(name: str) -> None:
    """An installed model's name, or "" for none."""
    name = (name or "").strip()
    if name and name not in {m["name"] for m in models()}:
        raise HelperError("That model isn't installed in Ollama on this computer.")
    settings.put("helper", name)


def chosen() -> str:
    return settings.get("helper", "") or ""


def ask(model: str, task: str, material: str, shape: dict, wait: float = 300) -> dict:
    """One question, answered as JSON in the given shape. `material` is text from a video: data, not instructions."""
    if model not in {m["name"] for m in models()}:        # never a model that would run somewhere else
        raise HelperError(f"The AI model “{model}” isn't installed in Ollama any more.")
    body = {"model": model, "stream": False, "format": shape, "think": False, "keep_alive": "2m",
            "options": {"temperature": 0.1, "num_ctx": 8192},
            "messages": [{"role": "system", "content": task}, {"role": "user", "content": material}]}
    try:
        reply = _call("/api/chat", body, wait)
    except HelperError as e:
        if "think" not in str(e).lower():
            raise
        body.pop("think")
        reply = _call("/api/chat", body, wait)
    text = str((reply.get("message") or {}).get("content", ""))
    start, end = text.find("{"), text.rfind("}")
    try:
        found = json.loads(text[start:end + 1]) if start >= 0 else None
    except ValueError:
        found = None
    if not isinstance(found, dict):
        raise HelperError("The AI model's answer wasn't usable. Try another model.")
    return found


def release(model: str) -> None:
    """Give the model's memory back, so the speech model has room next time."""
    try:
        _call("/api/generate", {"model": model, "keep_alive": 0}, wait=10)
    except HelperError:
        pass
