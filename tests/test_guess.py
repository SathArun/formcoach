"""Suggesting the exercise from a quick look at the video."""

import json

import numpy as np
import pytest
import synth
from test_precheck import SETS, some

from formcoach import tracking
from formcoach.guess import SAMPLES, guess, main
from formcoach.pose import ELBOW, HIP, KNEE, SHOULDER, WRIST


def quick(marks):
    return some(marks, SAMPLES)


def says(marks):
    return guess(quick(marks), 1280, 1280)


@pytest.mark.parametrize("exercise", SETS)
def test_every_exercise_is_recognised_from_both_sides(exercise):
    marks = SETS[exercise](5)
    assert says(marks) == exercise
    assert says(synth.mirror(marks, 1280)) == exercise
    assert says(synth.noisy(marks, px=6)) == exercise


@pytest.mark.parametrize("exercise", SETS)
def test_walking_in_and_out_does_not_matter(exercise):
    """A third of the video shows someone standing, first facing the camera and later from the side."""
    front, side = synth.curl_front(1)[:20], synth.curl(1)[:20]
    marks = quick(SETS[exercise](5))[::1]
    marks[:8], marks[-8:] = front[:8], side[:8]
    assert guess(marks, 1280, 1280) == exercise


def still(marks):
    return np.repeat(marks[:1], 60, axis=0)


@pytest.mark.parametrize("exercise", SETS)
def test_someone_who_does_not_move_gives_no_suggestion(exercise):
    assert says(still(SETS[exercise](1))) is None


def test_too_little_to_go_on_gives_no_suggestion():
    marks = np.full((SAMPLES, 33, 4), np.nan)
    assert guess(marks, 1280, 1280) is None
    marks[:4] = synth.curl(1)[20:24]
    assert guess(marks, 1280, 1280) is None


def test_a_deadlift_with_bent_knees_is_not_called_a_romanian_one():
    assert says(synth.rdl(5, knee=95)) is None


def test_straight_arms_going_up_from_the_front_are_not_a_curl():
    """A lateral raise."""
    marks = quick(synth.curl_front(5))
    for n, frame in enumerate(marks):
        up = np.radians(90 * (n % 8) / 7)
        for side, way in ((0, 1), (1, -1)):
            out = np.array([way * np.sin(up), np.cos(up)])
            for joint, far in ((ELBOW, 110), (WRIST, 220)):
                frame[joint + side, :2] = frame[SHOULDER + side, :2] + far * out
    assert guess(marks, 1280, 1280) is None


def test_the_suggestion_always_passes_the_camera_check():
    from formcoach.precheck import look

    for marks in (make(5) for make in SETS.values()):
        assert look(quick(marks), 1280, 1280, says(marks)) == []


def test_knees_are_what_tells_sitting_from_standing():
    marks = quick(synth.press_standing(5))
    marks[:, KNEE:KNEE + 2, 0] -= 150
    assert guess(marks, 1280, 1280) != "press-standing"


def test_picking_up_the_weight_does_not_turn_a_curl_into_a_deadlift():
    marks = quick(synth.curl(5))
    down = synth.rdl(1)
    marks[:7] = down[np.argsort(-down[:, SHOULDER, 1])[:7]]
    assert guess(marks, 1280, 1280) in ("curl", None)


def test_a_view_between_side_and_front_gives_no_press():
    marks = quick(synth.press_standing(5))
    middle = marks[:, [SHOULDER, SHOULDER + 1], 0].mean(1)
    torso = np.linalg.norm(marks[0, SHOULDER, :2] - marks[0, HIP, :2])
    marks[:, SHOULDER, 0], marks[:, SHOULDER + 1, 0] = middle + 0.21 * torso, middle - 0.21 * torso
    assert guess(marks, 1280, 1280) is None


def test_the_command_answers_for_every_video_even_a_broken_one(tmp_path, monkeypatch, capsys):
    from test_video import make_clip

    good, bad = make_clip(tmp_path / "ü.mp4", 60, audio=False), tmp_path / "bad.mp4"
    bad.write_text("broken")
    monkeypatch.setattr(tracking, "glimpse", lambda path, first, last, count=24: some(synth.curl(5), count))
    main([str(bad), str(good)])
    assert [json.loads(line) for line in capsys.readouterr().out.splitlines()] == [[str(bad), None],
                                                                                  [str(good), "curl"]]


def test_standing_between_squats_with_bent_arms_is_not_a_curl():
    marks = quick(synth.curl(5))
    top = marks[np.argmin(marks[:, WRIST, 1])].copy()  # the arms stay bent
    marks[:] = top
    marks[:4] = quick(synth.curl(5))[:4]  # picking it up with straight arms
    for n, frame in enumerate(marks[4:]):
        down = np.radians((0, 0, 0, 0, 0, 0, 45, 85)[n % 8])  # most of the time standing, as in a real set
        for side in (0, 1):
            hip, knee = frame[HIP + side, :2].copy(), frame[KNEE + side, :2].copy()
            far = np.linalg.norm(hip - knee)
            moved = knee + far * np.array([-np.sin(down), -np.cos(down)]) - hip
            for joint in (SHOULDER, ELBOW, WRIST, HIP):
                frame[joint + side, :2] += moved
    assert guess(marks, 1280, 1280) == "squat-goblet"


def test_rowing_face_down_with_the_body_of_a_pushup_is_a_row():
    marks = quick(synth.pushup(5))
    first = marks[0].copy()
    for frame in marks:
        for side in (0, 1):
            arm = [frame[joint + side, :2] - frame[SHOULDER + side, :2] for joint in (ELBOW, WRIST)]
            for joint in range(33):
                if joint % 2 == (SHOULDER + side) % 2:
                    frame[joint] = first[joint]
            for joint, way in zip((ELBOW, WRIST), arm):
                frame[joint + side, :2] = first[SHOULDER + side, :2] + way
    assert guess(marks, 1280, 1280) == "row-incline"


def test_the_start_and_the_end_of_the_video_are_left_out(tmp_path, monkeypatch):
    from test_video import make_clip

    asked = []
    monkeypatch.setattr(tracking, "glimpse", lambda path, *part: asked.append(part[:2]) or some(synth.curl(5), SAMPLES))
    main([str(make_clip(tmp_path / "a.mp4", 60, audio=False))])
    assert asked == [(9, 51)]
