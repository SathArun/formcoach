"""Pictures for every exercise."""

import numpy as np
import pytest
import synth

from formcoach.analysis import analyze
from formcoach.exercises import EXERCISES
from formcoach.overlay import LIMBS, ORDER, Overlay
from formcoach.scoring import load_limits

NEW = {"rdl": synth.rdl, "press": synth.press, "triceps": synth.triceps, "curl-front": synth.curl_front,
       "press-angle": synth.press_angle, "press-standing": synth.press_standing, "pullup": synth.pullup}


@pytest.mark.parametrize("exercise", EXERCISES)
def test_every_check_has_a_limb_and_every_cue_exists(exercise):
    checks = set(load_limits()[exercise])
    assert set(LIMBS[exercise]) == checks
    assert set(ORDER[exercise]) == {"lift", "turn", "lowering"}
    assert set().union(*ORDER[exercise].values()) <= checks


@pytest.mark.parametrize("bench", [None, 15])
@pytest.mark.parametrize("exercise", NEW)
def test_draws_every_moment(exercise, bench):
    marks = NEW[exercise](3)
    overlay = Overlay(analyze(marks, 30, 720, 1280, exercise, 165, bench=bench))
    empty = np.zeros((1280, 720, 3), np.uint8)
    assert len({overlay.draw(empty, i).shape for i in range(0, len(marks), 9)}) == 1


@pytest.mark.parametrize("exercise", NEW)
def test_outline_covers_good_form(exercise):
    """The made-up person moves well, so shoulder, hip and knee must be inside the outline."""
    good = {"knee": 145} if exercise == "rdl" else {}
    result = analyze(NEW[exercise](3, **good), 30, 720, 1280, exercise, 165, bench=15)
    overlay = Overlay(result)
    for i in (result.reps[1].start, result.reps[1].turn):
        inside = overlay.outline_mask((1280, 720), result.reps[1], i)
        for joint in (11, 23, 25):
            x, y = result.body.points[i, joint].astype(int)
            assert inside[y, x], (exercise, joint, i)


def test_front_curl_colors_both_arms():
    marks = synth.curl_front(3, flare=30)
    result = analyze(marks, 30, 720, 1280, "curl-front", 165)
    overlay = Overlay(result)
    i = result.reps[1].turn_out
    picture = overlay.draw(np.zeros((1280, 720, 3), np.uint8), i)
    for side in (0, 1):
        x, y = ((marks[i, 11 + side, :2] + marks[i, 13 + side, :2]) / 2).astype(int)
        patch = picture[overlay.band + y - 3 : overlay.band + y + 4, x - 3 : x + 4].reshape(-1, 3)
        assert any(p[2] > 200 and p[1] < 200 for p in patch), side  # orange or pink, not white


@pytest.mark.parametrize("exercise", EXERCISES)
def test_title_never_runs_into_the_rep_counter(exercise):
    from formcoach.overlay import PANEL, TITLE_ROOM, font

    counter = font(32).getlength("REP 88/88")
    assert TITLE_ROOM + counter + 10 < PANEL - 48


@pytest.mark.parametrize("unit, value, shown", [("deg", -0.2, "0°"), ("cm", -0.04, "0.0 cm"), ("s", -0.001, "0.00 s")])
def test_no_minus_zero(unit, value, shown):
    from formcoach.scoring import Limit

    assert Limit("x", unit, 1, 2, "").show(value) == shown


def test_a_shoulder_that_drops_does_not_show_a_negative_rise():
    marks = synth.curl(3)
    marks[:, 11:13, 1] += 5 * (marks[:, 15:16, 1].max() - marks[:, 15:16, 1]) / 300
    result = analyze(marks, 30, 720, 1280, "curl", 165)
    assert all((r.live["shoulder"] >= 0).all() for r in result.reps)


def test_hips_are_not_judged_on_screen_while_settling_into_the_first_pushup():
    marks = synth.pushup(3)
    marks[:42, 23:25, 1] -= np.r_[np.full(30, 60), np.linspace(60, 0, 12)][:, None]
    result = analyze(marks, 30, 1280, 720, "pushup", 165)
    overlay, rep = Overlay(result), result.reps[0]
    assert "hips" not in overlay.known(rep, rep.start)
    assert "hips" in overlay.known(rep, rep.turn)
    assert "hips" in overlay.known(result.reps[1], result.reps[1].start)
    assert overlay.draw(np.zeros((720, 1280, 3), np.uint8), rep.start).any()


def test_the_live_score_ends_at_the_score_of_the_rep():
    result = analyze(synth.curl(3, lower=2.2, drift=18), 30, 720, 1280, "curl", 165)
    overlay, rep = Overlay(result), result.reps[1]
    assert overlay.live_score(overlay.known(rep, rep.after)) == rep.score < 100


@pytest.mark.parametrize("exercise", ["curl", "pushup"])
def test_a_frame_looks_the_same_whatever_was_drawn_before_it(exercise):
    marks = getattr(synth, exercise)(3)
    marks[40:44] = np.nan  # not tracked for a moment
    result = analyze(marks, 30, 720, 1280, exercise, 165)
    used, picture = Overlay(result), np.full((1280, 720, 3), 90, np.uint8)
    for i in [*range(0, len(marks), 7), 42, 10]:
        seen = used.draw(picture.copy(), i)
        assert np.array_equal(seen, Overlay(result).draw(picture.copy(), i)), i
