"""Everything done to video files, using FFmpeg. A complete FFmpeg comes with the imageio-ffmpeg package, so there
is nothing to install by hand. PALUKY_FFMPEG can point at a different one."""
import functools
import os
import re
import shutil
import struct
import subprocess
import threading
from collections import deque
from pathlib import Path

from . import config, hardware
from .styles import FONTS

# Only plain files are ever opened: a video file can't make FFmpeg fetch web addresses.
SAFE_INPUT = ["-protocol_whitelist", "file,pipe,crypto,data"]
REFUSED = ("hls", "applehttp", "concat", "dash", "image2", "tty")


class MediaError(RuntimeError):
    pass


class Stopped(MediaError):
    pass


def _has_captions(exe: str) -> bool:
    try:
        out = subprocess.run([exe, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=60,
                             creationflags=hardware.NO_WINDOW).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return bool(re.search(r"\sass\s+V->V", out))


@functools.lru_cache(maxsize=1)
def ffmpeg() -> str:
    choices = [os.environ.get("PALUKY_FFMPEG", "").strip()]
    try:
        import imageio_ffmpeg
        choices.append(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:  # noqa: BLE001 - the system's own is tried next
        pass
    choices.append(shutil.which("ffmpeg"))
    for exe in choices:
        if exe and _has_captions(exe):
            return exe
    raise MediaError("No FFmpeg that can draw captions was found. Run: pip install -r requirements.txt")


def _seconds(h, m, s) -> float:
    return int(h) * 3600 + int(m) * 60 + float(s)


def probe(path: Path) -> dict:
    """What is in a file. MediaError if it isn't a video Paluky can work with."""
    r = subprocess.run([ffmpeg(), "-hide_banner", *SAFE_INPUT, "-i", str(path)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120, creationflags=hardware.NO_WINDOW)
    text = r.stderr
    kind = re.search(r"^Input #0, ([^ ]+), from", text, re.M)
    if not kind:
        raise MediaError("That file couldn't be read as a video.")
    container = kind.group(1).rstrip(",")
    if any(name in REFUSED or name.endswith("_pipe") for name in container.split(",")):
        raise MediaError("That kind of file isn't supported. Use a video such as MP4, MOV, MKV or WebM.")
    video = next((m for m in re.finditer(r"^\s*Stream #0:\d+.*?: Video: (\w+)(.*)$", text, re.M)
                  if "attached pic" not in m.group(2)), None)
    if not video:
        raise MediaError("That file has no picture in it.")
    audio = re.search(r"^\s*Stream #0:\d+.*?: Audio: (\w+)", text, re.M)
    pix = re.search(r",\s*(yuv\w+|nv\d+|rgb\w*|bgr\w*|gbr\w*|gray\w*|pal8)", video.group(2))
    length = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", text)
    duration = _seconds(*length.groups()) if length else _measure(path)
    if duration < 0.3:
        raise MediaError("That video is too short.")
    if duration > config.MAX_SECONDS:
        raise MediaError(f"That video is longer than {config.MAX_SECONDS // 3600} hours.")
    return {"container": container, "vcodec": video.group(1), "pix_fmt": pix.group(1) if pix else "",
            "acodec": audio.group(1) if audio else "", "duration": round(duration, 2),
            "square": not re.search(r"SAR (?!1:1|0:1)\d+:\d+", video.group(2))}


def _measure(path: Path) -> float:
    """Some recordings don't say how long they are: read through to find out."""
    r = subprocess.run([ffmpeg(), "-hide_banner", *SAFE_INPUT, "-i", str(path), "-map", "0:v:0", "-c", "copy",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=900, creationflags=hardware.NO_WINDOW)
    found = re.findall(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr)
    return _seconds(*found[-1]) if found else 0.0


def run(args: list, duration: float = 0, progress=None, stop=lambda: False, cwd: Path = None) -> None:
    """One FFmpeg job, reporting how far it has got (0 to 1). Stops it when stop() says so."""
    command = [ffmpeg(), "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-progress", "pipe:1", "-nostats", *args]
    proc = subprocess.Popen(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace", creationflags=hardware.NO_WINDOW)
    errors = deque(maxlen=20)
    drain = threading.Thread(target=lambda: errors.extend(proc.stderr), daemon=True)
    drain.start()
    done = threading.Event()

    def watch():
        while not done.wait(0.4):
            if stop():
                proc.kill()
                return

    threading.Thread(target=watch, daemon=True).start()
    try:
        for line in proc.stdout:
            key, _, value = line.strip().partition("=")
            if key == "out_time_us" and progress and duration > 0 and value.isdigit():
                progress(min(0.99, int(value) / 1e6 / duration))
        code = proc.wait()
    finally:
        done.set()
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    drain.join(timeout=5)
    if stop():
        raise Stopped("Stopped.")
    if code != 0:
        why = " ".join(line.strip() for line in list(errors)[-4:]) or f"code {code}"
        raise MediaError(f"FFmpeg couldn't finish: {why[:400]}")


def jpeg_size(path: Path) -> tuple:
    data = Path(path).read_bytes()
    at = 2
    while at + 9 < len(data):
        if data[at] != 0xFF:
            at += 1
            continue
        marker = data[at + 1]
        if marker in (0x01, 0xFF) or 0xD0 <= marker <= 0xD9:
            at += 1 if marker == 0xFF else 2
            continue
        length = struct.unpack(">H", data[at + 2:at + 4])[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[at + 5:at + 9])
            return width, height
        at += 2 + length
    raise MediaError("Couldn't read the size of the picture.")


# turned the right way up, square pixels, even sizes
SQUARE = "scale=w='trunc(iw*if(gt(sar,0),sar,1)/2)*2':h='trunc(ih/2)*2',setsar=1"


def poster(video: Path, out: Path, duration: float) -> tuple:
    """A still from near the start. Returns the size the video is shown at (rotation already applied)."""
    run([*SAFE_INPUT, "-ss", f"{min(1.0, duration / 10):.2f}", "-i", str(video), "-map", "0:v:0", "-frames:v", "1",
         "-vf", SQUARE, "-q:v", "4", str(out)])
    if not out.is_file():
        run([*SAFE_INPUT, "-i", str(video), "-map", "0:v:0", "-frames:v", "1", "-vf", SQUARE, "-q:v", "4", str(out)])
    return jpeg_size(out)


def plays_in_browser(info: dict, suffix: str) -> bool:
    mp4 = suffix in (".mp4", ".m4v", ".mov") and info["vcodec"] in ("h264", "av1") and \
        info["acodec"] in ("", "aac", "mp3")
    webm = suffix == ".webm" and info["vcodec"] in ("vp8", "vp9", "av1") and info["acodec"] in ("", "opus", "vorbis")
    return (mp4 or webm) and info["pix_fmt"] in ("yuv420p", "yuvj420p") and info["square"]


def preview_copy(video: Path, out: Path, duration: float, progress=None, stop=lambda: False) -> None:
    """A smaller H.264 copy for watching in the browser. The export still uses the original."""
    part = out.with_name("part-" + out.name)
    run([*SAFE_INPUT, "-i", str(video), "-map", "0:v:0", "-map", "0:a:0?",
         "-vf", SQUARE + ",scale=w='if(gt(iw,ih),-2,min(720,iw))':h='if(gt(iw,ih),min(720,ih),-2)'",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
         "-movflags", "+faststart", str(part)], duration, progress, stop)
    part.replace(out)


def sound(video: Path, out: Path, duration: float, progress=None, stop=lambda: False) -> None:
    """The sound alone, in the form the speech model reads: 16 kHz, one channel, 16-bit."""
    run([*SAFE_INPUT, "-i", str(video), "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000",
         "-af", "aresample=async=1:first_pts=0", "-f", "s16le", str(out)], duration, progress, stop)


# ---------- the sound wave shown on the timeline ----------
PEAKS_PER_SECOND = 100           # web/js/timeline.js reads the file at the same rate


def _levels(read, per: int) -> bytes:
    """The loudest point of every `per` samples of 16-bit sound, one byte each, scaled so speech can be seen."""
    import numpy as np
    tops, left = [], b""
    while block := read(per * 2 * 2000):
        data = left + block
        whole = len(data) // (per * 2) * per * 2
        left = data[whole:]
        if whole:
            samples = np.abs(np.frombuffer(data[:whole], "<i2").astype(np.int32))
            tops.append(samples.reshape(-1, per).max(axis=1))
    if len(left) >= 2:
        tops.append(np.abs(np.frombuffer(left[:len(left) // 2 * 2], "<i2").astype(np.int32)).max(keepdims=True))
    if not tops:
        return b""
    levels = np.concatenate(tops).astype(np.float64)
    # a quiet recording is lifted; a few loud bangs don't set the scale; near-silence isn't blown up into noise
    top = max(float(np.percentile(levels, 99)), 600.0)
    return np.clip(levels / top * 255, 0, 255).astype(np.uint8).tobytes()


def _keep(out: Path, data: bytes) -> None:
    part = out.with_name("part-" + out.name)
    part.write_bytes(data)
    try:
        os.replace(part, out)
    finally:
        part.unlink(missing_ok=True)


def wave_from_pcm(pcm: Path, out: Path, rate: int = 16000) -> None:
    """From the plain sound made for the speech model."""
    with open(pcm, "rb") as f:
        _keep(out, _levels(f.read, rate // PEAKS_PER_SECOND))


def wave(video: Path, out: Path) -> None:
    """From the video itself, for videos captioned before there was a timeline."""
    command = [ffmpeg(), "-hide_banner", "-nostdin", "-loglevel", "error", *SAFE_INPUT, "-i", str(video),
               "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "8000", "-af", "aresample=async=1:first_pts=0",
               "-f", "s16le", "pipe:1"]
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=hardware.NO_WINDOW)
    limit = threading.Timer(900, proc.kill)
    limit.start()
    try:
        levels = _levels(proc.stdout.read, 8000 // PEAKS_PER_SECOND)
        code = proc.wait()
    finally:
        limit.cancel()
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        proc.stdout.close()
    if code != 0 or not levels:
        raise MediaError("The sound of this video couldn't be read.")
    _keep(out, levels)


def export(video: Path, subtitles: str, out: Path, work: Path, info: dict,
           progress=None, stop=lambda: False) -> str:
    """Draw the captions into a copy of the video. Returns which encoder did it."""
    shutil.rmtree(work, ignore_errors=True)
    (work / "fonts").mkdir(parents=True)
    # The filter is given plain relative names and run inside the folder: Windows paths need no escaping that way.
    (work / "captions.ass").write_text(subtitles, encoding="utf-8")
    for each in FONTS.values():                       # the same set of fonts the on-screen preview has
        shutil.copyfile(config.FONTS / each["file"], work / "fonts" / each["file"])
    sound_args = ["-c:a", "copy"] if info.get("acodec") == "aac" else ["-c:a", "aac", "-b:a", "192k"]
    encoders = []
    if hardware.plan()[0][0] == "cuda":
        encoders.append(("h264_nvenc", ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "21", "-b:v", "0"]))
    encoders.append(("libx264", ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19"]))
    part = out.with_name("part-" + out.name)
    try:
        for i, (name, picture) in enumerate(encoders):
            try:
                run([*SAFE_INPUT, "-i", str(video.resolve()), "-map", "0:v:0", "-map", "0:a:0?",
                     "-vf", SQUARE + ",ass=filename=captions.ass:fontsdir=fonts:shaping=complex",
                     *picture, "-pix_fmt", "yuv420p", *sound_args, "-movflags", "+faststart", str(part.resolve())],
                    info["duration"], progress, stop, cwd=work)
                part.replace(out)
                return name
            except Stopped:
                raise
            except MediaError:
                if i == len(encoders) - 1:
                    raise
        raise MediaError("The video couldn't be written.")
    finally:
        part.unlink(missing_ok=True)
        shutil.rmtree(work, ignore_errors=True)
