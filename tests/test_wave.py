"""The sound wave under the timeline."""
import numpy as np
from fastapi.testclient import TestClient

from paluky import media, projects
from paluky.server import app
from test_app import add, make_video

client = TestClient(app, base_url="http://127.0.0.1:7860")


def sound(tmp_path, samples):
    pcm = tmp_path / "audio.pcm"
    pcm.write_bytes(np.asarray(samples, "<i2").tobytes())
    media.wave_from_pcm(pcm, tmp_path / "wave.bin")
    assert not (tmp_path / "part-wave.bin").exists()
    return (tmp_path / "wave.bin").read_bytes()


def test_a_hundred_values_a_second_and_loud_parts_stand_out(tmp_path):
    t = np.arange(16000) / 16000
    tone = 12000 * np.sin(2 * np.pi * 300 * t)
    out = sound(tmp_path, np.concatenate([tone, np.zeros(16000), tone]))
    assert len(out) == 300
    assert min(out[:100]) > 230 and max(out[100:200]) == 0 and min(out[200:]) > 230


def test_a_quiet_hiss_is_not_blown_up_and_the_loudest_value_fits(tmp_path):
    assert max(sound(tmp_path, np.full(16000, 20))) < 12
    assert sound(tmp_path, np.full(1600, -32768)) == bytes([255] * 10)


def test_a_part_block_at_the_end_is_counted(tmp_path):
    assert len(sound(tmp_path, np.full(16000 + 7, 9000))) == 101


def test_new_videos_have_a_wave_and_old_ones_get_one(tmp_path):
    clip = make_video(tmp_path / "clip.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac")
    p = add(clip)
    pid = p["id"]
    saved = projects.folder(pid) / "wave.bin"
    assert saved.is_file()
    first = client.get(f"/api/projects/{pid}/wave")
    assert first.status_code == 200 and first.headers["content-type"] == "application/octet-stream"
    assert abs(len(first.content) - 400) <= 10 and max(first.content) > 200
    saved.unlink()                                    # as for a video captioned before there was a timeline
    again = client.get(f"/api/projects/{pid}/wave")
    assert again.status_code == 200 and abs(len(again.content) - 400) <= 10 and max(again.content) > 200
    assert saved.is_file()


def test_no_wave_says_so(tmp_path):
    silent = make_video(tmp_path / "silent.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p", sound=False)
    p = add(silent)
    assert client.get(f"/api/projects/{p['id']}/wave").status_code == 404
    assert client.get("/api/projects/000000000000/wave").status_code == 404
    assert client.get("/api/projects/..%2F..%2Fx/wave").status_code == 404


def test_a_broken_video_gives_a_plain_message(tmp_path):
    clip = make_video(tmp_path / "clip.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac")
    p = add(clip)
    home = projects.folder(p["id"])
    (home / "wave.bin").unlink()
    (home / projects.load(p["id"])["source"]).write_bytes(b"not a video")
    r = client.get(f"/api/projects/{p['id']}/wave")
    assert r.status_code == 500 and "sound" in r.json()["detail"]
    assert not (home / "wave.bin").exists() and not (home / "part-wave.bin").exists()
