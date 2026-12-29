"""Goblet squat, chest-supported incline row and incline dumbbell press."""

import numpy as np
import pytest
import synth
from test_analysis import run
from test_precheck import SETS, some

from formcoach import FormCoachError
from formcoach.guess import SAMPLES, guess
from formcoach.pose import ELBOW, SHOULDER, WRIST
from formcoach.workout import suggest

CM = synth.CM_PER_PX
MOVES = {"squat-goblet": synth.squat_goblet, "row-incline": synth.row_incline, "press-incline": synth.press_incline}


@pytest.mark.parametrize("exercise", MOVES)
@pytest.mark.parametrize("reps", [1, 2, 6, 12])
def test_counts_reps(exercise, reps):
    result = run(exercise, synth.noisy(MOVES[exercise](reps)))
    assert len(result.reps) == reps and not any(r.partial for r in result.reps)


@pytest.mark.parametrize("exercise", MOVES)
def test_clean_reps_score_100(exercise):
    result = run(exercise, MOVES[exercise](4, lower=2.6, rest=0.9), cm_per_px=CM)
    assert [r.score for r in result.reps] == [100] * 4, [r.values for r in result.reps]


@pytest.mark.parametrize("exercise", MOVES)
def test_the_other_side_gives_the_same_scores(exercise):
    marks = MOVES[exercise](3)
    a, b = run(exercise, marks), run(exercise, synth.mirror(marks))
    assert [r.score for r in a.reps] == [r.score for r in b.reps]


@pytest.mark.parametrize("exercise, setting, key, value, near", [
    ("squat-goblet", {"thigh": 70}, "depth", 20, 1.5),
    ("squat-goblet", {"lean": 50}, "chest", 50, 1.5),
    ("squat-goblet", {"heels": 4}, "heels", 3.6, 0.5),
    ("squat-goblet", {"stand": 20}, "lockout", 160, 2),
    ("squat-goblet", {"ahead": 9}, "midfoot", 19, 2),
    ("squat-goblet", {"lower": 1.0}, "lowering", 0.75, 0.2),
    ("row-incline", {"bottom": 148}, "bottom", 148, 2),
    ("row-incline", {"reach": 0.75}, "elbow", 1, 1.5),
    ("row-incline", {"reach": 0.75}, "top", 102, 4),
    ("row-incline", {"rise": 13}, "chest", 13, 1.5),
    ("row-incline", {"pause": 0, "lift": 0.4, "lower": 0.6}, "squeeze", 0.15, 0.1),
    ("press-incline", {"short": 32}, "lockout", 153, 6),
    ("press-incline", {"bottom": 95}, "depth", 0.146 * 165 - 0.186 * 165 * np.sin(np.radians(5)) - 5.5, 6),
    ("press-incline", {"ahead": 8}, "stack", 8, 1),
    ("press-incline", {"tilt": 25}, "forearm", 25, 2),
    ("press-incline", {"bridge": 3.5}, "hips", 3.5, 0.5),
    ("press-incline", {"arch": 14}, "pad", 13, 1.5),
])
def test_measures_each_fault(exercise, setting, key, value, near):
    rep = run(exercise, MOVES[exercise](4, **setting), cm_per_px=CM).reps[1]
    assert rep.values[key] == pytest.approx(value, abs=near)
    assert rep.grades[key] in (1, 2)


def test_a_foot_point_that_wobbles_is_not_a_lifted_heel():
    marks = synth.squat_goblet(4)
    marks[:, 29:31, 1] += np.random.default_rng(3).normal(0, 0.8 / CM, (len(marks), 2))
    assert all(r.grades["heels"] == 0 for r in run("squat-goblet", marks, cm_per_px=CM).reps)


def test_a_squat_below_level_is_deep_enough():
    rep = run("squat-goblet", synth.squat_goblet(4, thigh=105), cm_per_px=CM).reps[1]
    assert rep.values["depth"] == 0 and rep.grades["depth"] == 0


def test_a_wrist_hidden_by_the_weight_is_not_judged():
    marks = synth.press_incline(4)
    low = marks[:, WRIST, 1] > marks[:, SHOULDER, 1] - 60
    marks[low, WRIST, :2] = marks[low, ELBOW, :2] + [-15, -15]
    for rep in run("press-incline", marks, cm_per_px=CM).reps:
        assert rep.values["forearm"] is None and rep.values["depth"] is None and rep.values["lockout"] is not None


def test_dropping_the_weights_after_the_last_row_keeps_the_rep_but_not_a_made_up_chest_value():
    marks = synth.row_incline(4, tail=0)
    top = np.flatnonzero(marks[:, WRIST, 1] < marks[:, WRIST, 1].min() + 1)[-1]
    up = np.repeat(marks[top : top + 1], 30, axis=0)
    for n, frame in enumerate(up):  # the arms drop while the person gets up
        for side in (0, 1):
            frame[ELBOW + side : 23 : 2, :2] += n / 29 * np.array([-40, 80])
        hip = frame[23, :2].copy()
        turn = np.radians(50 * n / 29)
        spin = np.array([[np.cos(turn), -np.sin(turn)], [np.sin(turn), np.cos(turn)]])
        for j in range(23):
            frame[j, :2] = hip + spin @ (frame[j, :2] - hip)
    reps = run("row-incline", np.concatenate([marks[: top + 1], up])).reps
    assert len(reps) == 4 and reps[-1].values["chest"] is None and reps[1].values["chest"] is not None


def test_putting_the_weight_down_after_the_last_squat_is_not_a_rep():
    marks = synth.squat_goblet(4)
    down = synth.rdl(1, hinge=80, knee=110, lead=0, tail=0)[:60]
    assert len(run("squat-goblet", np.concatenate([marks, down])).reps) == 4


def test_curls_are_refused_as_a_squat():
    with pytest.raises(FormCoachError):
        run("squat-goblet", synth.curl(4))


def says(marks):
    return guess(some(marks, SAMPLES), 1280, 1280)


def test_shallow_and_leaning_squats_are_still_suggested():
    assert says(synth.squat_goblet(5, thigh=65)) == "squat-goblet"
    assert says(synth.squat_goblet(5, lean=48)) == "squat-goblet"


def test_a_squat_with_the_bar_on_the_back_is_not_a_goblet_squat():
    marks = synth.squat_goblet(5)
    for side in (0, 1):
        marks[:, WRIST + side, :2] = marks[:, SHOULDER + side, :2] + [15, -25]
        marks[:, ELBOW + side, :2] = marks[:, SHOULDER + side, :2] + [40, 90]
    assert says(marks) is None


def test_a_fly_on_a_sloped_bench_is_not_a_press():
    marks = synth.press_incline(5)
    for side in (0, 1):  # the arms stay long and only come toward the camera
        reach = (marks[:, WRIST + side, 1] - marks[:, WRIST + side, 1].min()) / np.ptp(marks[:, WRIST + side, 1])
        for joint, far in ((ELBOW, synth.UPPER), (WRIST, synth.UPPER + synth.FORE)):
            marks[:, joint + side, 0] = marks[:, SHOULDER + side, 0]
            marks[:, joint + side, 1] = marks[:, SHOULDER + side, 1] - far * (1 - 0.8 * reach)
    assert says(marks) is None


def test_no_two_exercises_are_mixed_up():
    for name, make in SETS.items():
        assert says(make(5)) == name


@pytest.mark.parametrize("name, exercise", [
    ("Goblet Squat.mp4", "squat-goblet"), ("Chest Supported Incline Row.mp4", "row-incline"),
    ("incline_row2.mov", "row-incline"), ("Incline Dumbbell Press.mp4", "press-incline"),
    ("InclineBench.mp4", "press-incline"), ("Bench Press.mp4", None), ("Squat.mp4", None), ("Row.mp4", "row")])
def test_file_names(name, exercise):
    assert suggest(name) == exercise
