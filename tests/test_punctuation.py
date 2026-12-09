""""Remove punctuation": which marks are hidden, which stay, and that preview, export files and typed words agree."""
import pytest

from paluky import captions, styles, subtitles


@pytest.mark.parametrize("word, shown", [
    ("Hello,", "Hello"), ("why?", "why"), ("wow!", "wow"), ('"quoted"', "quoted"), ("(yes)", "yes"), ("है।", "है"),
    ("क्या?", "क्या"), ("ఎందుకు?", "ఎందుకు"), ("...", ""), ("—", ""), ("?!", ""), ("students'", "students"),
    # marks that carry meaning stay
    ("don't", "don't"), ("don’t.", "don’t"), ("3.5.", "3.5"), (".5", ".5"), ("-5", "-5"), ("10,000,", "10,000"),
    ("10:30?", "10:30"), ("5–10,", "5–10"), ("50%!", "50%"), ("5%-10%", "5%-10%"), ("₹500/-", "₹500"),
    ("500/-.", "500"), ("$.50", "$.50"), ("रూ.500", "रూ.500"), ("24/7!", "24/7"), ("e-mail:", "e-mail"),
    ("की-बोर्ड", "की-बोर्ड"), ("google.com", "google.com"), ("U.S.A.", "U.S.A"), ("C#.", "C#"), ("@name,", "@name"),
    # two words run together by a mark come apart
    ("wait...what", "wait what"), ("hello,world", "hello world"), ("word—word", "word word"),
])
def test_which_marks_are_hidden(word, shown):
    assert subtitles.without_marks(word) == shown


def line(*words, key=None, s=1.0):
    return {"id": "a", "s": s, "e": s + 0.5 * len(words), "words": [
        {"w": w, "s": s + 0.5 * i, "e": s + 0.5 * i + 0.45, **({"key": True} if i == key else {})}
        for i, w in enumerate(words)]}


def shown(style_changes, *caps, preset="plain"):
    style = {**styles.preset(preset, "latin"), **style_changes}
    return subtitles.ass(list(caps), style, 720, 1280)


def test_off_by_default_and_marks_hidden_when_on():
    c = line("Wait,", "what?!")
    assert styles.BASE["no_punct"] is False
    assert "Wait, what?!" in shown({}, c)
    on = shown({"no_punct": True}, c)
    assert "Wait what" in on and "?" not in on.split("[Events]")[1] and "Wait," not in on
    assert c["words"][0]["w"] == "Wait,"                              # the saved words are not changed


def test_a_typed_mark_is_seen():
    c = line("Really?", "yes!")
    c["words"][1]["typed"] = True
    assert "Really yes!" in shown({"no_punct": True}, c)
    assert "Really yes!" in subtitles.srt([c], True) and "Really yes!" in subtitles.vtt([c], True)
    assert "Really? yes!" in subtitles.srt([c])


def test_a_word_that_is_only_marks_disappears_and_empty_lines_are_left_out():
    caps = [line("one", "...", "two"), line("—", "?!", s=4.0)]
    out = subtitles.srt(caps, True)
    assert "one two" in out and out.count("-->") == 1
    assert shown({"no_punct": True}, *caps).count("Dialogue:") >= 1


@pytest.mark.parametrize("preset", list(styles.PRESETS))
def test_every_look_hides_marks_including_the_special_word(preset):
    c = line("this", "is,", "SECRET?", "okay.", key=2)
    events = shown({"no_punct": True}, c, preset=preset).split("[Events]")[1]
    text = "".join(part.split("}")[-1] for part in events.replace("{", "}{").split("{"))
    assert "?" not in text and "okay." not in text and "is," not in text
    assert "secret" in events.lower() or "S" in events


def test_a_typed_special_word_keeps_its_comma():
    c = line("big", "news,", key=1)
    c["words"][1]["typed"] = True
    assert "news," in shown({"no_punct": True, "impact_upper": False}, c, preset="spotlight")


def test_the_typed_mark_is_saved_and_survives_cutting_lines():
    c = line("hello!", "there")
    c["words"][0]["typed"] = True
    c["words"][1]["typed"] = "yes"                                    # only a real yes counts
    kept = captions.check([c], 10)[0]["words"]
    assert kept[0]["typed"] is True and "typed" not in kept[1]
    again = captions.split(captions.flatten(captions.check([c], 10)), 1)
    assert again[0]["words"][0]["typed"] is True


def test_the_style_setting_is_checked():
    assert styles.check({"no_punct": True}, "latin")["no_punct"] is True
    assert styles.check({"no_punct": "yes"}, "latin")["no_punct"] is False
