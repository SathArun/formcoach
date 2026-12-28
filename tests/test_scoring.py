import pytest
import synth

from formcoach import FormCoachError
from formcoach.analysis import analyze
from formcoach.report import as_dict, as_text, fixes
from formcoach.scoring import grade, load_limits


@pytest.mark.parametrize("value, expected", [(150, 0), (149, 1), (140, 1), (139, 2), (None, None)])
def test_bigger_is_better(value, expected):
    assert grade(value, load_limits()["curl"]["bottom"]) == expected


@pytest.mark.parametrize("value, expected", [(55, 0), (56, 1), (70, 1), (71, 2)])
def test_smaller_is_better(value, expected):
    assert grade(value, load_limits()["curl"]["top"]) == expected


def test_custom_limits_change_only_what_they_name(tmp_path):
    f = tmp_path / "mine.toml"
    f.write_text("[curl]\nlowering = { good = 3.0, bad = 2.5 }\n", encoding="utf-8")
    limits = load_limits(f)
    assert limits["curl"]["lowering"].good == 3.0
    assert limits["curl"]["lowering"].name == "Lowering"
    assert limits["curl"]["top"].good == 55


@pytest.mark.parametrize("text", ["[curl]\nspeed = { good = 1, bad = 2 }", "[squat]\n", "not toml",
                                  "[curl]\ntop = { good = 'x' }", "[curl]\ntop = { good = 5, bad = 5 }"])
def test_mistakes_in_a_limits_file_are_explained(tmp_path, text):
    f = tmp_path / "mine.toml"
    f.write_text(text, encoding="utf-8")
    with pytest.raises(FormCoachError):
        load_limits(f)


@pytest.fixture(scope="module")
def result():
    return analyze(synth.curl(4, lower=0.8, drift=20), 30, synth.W, synth.H, "curl", synth.HEIGHT_CM)


def test_biggest_loss_is_the_first_fix(result):
    assert [f.key for f in fixes(result)][:2] == ["lowering", "pinned"]
    assert len(fixes(result)) <= 3


def test_text_report_has_every_rep_and_the_main_fix(result):
    text = as_text(result)
    assert sum(line.strip()[:1].isdigit() for line in text.splitlines()) == 4
    assert "Fix this first" in text and "Lower slower" in text


def test_a_clean_set_has_no_fix():
    clean = analyze(synth.curl(3, lower=2.2), 30, synth.W, synth.H, "curl", synth.HEIGHT_CM)
    assert fixes(clean) == [] and "Fix this first" not in as_text(clean)


def test_json_report(result):
    import json

    data = json.loads(json.dumps(as_dict(result)))
    assert data["average"] == 88 and len(data["reps"]) == 4
    assert data["reps"][0]["checks"]["lowering"]["grade"] == "bad"
