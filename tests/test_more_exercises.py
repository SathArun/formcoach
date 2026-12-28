"""RDL, seated press, triceps extension and front-view curl."""

import re

import numpy as np
import pytest
import synth
from test_analysis import run

from formcoach import FormCoachError

MOVES = {"rdl": synth.rdl, "press": synth.press, "triceps": synth.triceps, "curl-front": synth.curl_front,
         "press-angle": synth.press_angle}
CM = synth.CM_PER_PX


@pytest.mark.parametrize("exercise", MOVES)
@pytest.mark.parametrize("reps", [1, 2, 6])
def test_counts_reps(exercise, reps):
    result = run(exercise, synth.noisy(MOVES[exercise](reps)), cm_per_px=CM)
    assert len(result.reps) == reps
    assert not any(r.partial for r in result.reps)


@pytest.mark.parametrize("exercise", ["rdl", "press", "triceps"])
def test_direction_does_not_change_the_result(exercise):
    marks = MOVES[exercise](3)
    a, b = run(exercise, marks, bench=15), run(exercise, synth.mirror(marks), bench=15)
    assert [r.score for r in a.reps] == [r.score for r in b.reps]


@pytest.mark.parametrize("exercise", MOVES)
def test_clean_reps_score_100(exercise):
    slow = {"press": 1.8, "press-angle": 1.8, "rdl": 2.4}.get(exercise, 2.6)
    marks = MOVES[exercise](4, lower=slow, rest=0.9)
    result = run(exercise, marks, cm_per_px=CM, bench=15)
    assert [r.score for r in result.reps] == [100] * 4, [r.values for r in result.reps]


@pytest.mark.parametrize("exercise, setting, key, value, near", [
    ("rdl", {"hinge": 50}, "hinge", 50, 2),
    ("rdl", {"knee": 130}, "knee", 130, 3),
    ("rdl", {"away": 7}, "midfoot", 7, 1.5),
    ("press", {"arch": 12}, "pad", 12, 1.5),
    ("press", {"low": 0.6}, "depth", (0.6 * (synth.UPPER + synth.FORE) - 60 * np.cos(np.radians(15))) * CM, 1),
    ("press", {"high": 0.94}, "lockout", 141, 3),
    ("triceps", {"bottom": 98}, "stretch", 98, 2),
    ("triceps", {"top": 158}, "lockout", 158, 2),
    ("triceps", {"drift": 20}, "upper_arm", 20, 3),
    ("curl-front", {"flare": 20}, "flare", 20, 2),
    ("curl-front", {"tilt": 5}, "level", 5, 1),
    ("curl-front", {"lean": 8}, "lean", 8, 1),
    ("press-angle", {"tilt": 20}, "forearm", 20, 2),
    ("press-angle", {"sway": 11}, "torso", 11, 1.5),
    ("press-angle", {"left_short": 40}, "lockout", 157, 3),
])
def test_measures_each_fault(exercise, setting, key, value, near):
    result = run(exercise, MOVES[exercise](4, **setting), cm_per_px=CM, bench=15)
    rep = result.reps[1]
    assert rep.values[key] == pytest.approx(value, abs=near)
    assert rep.grades[key] in (1, 2)


def test_press_without_bench_angle_does_not_guess_the_arch():
    result = run("press", synth.press(3, arch=20))
    assert "pad" not in result.limits
    assert any("--bench" in w for w in result.warnings)


def test_getting_the_weight_up_and_down_are_not_press_reps():
    up = synth.press(1, lead=0, tail=0.6)
    turn = int(1.4 * 30)  # starts at the shoulders
    down = synth.press(1, lead=0, tail=0)[:turn]
    marks = np.concatenate([up[turn:], synth.press(4, lead=0.3, tail=0.3), down])
    result = run("press", marks)
    assert len(result.reps) == 4


def test_picking_the_weights_up_from_the_floor_is_not_an_rdl_rep():
    pickup = synth.rdl(1, hinge=85, knee=95, lead=0, tail=1.5)
    assert len(run("rdl", np.concatenate([pickup, synth.rdl(5)])).reps) == 5


def test_side_view_is_refused_for_the_front_curl_and_the_other_way_round():
    with pytest.raises(FormCoachError, match="--exercise curl"):
        run("curl-front", synth.curl(3))
    with pytest.raises(FormCoachError, match="curl-front"):
        run("curl", synth.curl_front(3))


def test_front_curl_says_what_it_cannot_see():
    assert any("swing" in w for w in run("curl-front", synth.curl_front(3)).warnings)


def test_front_curl_uses_both_arms():
    marks = synth.curl_front(4, flare=20)
    left_only = marks.copy()
    straight = synth.curl_front(4)
    left_only[:, 12:23:2] = straight[:, 12:23:2]
    assert run("curl-front", left_only, cm_per_px=CM).reps[1].values["flare"] == pytest.approx(20, abs=2)


@pytest.mark.parametrize("exercise", ["triceps", "rdl", "press"])
def test_slow_controlled_lowering_is_good(exercise):
    # Near lockout the hand moves sideways more than down, so the time reads shorter than 2.8 s.
    rep = run(exercise, MOVES[exercise](4, lower=2.8), cm_per_px=CM).reps[1]
    assert rep.grades["lowering"] == 0


def test_the_top_is_the_highest_point_even_if_the_elbow_bends_most_later():
    from formcoach.setfinder import _highest

    height = np.concatenate([np.linspace(0, 60, 20), np.linspace(60, 57, 25), np.linspace(57, 0, 20)])
    assert _highest(height, 45, 10, 0, len(height)) == pytest.approx(19, abs=1)


def test_angled_press_compares_left_and_right_lockout():
    notes = run("press-angle", synth.press_angle(4, left_short=20), cm_per_px=CM).warnings
    note = next(w for w in notes if "left elbow" in w)
    assert re.search(r"left elbow reaches 1[56]\d°.*right 17\d°", note)
    assert not any("left elbow" in w for w in run("press-angle", synth.press_angle(4), cm_per_px=CM).warnings)


def test_angled_press_scale_does_not_depend_on_legs_pointing_at_the_camera():
    from formcoach.pose import KNEE

    marks = synth.press_angle(4)
    short = marks.copy()
    short[:, KNEE:33, :2] = marks[:, 23:24, :2] + (marks[:, KNEE:33, :2] - marks[:, 23:24, :2]) * 0.6
    assert run("press-angle", short).cm_per_px == pytest.approx(run("press-angle", marks).cm_per_px, rel=0.01)
