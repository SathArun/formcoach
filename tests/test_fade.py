"""Finding the rep from which form drops."""

import copy

import numpy as np
import pytest
import synth

from formcoach.analysis import analyze
from formcoach.fade import drop, turning_point
from formcoach.report import as_dict, as_text
from formcoach.workout import summary


def curls(good, tired, **fault):
    parts = [synth.curl(good, lower=2.2, tail=0), synth.curl(tired, lower=2.2, lead=0, **fault)]
    return analyze(np.concatenate(parts), 30, synth.W, synth.H, "curl", 165)


@pytest.fixture(scope="module")
def fading():
    return curls(6, 4, swing=14)


def test_finds_the_rep_and_the_reason(fading):
    found = drop(fading)
    assert found.rep == 7
    assert found.points == pytest.approx(8, abs=1)
    assert found.key == "swing"
    assert found.before == pytest.approx(0, abs=1) and found.after == pytest.approx(14, abs=1.5)


def test_the_report_says_it_in_one_line(fading):
    line = next(x for x in as_text(fading).splitlines() if "From rep 7" in x)
    assert "No torso swing" in line and "0°" in line and "14°" in line


def test_a_steady_set_says_nothing():
    result = curls(6, 4)
    assert drop(result) is None and "From rep" not in as_text(result)
    assert as_dict(result)["drop"] is None


def test_json_has_the_drop(fading):
    found = as_dict(fading)["drop"]
    assert found["from_rep"] == 7 and found["check"] == "swing"


def test_the_workout_summary_shows_it(fading):
    text = summary([("a.mp4", fading), ("b.mp4", curls(6, 4))], [])
    a, b = (next(x for x in text.splitlines() if x.startswith(n)) for n in ("a.mp4", "b.mp4"))
    assert "rep 7" in a and "rep" not in b


def test_a_cut_off_rep_does_not_shift_the_count_or_hide_the_drop(fading):
    from dataclasses import replace

    reps = [replace(fading.reps[0], cut_start=True), *fading.reps[1:]]
    assert drop(replace(fading, reps=reps)).rep == 7


@pytest.mark.parametrize("scores", [
    [80] * 10,
    [70, 70, 70, 70, 70, 90, 90, 90, 90, 90],  # getting better
    [90, 90, 90, 90, 90, 90, 90, 90, 90, 70],  # one bad last rep
    [90, 90, 90, 90, 70, 90, 90, 90, 90, 90],  # one bad rep in the middle
    [90, 91, 90, 91, 90, 88, 89, 88, 88, 89],  # too small to matter
    [90, 90, 90, 70, 70, 70],  # too few reps to tell
])
def test_no_drop(scores):
    assert turning_point(scores) is None


def test_the_same_scores_always_give_the_same_answer():
    scores = [88, 91, 87, 92, 86, 90, 89, 82, 80, 83, 81]
    assert {turning_point(scores) for _ in range(5)} == {7}


def test_random_ups_and_downs_rarely_look_like_a_drop():
    rng = np.random.default_rng(5)
    alarms = [turning_point(rng.normal(80, 5, 10)) is not None for _ in range(300)]
    assert np.mean(alarms) < 0.08


def test_a_check_that_was_hidden_at_first_is_not_a_drop(fading):
    set_ = copy.deepcopy(fading)
    for rep in set_.reps[:6]:
        rep.values["swing"] = None
    found = drop(set_)
    assert found is None or found.key != "swing"
    assert "nan" not in as_text(set_)


def test_a_check_that_was_hidden_all_the_time_is_not_a_drop():
    set_ = curls(8, 2)
    for rep in set_.reps:
        rep.values["swing"] = None
    assert drop(set_) is None
