"""The few choices Paluky remembers between runs, in data/settings.json."""
import json
import os
import threading

from . import config

_lock = threading.RLock()


def _file():
    return config.DATA / "settings.json"


def load() -> dict:
    with _lock:
        try:
            found = json.loads(_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return found if isinstance(found, dict) else {}


def _write(everything: dict) -> None:
    config.DATA.mkdir(parents=True, exist_ok=True)
    part = _file().with_suffix(".part")
    part.write_text(json.dumps(everything, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(part, _file())


def get(key: str, otherwise=None):
    return load().get(key, otherwise)


def put(key: str, value) -> None:
    with _lock:
        everything = load()
        everything[key] = value
        _write(everything)


def forget_old() -> None:
    """Paluky 0.1 could keep a key for an online service. There is none now, so a saved key is removed."""
    with _lock:
        everything = load()
        if everything.pop("groq_key", None) is not None:
            _write(everything)
