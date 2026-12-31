"""A quick look at the video before the slow part."""

import numpy as np
import pytest
import synth
from test_workout import gym  # noqa: F401  the made-up folder

from formcoach import FormCoachError, cli, history, precheck, tracking
from formcoach.precheck import WrongView, look


def some(marks, count=24):
    return marks[np.linspace(0, len(marks) - 1, count).astype(int)]


SETS = {"curl": synth.curl, "row": synth.row, "pushup": synth.pushup, "rdl": synth.rdl, "press": synth.press,
        "triceps": synth.triceps, "curl-front": synth.curl_front, "press-angle": synth.press_angle,
        "press-standing": synth.press_standing, "pullup": synth.pullup, "squat-goblet": synth.squat_goblet,
        "row-incline": synth.row_incline, "press-incline": synth.press_incline}


@pytest.mark.parametrize("exercise", SETS)
def test_a_good_view_passes_without_a_word(exercise):
    assert look(some(SETS[exercise](5)), 1280, 1280, exercise) == []
    assert look(some(synth.mirror(SETS[exercise](5), 1280)), 1280, 1280, exercise) == []


@pytest.mark.parametrize("filmed, exercise, use", [
    ("curl-front", "curl", "curl-front"), ("curl", "curl-front", "--exercise curl"),
    ("press-angle", "press", "press-angle"), ("press", "press-angle", "--exercise press")])
def test_the_wrong_view_is_refused_and_names_the_right_exercise(filmed, exercise, use):
    with pytest.raises(WrongView, match=use):
        look(some(SETS[filmed](5)), 720, 1280, exercise)


def test_turning_to_the_camera_before_a_side_view_set_is_fine():
    marks = np.concatenate([some(synth.curl_front(3), 8), some(synth.curl(5), 16)])
    assert look(marks, 720, 1280, "curl") == []


def test_cut_off_feet_give_a_warning_not_a_refusal():
    marks = synth.curl(5)
    marks[:, 25:33, 1] += 300
    assert any("outside the frame" in w for w in look(some(marks), 720, 1280, "curl"))


def test_too_little_to_go_on_says_nothing():
    marks = np.full((24, 33, 4), np.nan)
    assert look(marks, 720, 1280, "curl") == []
    marks[:3] = synth.curl_front(1)[:3]
    assert look(marks, 720, 1280, "curl") == []


def test_a_bad_view_stops_before_the_slow_part(gym, monkeypatch):  # noqa: F811
    gym.add("a.mp4", "curl")
    monkeypatch.setattr(tracking, "glimpse", lambda *a, **k: some(synth.curl_front(5)))
    monkeypatch.setattr(tracking, "track", lambda *a, **k: pytest.fail("tracked anyway"))
    assert cli.main([str(gym.path / "a.mp4"), "--exercise", "curl", "--height", "165"]) == 1


def test_in_a_folder_a_bad_view_can_be_corrected_at_once(gym, monkeypatch):  # noqa: F811
    gym.add("a curl.mp4", "curl_front")
    monkeypatch.setattr(tracking, "glimpse", lambda *a, **k: some(synth.curl_front(5)))
    code, said, asked = gym("", "curl-front")
    assert code == 0 and len(asked) == 2 and "front" in said
    assert history.load()[0]["exercise"] == "curl-front"


def test_in_a_folder_enter_gives_up_on_a_bad_view(gym, monkeypatch):  # noqa: F811
    gym.add("a curl.mp4", "curl_front")
    monkeypatch.setattr(tracking, "glimpse", lambda *a, **k: some(synth.curl_front(5)))
    code, said, _ = gym("", "")
    assert code == 1 and "Not scored: a curl.mp4" in said and history.load() == []


def test_several_videos_are_checked_for_the_window(monkeypatch, capsys, tmp_path):
    import json
    import types

    monkeypatch.setattr(precheck, "probe", lambda path: types.SimpleNamespace(frames=100, width=720, height=1280))
    monkeypatch.setattr(tracking, "glimpse", lambda path, *a, **k: some(
        synth.curl_front(5) if path.name == "front.mp4" else synth.curl(5)))
    precheck.main(["curl", "front.mp4", "curl", "side.mp4"])
    front, side = map(json.loads, capsys.readouterr().out.splitlines())
    assert front[0] == "front.mp4" and "--exercise curl-front" in front[1] and side == ["side.mp4", None, []]


def test_a_video_that_cannot_be_read_does_not_stop_the_check(capsys, tmp_path):
    import json

    precheck.main(["curl", str(tmp_path / "none.mp4")])
    assert "not found" in json.loads(capsys.readouterr().out)[1]


def test_an_unexpected_error_does_not_stop_the_answers_for_the_window(monkeypatch, capsys):
    import json

    from formcoach import guess

    def broken(path):
        raise RuntimeError("the tracker failed")
    monkeypatch.setattr(precheck, "probe", broken)
    monkeypatch.setattr(guess, "probe", broken)
    precheck.main(["curl", "a.mp4", "curl", "b.mp4"])
    guess.main(["a.mp4", "b.mp4"])
    assert [json.loads(line)[:2] for line in capsys.readouterr().out.splitlines()] == [
        ["a.mp4", "the tracker failed"], ["b.mp4", "the tracker failed"], ["a.mp4", None], ["b.mp4", None]]


def test_errors_are_ordinary_formcoach_errors():
    assert issubclass(WrongView, FormCoachError)
