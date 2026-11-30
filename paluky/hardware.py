"""What this computer has, and how the speech model should run on it."""
import functools
import os
import shutil
import subprocess

from . import config

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _nvidia_smi() -> tuple:
    """(card name, memory in GB) of the first NVIDIA card, or ("", 0)."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return "", 0.0
    try:
        out = subprocess.run([exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=15, creationflags=NO_WINDOW).stdout
        name, memory = out.strip().splitlines()[0].rsplit(",", 1)
        return name.strip(), round(float(memory) / 1024, 1)
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return "", 0.0


def _ram_gb() -> float:
    try:
        import psutil
        return round(psutil.virtual_memory().total / 1024 ** 3, 1)
    except Exception:  # noqa: BLE001 - only used to inform the person
        return 0.0


def _cuda_cards() -> int:
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count()
    except Exception:  # noqa: BLE001
        return 0


@functools.lru_cache(maxsize=1)
def detect() -> dict:
    name, vram = _nvidia_smi()
    return {"gpu": name, "vram_gb": vram, "cuda": _cuda_cards() > 0, "ram_gb": _ram_gb(),
            "threads": os.cpu_count() or 4}


def plan(info: dict = None) -> list:
    """Ways of running the model, best first: (device, number format). The worker tries them in order and keeps the
    first that works, so a full graphics card or a missing library ends on the processor instead of in an error."""
    info = info or detect()
    ways = []
    vram = info.get("vram_gb") or 0
    if info.get("cuda") and not config.force_cpu() and (vram == 0 or vram >= 3.5):
        if vram >= 7.5:
            ways += [("cuda", "float16"), ("cuda", "int8_float16")]
        else:                                        # 4 to 6 GB cards: 8-bit weights use about half the memory
            ways += [("cuda", "int8_float16"), ("cuda", "int8")]
    ways.append(("cpu", "int8"))
    return ways


def summary() -> dict:
    info = detect()
    on_card = plan(info)[0][0] == "cuda"
    if on_card:
        text = info["gpu"] or "NVIDIA graphics card"
    else:
        text = "Processor mode"
    return {**info, "on_card": on_card, "text": text}
