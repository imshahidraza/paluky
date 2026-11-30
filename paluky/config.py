"""Where things live, and the few settings that can be changed with environment variables.

PALUKY_DATA     folder for your videos and projects        (default: data/ next to the app)
PALUKY_MODELS   folder for the downloaded speech models    (default: models/ next to the app)
PALUKY_PORT     the port the app listens on                (default: 7860)
PALUKY_DEVICE   auto (default) or cpu                      (cpu never touches the graphics card)
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
FONTS = ROOT / "fonts"


def _folder(name: str, default: Path) -> Path:
    value = os.environ.get(name, "").strip()
    return Path(value).expanduser().resolve() if value else default


DATA = _folder("PALUKY_DATA", ROOT / "data")
MODELS = _folder("PALUKY_MODELS", ROOT / "models")
PROJECTS = DATA / "projects"


def port() -> int:
    try:
        return int(os.environ.get("PALUKY_PORT", "7860"))
    except ValueError:
        return 7860


def force_cpu() -> bool:
    return os.environ.get("PALUKY_DEVICE", "auto").strip().lower() == "cpu"


# The longest video taken in, and the largest file.
MAX_SECONDS = 3 * 3600
MAX_BYTES = 8 * 1024 ** 3
