"""Standing overhead press (side view) and pull-up (front or back view)."""

import numpy as np
import pytest
import synth
from test_analysis import run

from formcoach import FormCoachError
from formcoach.report import as_text
from formcoach.scoring import load_limits
from formcoach.workout import suggest

CM = synth.CM_PER_PX
MOVES = {"press-standing": synth.press_standing, "pullup": synth.pullup}


def test_limits_are_the_ones_from_the_prompt():
    numbers = lambda ex: {key: (x.good, x.bad) for key, x in load_limits()[ex].items()}
    assert numbers("press-standing") == {"lockout": (165, 155), "midfoot": (5, 9), "stack": (5, 10), "lean": (8, 15),
                                         "lowering": (1.0, 0.6)}
    assert numbers("pullup") == {"hang": (160, 150), "top": (65, 80), "height": (3, 6), "swing": (6, 10),
                                 "squeeze": (0.25, 0.1), "lowering": (1.5, 1.0)}


@pytest.mark.parametrize("exercise", MOVES)
@pytest.mark.parametrize("reps", [1, 2, 6, 12])
def test_counts_every_rep_from_the_very_first_lift(exercise, reps):
    result = run(exercise, synth.noisy(MOVES[exercise](reps)))
    assert len(result.reps) == reps and not any(r.partial for r in result.reps)


@pytest.mark.parametrize("exercise", MOVES)
def test_clean_reps_score_100(exercise):
    result = run(exercise, MOVES[exercise](4, lower=2.2))
    assert [r.score for r in result.reps] == [100] * 4, [r.values for r in result.reps]


@pytest.mark.parametrize("exercise, setting, key, value, near", [
    ("press-standing", {"high": 0.94}, "lockout", 141, 3),
    ("press-standing", {"ahead": 9}, "stack", 9, 1),
    ("press-standing", {"ahead": 9}, "midfoot", 9 - 13 * CM, 1),
    ("press-standing", {"lean": 12}, "lean", 12, 1),
    ("press-standing", {"lower": 0.8}, "lowering", 0.7, 0.15),
    ("pullup", {"hang": 153}, "hang", 153, 2),
    ("pullup", {"top": 75}, "top", 75, 2),
    ("pullup", {"sway": 8}, "swing", 8, 1),
    ("pullup", {"pause": 0, "lift": 0.4, "lower": 0.6}, "squeeze", 0.14, 0.09),
    ("pullup", {"lower": 1.0}, "lowering", 0.9, 0.15),
])
def test_measures_each_fault(exercise, setting, key, value, near):
    rep = run(exercise, MOVES[exercise](4, **setting), cm_per_px=CM).reps[1]
    assert rep.values[key] == pytest.approx(value, abs=near)
    assert rep.grades[key] in (1, 2)


@pytest.mark.parametrize("exercise", MOVES)
def test_the_other_side_gives_the_same_scores(exercise):
    marks = MOVES[exercise](3)
    a, b = run(exercise, marks), run(exercise, synth.mirror(marks))
    assert [r.score for r in a.reps] == [r.score for r in b.reps]


def test_pullups_from_behind_score_the_same():
    a, b = (run("pullup", synth.pullup(3, sway=8, top=70, behind=behind)) for behind in (False, True))
    assert [r.score for r in a.reps] == [r.score for r in b.reps]


def test_later_pullups_are_compared_with_the_height_of_the_first():
    marks = np.concatenate([synth.pullup(2, top=50, tail=0), synth.pullup(2, top=70, lead=0)])
    heights = [r.values["height"] for r in run("pullup", marks, cm_per_px=CM).reps]
    lower = (np.sqrt(synth.reach_at(70)**2 - 40**2) - np.sqrt(synth.reach_at(50)**2 - 40**2)) * CM
    assert heights == pytest.approx([0, 0, lower, lower], abs=0.7) and lower > 6


def test_a_moving_phone_does_not_change_pullups():
    marks = synth.pullup(4)
    moved = marks.copy()
    moved[..., 1] += np.linspace(0, 120, len(marks))[:, None]
    a, b = run("pullup", marks, cm_per_px=CM), run("pullup", moved, cm_per_px=CM)
    assert [r.score for r in a.reps] == [r.score for r in b.reps]


def test_pullup_scale_comes_from_the_arms_so_bent_knees_do_not_matter():
    marks = synth.pullup(4)
    bent = marks.copy()
    bent[:, 27:33, 1] -= 0.8 * synth.SHIN  # the shins point away from the camera
    a, b = run("pullup", marks), run("pullup", bent)
    assert a.scale_source == "arm length" and a.cm_per_px == pytest.approx(b.cm_per_px)
    assert a.cm_per_px == pytest.approx(CM, rel=0.03)


def test_jumping_up_to_the_bar_and_letting_go_are_not_pullups():
    hang = synth.pullup(5)
    stand = np.repeat(synth.curl_front(1)[:1], 45, axis=0)
    step = lambda a, b, n=8: a + (b - a) * np.linspace(0, 1, n)[:, None, None]
    marks = np.concatenate([stand, step(stand[-1], hang[0]), hang, step(hang[-1], stand[0]), stand])
    result = run("pullup", marks)
    assert len(result.reps) == 5 and min(r.score for r in result.reps) >= 97


def test_cleaning_the_bar_to_the_shoulders_is_not_a_press():
    press = synth.press_standing(4)
    curl = synth.curl(1, tail=0)
    down = curl[:1] + (press[:1, 23:24] - curl[:1, 23:24]) * [1, 1, 0, 0]  # standing in the same place
    ramp = down + (press[0] - down) * np.linspace(0, 1, 20)[:, None, None]
    marks = np.concatenate([np.repeat(down, 30, axis=0), ramp, press, ramp[::-1]])
    assert len(run("press-standing", marks).reps) == 4


def test_a_side_view_of_a_pullup_is_refused_without_naming_an_exercise_that_does_not_exist():
    marks = synth.pullup(3)
    marks[..., 0] = 360 + (marks[..., 0] - 360) * 0.3
    with pytest.raises(FormCoachError, match="front or back") as e:
        run("pullup", marks)
    assert "None" not in str(e.value)


def test_a_front_view_of_a_standing_press_is_refused():
    marks = synth.press_standing(3)
    marks[:, 12, 0] += 120
    marks[:, 24, 0] += 80
    with pytest.raises(FormCoachError, match="from the side"):
        run("press-standing", marks)


def test_a_seated_press_is_not_a_standing_one():
    with pytest.raises(FormCoachError):
        run("press-standing", synth.press(3))


def test_pullup_says_what_it_cannot_see():
    assert any("forward and back" in w for w in run("pullup", synth.pullup(2)).warnings)


@pytest.mark.parametrize("exercise", MOVES)
def test_the_pause_at_the_top_is_not_called_a_squeeze(exercise):
    text = as_text(run(exercise, MOVES[exercise](2)))
    assert "Top hold" in text and "Squeeze" not in text


@pytest.mark.parametrize("name, exercise", [
    ("Pull-ups.mp4", "pullup"), ("chin up 2.mov", "pullup"), ("OHP.mp4", "press-standing"),
    ("Standing_Press.mp4", "press-standing"), ("military press.mp4", "press-standing"),
    ("Shoulder_Press.MP4", "press"), ("pushup.mp4", "pushup")])
def test_file_names_give_the_right_hint(name, exercise):
    assert suggest(name) == exercise


def test_getting_on_the_bar_with_bent_arms_is_not_rep_one():
    """Otherwise every later rep would be marked down for not reaching that height."""
    halfway_up = synth.pullup(1, top=30, lead=0, tail=0)[14:]  # the arms bend more on the jump, then straighten
    marks = np.concatenate([halfway_up, synth.pullup(5)])
    result = run("pullup", marks)
    assert len(result.reps) == 5
    assert max(r.values["height"] for r in result.reps) < 1


@pytest.mark.parametrize("exercise", MOVES)
@pytest.mark.parametrize("shift", [0, 0.25, 0.5, 0.75])
def test_reps_without_any_stop_in_between_are_whole(exercise, shift):
    """The hands can turn around so fast that they never look still in any single frame."""
    fine = MOVES[exercise](6, lift=0.6, lower=0.6, rest=0, fps=120)
    marks = fine[int(4 * shift):: 4]  # 30 frames per second, with the turnaround between two frames
    assert [r.partial for r in run(exercise, marks).reps] == [False] * 6
