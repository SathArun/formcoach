"""Known movements in, known reps, times and numbers out."""

import numpy as np
import pytest
import synth

from formcoach import FormCoachError
from formcoach.analysis import analyze

SIZE = dict(width=synth.W, height=synth.H, height_cm=synth.HEIGHT_CM)
MOVES = {"curl": synth.curl, "row": synth.row, "pushup": synth.pushup}


def run(exercise, marks, **kw):
    return analyze(marks, kw.pop("fps", 30), exercise=exercise, **{**SIZE, **kw})


@pytest.mark.parametrize("exercise", MOVES)
@pytest.mark.parametrize("reps", [1, 2, 6])
def test_counts_reps(exercise, reps):
    result = run(exercise, synth.noisy(MOVES[exercise](reps)), cm_per_px=synth.CM_PER_PX)
    assert len(result.reps) == reps
    assert not any(r.partial for r in result.reps)


@pytest.mark.parametrize("exercise", MOVES)
def test_direction_and_side_do_not_change_the_result(exercise):
    marks = MOVES[exercise](3)
    a, b = run(exercise, marks), run(exercise, synth.mirror(marks))
    assert (a.body.near, b.body.near) == ("left", "right")
    assert [r.score for r in a.reps] == [r.score for r in b.reps]
    assert a.reps[1].values["lowering"] == b.reps[1].values["lowering"]


@pytest.mark.parametrize("fps", [24, 30, 60])
def test_times_are_in_seconds_at_any_frame_rate(fps):
    # Work out the true times from a very finely sampled copy of the same movement:
    # the squeeze is within 1 cm of the top, and a phase ends when the hand is slower than 0.10 m/s, or a
    # quarter of that phase's top speed if the movement is slow.
    fine = 2000
    hand = -synth.curl(1, pause=0.5, lower=2.0, fps=fine)[:, 15, 1] * synth.CM_PER_PX
    squeeze = np.flatnonzero(hand > hand.max() - 1)
    speed, top = np.abs(np.gradient(hand, 1 / fine)), int(squeeze.mean())
    first = np.flatnonzero(speed[:top] > min(10, speed[:top].max() / 4))[0]
    last = top + np.flatnonzero(speed[top:] > min(10, speed[top:].max() / 4))[-1]
    rep = run("curl", synth.curl(4, pause=0.5, lower=2.0, fps=fps), fps=fps, cm_per_px=synth.CM_PER_PX).reps[1]
    assert rep.phases["squeeze"] == pytest.approx(len(squeeze) / fine, abs=0.1)
    assert rep.phases["lowering"] == pytest.approx((last - squeeze[-1]) / fine, abs=0.1)
    assert rep.phases["lift"] == pytest.approx((squeeze[0] - first) / fine, abs=0.1)


def test_curl_angles():
    rep = run("curl", synth.curl(4, bottom=160, top=50, drift=20)).reps[1]
    assert rep.values["bottom"] == pytest.approx(160, abs=2)
    assert rep.values["top"] == pytest.approx(50, abs=2)
    assert rep.values["pinned"] == pytest.approx(20, abs=2)
    assert rep.values["swing"] == pytest.approx(0, abs=1)


def test_torso_swing_is_marked_bad():
    rep = run("curl", synth.curl(4, swing=14)).reps[1]
    assert rep.values["swing"] == pytest.approx(14, abs=1.5)
    assert rep.grades["swing"] == 2


def test_clean_curl_scores_100():
    assert [r.score for r in run("curl", synth.curl(4, lower=2.2)).reps] == [100] * 4


def test_fast_lowering_costs_eight_points():
    assert [r.score for r in run("curl", synth.curl(4, lower=0.8)).reps] == [92] * 4


def test_row_torso_rise():
    rep = run("row", synth.row(4, rise=14)).reps[1]
    assert rep.values["torso"] == pytest.approx(14, abs=1.5)
    assert rep.grades["torso"] == 1


def test_pushup_hip_sag_in_cm():
    result = run("pushup", synth.pushup(4, sag=6), cm_per_px=synth.CM_PER_PX)
    assert result.reps[1].values["hips"] == pytest.approx(6, abs=0.7)
    assert result.reps[1].grades["hips"] == 1


def test_scale_from_standing_height():
    result = run("curl", synth.curl(3))
    assert result.scale_source == "standing height"
    assert result.cm_per_px == pytest.approx(synth.CM_PER_PX, rel=0.02)


def test_scale_from_limbs_when_never_standing():
    result = run("row", synth.row(3))
    assert result.scale_source == "limb lengths"
    assert result.cm_per_px == pytest.approx(synth.CM_PER_PX, rel=0.05)


def test_video_ending_mid_rep_leaves_the_missing_part_unscored():
    marks = synth.curl(3, tail=0, rest=0)
    last = run("curl", marks[: -int(1.0 * 30)]).reps[-1]
    assert last.cut_end and last.partial
    assert last.phases["lowering"] is None
    assert last.values["lowering"] is None and last.grades["lowering"] is None
    assert last.values["bottom"] is None


def test_window_limits_the_search():
    marks = synth.curl(6)
    assert len(run("curl", marks, window=(0, len(marks) // 2)).reps) < 6


def test_other_movement_before_the_set_is_ignored():
    walk = synth.curl(1, lead=0, tail=0)[:1].repeat(150, 0)
    walk[:, :, 0] += np.linspace(200, 0, 150)[:, None]
    assert len(run("curl", np.concatenate([walk, synth.curl(4)])).reps) == 4


def test_front_view_is_refused():
    marks = synth.curl(3)
    for j in (11, 13, 15, 17, 19, 23, 25, 27, 29, 31):
        marks[:, j, 0] += 90
        marks[:, j + 1, 0] -= 90
    with pytest.raises(FormCoachError, match="side"):
        run("curl", marks)


def test_wrong_exercise_is_refused():
    with pytest.raises(FormCoachError, match="--exercise"):
        run("pushup", synth.curl(3))


def test_nobody_in_the_video_is_refused():
    with pytest.raises(FormCoachError):
        run("curl", np.full((200, 33, 4), np.nan))


def test_body_leaving_the_frame_gives_a_warning():
    marks = synth.curl(3)
    marks[:, 25:33, 1] += 300
    assert any("frame" in w for w in run("curl", marks).warnings)


@pytest.mark.parametrize("bad", [0, 30, 400])
def test_impossible_height_is_refused(bad):
    with pytest.raises(FormCoachError, match="height"):
        run("curl", synth.curl(2), height_cm=bad)


def test_row_direction_is_right_when_looking_down_or_back():
    marks = synth.row(4, rise=14)
    marks[:, :7, 0] = marks[:, 7:8, 0] + 15  # nose behind the ear
    assert run("row", marks).reps[1].values["torso"] == pytest.approx(14, abs=1.5)


def test_picking_up_the_weight_is_not_a_rep():
    pickup = synth.row(1, reach=0.65, lead=0.5, tail=2.0)
    assert len(run("row", np.concatenate([pickup, synth.row(5)])).reps) == 5


def test_a_short_last_rep_still_counts():
    tired = synth.row(1, reach=0.65, lead=0, tail=1.0)
    result = run("row", np.concatenate([synth.row(5, tail=0), tired]))
    assert len(result.reps) == 6
    assert result.reps[-1].grades["top"] == 2


def test_putting_the_weight_down_does_not_spoil_the_last_rep():
    marks = synth.row(4, tail=0, rest=0, lower=1.2)
    marks = marks[: -int(0.6 * 30)]  # halfway down, the arm keeps going to the floor
    down = marks[-1:].repeat(45, 0)
    q = np.linspace(0, 1, 46)[1:, None]
    down[:, :23, 1] += 450 * q
    down[:, 23:25, 1] += 120 * q
    last = run("row", np.concatenate([marks, down]), cm_per_px=synth.CM_PER_PX).reps[-1]
    assert last.cut_end and last.values["lowering"] is None
    assert last.grades["hips"] == 0 and last.values["hips"] < 6


def hips_off(marks, first, cm):
    """Push the hips up (negative cm) or down, frame by frame from `first`."""
    out = marks.copy()
    out[first : first + len(cm), 23:25, 1] += np.asarray(cm)[:, None] / synth.CM_PER_PX
    return out


def test_settling_into_the_first_pushup_costs_nothing():
    clean = synth.pushup(4)
    marks = hips_off(clean, 0, np.r_[np.full(30, -12), np.linspace(-12, 0, 12)])  # in line by a third of the way down
    want, got = (run("pushup", m, cm_per_px=synth.CM_PER_PX) for m in (clean, marks))
    assert [r.score for r in got.reps] == [r.score for r in want.reps]


def test_hips_that_never_line_up_still_cost_points_in_the_first_pushup():
    rep = run("pushup", synth.pushup(4, sag=6), cm_per_px=synth.CM_PER_PX).reps[0]
    assert rep.grades["hips"] == 1


def test_hips_that_drop_on_the_way_up_still_cost_points_in_the_first_pushup():
    marks = hips_off(synth.pushup(4), 74, 10 * np.sin(np.linspace(0, np.pi, 16)))
    rep = run("pushup", marks, cm_per_px=synth.CM_PER_PX).reps[0]
    assert rep.grades["hips"] == 2


def test_hips_out_of_line_at_the_start_of_a_later_pushup_still_cost_points():
    clean = synth.pushup(4)
    second = run("pushup", clean, cm_per_px=synth.CM_PER_PX).reps[1].start
    marks = hips_off(clean, second - 6, np.r_[np.full(8, -12), np.linspace(-12, 0, 10)])
    assert run("pushup", marks, cm_per_px=synth.CM_PER_PX).reps[1].grades["hips"] == 2
