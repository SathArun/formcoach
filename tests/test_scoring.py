import pytest
import synth

from formcoach import FormCoachError
from formcoach.analysis import analyze
from formcoach.report import as_dict, as_text, fixes
from formcoach.scoring import grade, load_limits, points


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


def test_no_message_asks_for_more_than_full_points_need():
    for exercise, limits in load_limits().items():
        for key, limit in limits.items():
            asked = limit.cue.partition("aim ")[2]
            assert not any(c.isdigit() for c in asked), f"{exercise} {key} has its own number: {limit.cue}"
    assert load_limits()["curl"]["lowering"].advice(0.62) == "Lower slower, 0.62 s down, aim for 1.5 s+"


@pytest.mark.parametrize("text", ["[curl]\nspeed = { good = 1, bad = 2 }", "[squat]\n", "not toml",
                                  "[curl]\ntop = { good = 'x' }", "[curl]\ntop = { cue = '{value}' }",
                                  "[curl]\ntop = { good = 5, bad = 5 }"])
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


@pytest.mark.parametrize("key, value, lost", [
    ("bottom", 160, 0), ("bottom", 150, 0), ("bottom", 145, 4), ("bottom", 142.5, 6), ("bottom", 140, 8),
    ("bottom", 100, 8), ("top", 50, 0), ("top", 55, 0), ("top", 62.5, 4), ("top", 70, 8), ("top", 90, 8),
    ("top", None, 0), ("top", float("nan"), 0)])
def test_points_grow_evenly_from_the_good_to_the_bad_limit(key, value, lost):
    assert points(value, load_limits()["curl"][key]) == pytest.approx(lost)


def test_a_hair_over_a_limit_costs_almost_nothing_more():
    lowering = load_limits()["curl"]["lowering"]
    for edge in (lowering.good, lowering.bad):
        assert abs(points(edge - 0.01, lowering) - points(edge, lowering)) < 0.2


def test_rep_scores_are_whole_numbers_that_add_up():
    result = analyze(synth.curl(4, lower=2.2, drift=18), 30, synth.W, synth.H, "curl", synth.HEIGHT_CM)
    for rep in result.reps:
        lost = sum(points(rep.values[k], limit) for k, limit in result.limits.items())
        assert isinstance(rep.score, int) and rep.score == round(100 - lost)
        assert 96 < rep.score < 100  # 3 of the 10 degrees between good and bad: about 2.4 points


def test_the_first_fix_is_the_one_that_costs_most_even_if_both_are_slightly_off():
    result = analyze(synth.curl(4, lower=2.2, drift=17, top=68), 30, synth.W, synth.H, "curl", synth.HEIGHT_CM)
    assert [f.key for f in fixes(result)][:2] == ["top", "pinned"]


def test_json_says_what_each_check_cost(result):
    checks = as_dict(result)["reps"][1]["checks"]
    assert checks["lowering"]["points_lost"] == 8 and checks["top"]["points_lost"] == 0
