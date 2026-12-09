"""The caption engine: splitting, checking, files, styles, Telugu in Roman letters, links."""
import math
import re

import pytest

from paluky import captions, languages, romanize_te, speech, styles, subtitles, youtube


def words(text, step=0.4, start=0.0):
    return [{"w": w, "s": start + i * step, "e": start + i * step + 0.3} for i, w in enumerate(text.split())]


def lines(made):
    return [" ".join(w["w"] for w in c["words"]) for c in made]


# ---------- splitting ----------
def test_split_by_word_count():
    assert lines(captions.split(words("one two three four five six seven eight"), 4)) == [
        "one two three four", "five six seven eight"]


def test_split_at_sentence_end_and_pause():
    w = words("yes. no maybe") + words("later", start=9)
    assert lines(captions.split(w, 6)) == ["yes.", "no maybe", "later"]


def test_split_uses_hindi_full_stop():
    assert lines(captions.split(words("ठीक है। चलो अब"), 6)) == ["ठीक है।", "चलो अब"]


def test_no_word_left_alone_only_because_the_line_was_full():
    assert lines(captions.split(words("a b c d e"), 4)) == ["a b c", "d e"]
    assert lines(captions.split(words("a b c d. e"), 4)) == ["a b c d.", "e"]
    assert lines(captions.split(words("a b c"), 1)) == ["a", "b", "c"]


def test_captions_never_overlap_and_words_are_kept():
    source = words(" ".join(f"w{i}" for i in range(97)), step=0.11)
    made = captions.split(source, 3, 14)
    assert [w["w"] for w in captions.flatten(made)] == [w["w"] for w in source]
    for a, b in zip(made, made[1:]):
        assert a["s"] < a["e"] <= b["s"] + 1e-9


def test_messy_times_are_repaired():
    out = captions.clean_words([{"w": " b ", "s": 2, "e": 1}, {"w": "a", "s": 1, "e": 5}, {"w": "  ", "s": 0, "e": 1}])
    assert [w["w"] for w in out] == ["a", "b"]
    assert out[0]["e"] <= out[1]["s"] and out[1]["e"] > out[1]["s"]


# ---------- checking edits ----------
def line(s, e, *text, cid="abc"):
    return {"id": cid, "s": s, "e": e, "words": [{"w": t, "s": s, "e": e} for t in text]}


def test_check_orders_trims_and_drops_empty():
    out = captions.check([line(5, 9, "later"), line(0, 6, "first", cid="x"), line(1, 2, "  ", cid="y")], 10)
    assert lines(out) == ["first", "later"]
    assert out[0]["e"] == 5


def test_check_replaces_bad_and_repeated_ids():
    out = captions.check([line(0, 1, "a", cid="same"), line(2, 3, "b", cid="same"), line(4, 5, "c", cid="../x")], 10)
    assert len({c["id"] for c in out}) == 3 and all(c["id"].isalnum() for c in out)


@pytest.mark.parametrize("bad", [None, {}, [1], [{"words": "no"}], [line("x", 1, "a")], [line(math.nan, 1, "a")],
                                 [line(0, math.inf, "a")], [{"s": 0, "e": 1, "words": [{"w": 5}]}]])
def test_check_refuses_nonsense(bad):
    with pytest.raises(ValueError):
        captions.check(bad, 10)


# ---------- caption files ----------
def one_style(animation="pop", **extra):
    return styles.check({**styles.preset("pop", "latin"), "animation": animation, **extra}, "latin")


SAMPLE = [line(1.0, 2.5, "hello", "there")]
SAMPLE[0]["words"] = [{"w": "hello", "s": 1.0, "e": 1.5}, {"w": "there", "s": 1.6, "e": 2.4}]


@pytest.mark.parametrize("animation", list(styles.ANIMATIONS))
@pytest.mark.parametrize("background", [False, True])
def test_every_movement_makes_events_inside_the_caption(animation, background):
    text = subtitles.ass(SAMPLE, one_style(animation, background=background), 720, 1280)
    events = [l for l in text.splitlines() if l.startswith("Dialogue:")]
    assert events
    for e in events:
        start, end = e.split(",")[1:3]
        assert "0:00:01.00" <= start < end <= "0:00:02.50"
    assert "PlayResX: 720" in text and "PlayResY: 1280" in text


def test_typed_text_cannot_add_caption_commands():
    nasty = [line(0, 1, r"{\p1}m", r"a\Nb", "x\n\nDialogue:")]
    for animation in styles.ANIMATIONS:
        text = subtitles.ass(nasty, one_style(animation), 640, 360)
        assert r"{\p1}" not in text and r"\N" not in text
        assert all(l.startswith("Dialogue: ") for l in text.split("[Events]")[1].strip().splitlines()[1:])


def test_colours_are_written_the_engines_way():
    assert subtitles._colour("#FE5C00") == "&H00005CFE"
    assert subtitles._colour("#000000", 0) == "&HFF000000"
    assert subtitles._tag_colour("#112233") == "&H332211&"


def test_srt_and_vtt():
    srt = subtitles.srt(SAMPLE)
    assert srt.startswith("1\n00:00:01,000 --> 00:00:02,500\nhello there\n")
    vtt = subtitles.vtt([line(3661.5, 3662, "<b>&")])
    assert vtt.startswith("WEBVTT\n") and "01:01:01.500 --> 01:01:02.000\n&lt;b&gt;&amp;" in vtt


# ---------- styles ----------
def test_every_preset_works_for_every_writing_system():
    for name in styles.PRESETS:
        for writing in styles.DEFAULT_FONT:
            s = styles.preset(name, writing)
            assert styles.check(s, writing) == s, (name, writing)
            assert writing in styles.FONTS[s["font"]]["scripts"]


def test_style_values_are_made_safe():
    s = styles.check({"size": 999, "x": -5, "color": "red", "highlight": "#abcdef", "font": "anton",
                      "animation": "spin", "uppercase": "yes", "evil": 1, "outline": float("nan")}, "telugu")
    assert s["size"] == 18 and s["x"] == 5 and s["color"] == "#FFFFFF" and s["highlight"] == "#ABCDEF"
    assert s["font"] == "hind-guntur" and s["animation"] == "pop" and s["uppercase"] is False
    assert "evil" not in s and s["outline"] == styles.BASE["outline"]
    assert styles.check("nonsense", "latin")["font"] == "poppins"


def test_font_files_are_present():
    from paluky import config
    for font in styles.FONTS.values():
        assert (config.FONTS / font["file"]).stat().st_size > 10_000


# ---------- languages ----------
def test_the_eight_choices():
    assert sum(len(l["scripts"]) for l in languages.catalogue()) == 8
    assert languages.mode("hinglish", "mixed")["mixed"] is True
    both = languages.mode("telugu", "mixed")
    assert both["writing"] == "telugu" and set(both["turns"]) == {"en", "te"}
    # one model of the person's own listens to everything; otherwise the two suggested ones take turns
    assert languages.suggested("telugu", "mixed") == ["english", "telugu"]
    assert speech.models_for("telugu", "mixed", "own-abc") == ["own-abc"]
    assert speech.models_for("telugu", "mixed") == ["english", "telugu"]
    with pytest.raises(ValueError):
        languages.mode("english", "native")


# ---------- Telugu in Roman letters ----------
@pytest.mark.parametrize("telugu, roman", [
    ("ఎలా", "ela"), ("ఉన్నారు", "unnaru"), ("నమస్కారం", "namaskaram"), ("అందరికీ", "andarikee"),
    ("తెలుగు", "telugu"), ("చాలా", "chala"), ("వచ్చాను", "vacchanu"), ("మంచిది", "manchidi"), ("సంబరం", "sambaram"),
    ("వీడియో", "video"), ("వీడియోలో", "videolo"), ("ఛానల్‌ని", "channelni"), ("సబ్‌స్క్రైబ్", "subscribe"),
    ("౧౨౩", "123"), ("దుఃఖం", "duhkham"),
])
def test_romanize(telugu, roman):
    assert romanize_te.romanize(telugu) == roman


def test_romanize_leaves_other_text_alone():
    out = romanize_te.romanize("AI అంటే ఏంటి? 100%!")
    assert out == "AI ante enti? 100%!"
    assert not re.search(r"[ఀ-౿]", romanize_te.romanize("".join(map(chr, range(0x0C00, 0x0C80)))))


# ---------- YouTube links ----------
@pytest.mark.parametrize("link", [
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "youtu.be/dQw4w9WgXcQ?si=abc",
    "https://youtube.com/shorts/dQw4w9WgXcQ", "https://m.youtube.com/watch?list=x&v=dQw4w9WgXcQ",
    "https://www.youtube.com/live/dQw4w9WgXcQ"])
def test_good_links_become_one_plain_address(link):
    assert youtube.clean(link) == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


@pytest.mark.parametrize("link", [
    "", "hello", "https://example.com/watch?v=dQw4w9WgXcQ", "https://youtube.com.evil.com/watch?v=dQw4w9WgXcQ",
    "https://evil.com@youtube.com/watch?v=dQw4w9WgXcQ", "file:///etc/passwd", "https://www.youtube.com/playlist?list=abc",
    "https://www.youtube.com/watch?v=short", "https://[bad"])
def test_other_links_are_refused(link):
    with pytest.raises(youtube.LinkError):
        youtube.clean(link)
