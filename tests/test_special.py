"""The special word on key lines: how it is written into the caption file, and that every choice really draws."""
import re
import subprocess

import numpy as np
import pytest

from paluky import config, media, styles, subtitles

WIDTH, HEIGHT = 360, 640


def line(text, key=None, s=0.0, e=2.0):
    parts = text.split()
    words = [{"w": w, "s": s + i * 0.3, "e": s + i * 0.3 + 0.25} for i, w in enumerate(parts)]
    if key is not None:
        words[key]["key"] = True
    return {"id": "x", "s": s, "e": e, "words": words}


def events(ass):
    return [row for row in ass.splitlines() if row.startswith("Dialogue:")]


def style(**more):
    return styles.check({**styles.preset("spotlight", "latin"), **more}, "latin")


def test_only_the_key_line_changes_lettering():
    out = events(subtitles.ass([line("plain words here"), line("the big secret", 2, 2, 4)], style(), WIDTH, HEIGHT))
    assert "Bebas Neue" not in out[0] and "plain words here" in out[0]
    assert "\\fnBebas Neue" in out[1] and "SECRET" in out[1] and "the big" in out[1]


def test_switched_off_means_no_trace():
    ass = subtitles.ass([line("the big secret", 2)], style(impact=False), WIDTH, HEIGHT)
    assert "Bebas" not in ass and events(ass)[0].endswith("the big secret")


def test_on_its_own_line_the_rest_sits_above_and_below():
    out = events(subtitles.ass([line("this is secret for you", 2)], style(impact_place="own"), WIDTH, HEIGHT))
    places = [int(m.group(1)) for row in out for m in [re.search(r"\\pos\(\d+,(\d+)\)", row)] if m]
    assert len(out) == 3 and places == sorted(places) and len(set(places)) == 3


def test_the_word_never_waits_long():
    late = line("a b c secret", 3, 0, 4)
    late["words"][3].update(s=3.5, e=3.9)
    assert subtitles._arrives(late, 3) <= subtitles.LONGEST_WAIT


def test_a_trailing_comma_is_dropped_but_not_a_shout():
    assert "{\\r" in subtitles.ass([line("big secret, wow", 1)], style(), WIDTH, HEIGHT)
    assert "SECRET," not in subtitles.ass([line("big secret, wow", 1)], style(), WIDTH, HEIGHT)
    assert "WOW!" in subtitles.ass([line("big secret wow!", 2)], style(), WIDTH, HEIGHT)


@pytest.mark.parametrize("word, font", [("secret", "Bebas Neue"), ("राज़", "Khand Bold"), ("రహస్యం", "Timmana")])
def test_lettering_follows_the_script_of_the_word(word, font):
    s = styles.check({**styles.preset("spotlight", "telugu")}, "telugu")
    assert f"\\fn{font}" in subtitles.ass([line(f"ఇది {word}", 1)], s, WIDTH, HEIGHT)


def test_indian_letters_are_not_pulled_apart():
    s = style(impact_effect="type")
    assert "రహస్యం" in subtitles.ass([line("ఇది రహస్యం", 1)], s, WIDTH, HEIGHT)
    latin = subtitles.ass([line("a secret", 1)], s, WIDTH, HEIGHT)
    assert "SECRET" not in latin and "}S{" in latin


def test_words_cannot_smuggle_in_commands():
    for place in ("line", "own"):
        ass = subtitles.ass([line("{\\fs999} a{\\p1}b", 1)], style(impact_place=place), WIDTH, HEIGHT)
        assert "\\fs999}" not in ass.replace("\\\\", "") or "{\\fs999}" not in ass
        assert "{\\p1}" not in ass


def test_long_words_are_made_to_fit():
    hero = subtitles._Hero({"w": "supercalifragilisticexpialidocious"}, style(impact_size=320), 40, WIDTH)
    assert hero.width <= WIDTH * 0.861


def test_videos_from_the_older_version_still_work():
    old = {k: v for k, v in styles.preset("pop", "latin").items() if not k.startswith("impact")}
    assert events(subtitles.ass([line("the big secret", 2)], old, WIDTH, HEIGHT))


def frame(ass, tmp_path, at):
    (tmp_path / "c.ass").write_text(ass, encoding="utf-8")
    fonts = str(config.FONTS).replace("\\", "/").replace(":", "\\:")
    run = subprocess.run(
        [media.ffmpeg(), "-hide_banner", "-loglevel", "verbose", "-y", "-f", "lavfi", "-i",
         f"color=black:s={WIDTH}x{HEIGHT}:d=2", "-vf", f"ass=c.ass:fontsdir='{fonts}'", "-ss", str(at),
         "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "out.raw"],
        cwd=tmp_path, capture_output=True, text=True, errors="replace", check=True)
    assert "failed to find any fallback" not in run.stderr and "Glyph 0x" not in run.stderr, run.stderr[-2000:]
    return np.frombuffer((tmp_path / "out.raw").read_bytes(), np.uint8).reshape(HEIGHT, WIDTH)


@pytest.mark.parametrize("effect", list(styles.IMPACT_EFFECTS))
@pytest.mark.parametrize("place", list(styles.IMPACT_PLACES))
def test_every_choice_draws_inside_the_picture(effect, place, tmp_path):
    for writing, text in (("latin", "the big secret here"), ("devanagari", "यह बड़ा राज़ है"),
                          ("telugu", "ఇది పెద్ద రహస్యం చూడండి")):
        for lettering in styles.IMPACT_FONTS:
            s = styles.check({**styles.preset("spotlight", writing), "impact_effect": effect, "impact_place": place,
                              "impact_font": lettering, "impact_color": "#FFFFFF"}, writing)
            picture = frame(subtitles.ass([line(text, 2)], s, WIDTH, HEIGHT), tmp_path, 1.6)
            lit = np.argwhere(picture > 120)
            assert len(lit) > 200, (writing, lettering)
            assert lit[:, 1].min() > 2 and lit[:, 1].max() < WIDTH - 3, (writing, lettering)
