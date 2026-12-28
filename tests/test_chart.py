"""The progress picture."""

import datetime as dt
import json

import numpy as np
import pytest
from PIL import Image

from formcoach import FormCoachError, chart, cli, history


def saved(*sets):
    """Write sets of (day, exercise, score, values) to the progress file."""
    out = [{"id": str(n), "when": dt.datetime(2026, 11, 1).isoformat()[:8] + f"{day:02d}T09:00:00", "person": "me",
            "exercise": exercise, "video": "private_name.mp4", "reps": 10, "score": score, "scoring": history.SCORING,
            "values": values} for n, (day, exercise, score, values) in enumerate(sets)]
    history.write_json(history.path(), {"version": 1, "sets": out})
    return out


CURLS = [(1, "curl", 70, {"swing": 12}), (8, "curl", 76, {"swing": 9}), (20, "curl", 84, {"swing": 6})]


def test_command_saves_a_picture_and_never_overwrites(tmp_path, capsys):
    saved(*CURLS)
    target = tmp_path / "me.png"
    for _ in range(2):
        assert cli.main(["progress", "--chart", str(target)]) == 0
    assert Image.open(target).width == Image.open(tmp_path / "me_v2.png").width == chart.WIDTH
    assert "me_v2.png" in capsys.readouterr().err


def test_only_png_files(tmp_path, capsys):
    saved(*CURLS)
    assert cli.main(["progress", "--chart", str(tmp_path / "me.txt")]) == 1
    assert ".png" in capsys.readouterr().err


def test_a_better_score_is_drawn_higher_and_a_later_set_further_right():
    spots = chart.spots(saved(*CURLS), (0, 0, 1000, 400))
    xs, ys = zip(*spots)
    assert xs[0] < xs[1] < xs[2] and ys[0] > ys[1] > ys[2]
    assert (xs[1] - xs[0]) / (xs[2] - xs[0]) == pytest.approx(7 / 19, abs=0.01)  # true to the calendar
    assert all(0 <= x <= 1000 and 0 <= y <= 400 for x, y in spots)


@pytest.mark.parametrize("scores", [[80], [80, 80], [0, 100], [31, 30]])
def test_every_score_fits(scores):
    spots = chart.spots(saved(*[(1, "curl", s, {}) for s in scores]), (0, 0, 1000, 400))
    assert all(0 <= x <= 1000 and 0 <= y <= 400 for x, y in spots)


def test_one_panel_for_each_exercise():
    saved(*CURLS)
    one = chart.picture("me").height
    saved(*CURLS, (3, "row", 75, {}))
    assert chart.picture("me").height > one
    assert chart.picture("me", "row").height < chart.picture("me").height


def test_words_say_what_changed():
    saved(*CURLS)
    words = chart.words(history.load(), "curl")
    assert words["delta"] == "+14 since 1 Nov 2026"
    assert "No torso swing" in words["note"] and "12°" in words["note"] and "6°" in words["note"]
    saved(CURLS[0])
    assert "another set" in chart.words(history.load(), "curl")["note"]


def test_the_biggest_change_comes_first():
    values = {"bottom": 149, "swing": 12, "lowering": 0.9}, {"bottom": 145, "swing": 9.9, "lowering": 1.6}
    saved((1, "curl", 70, values[0]), (9, "curl", 80, values[1]))
    assert chart.words(history.load(), "curl")["note"].startswith("Lowering")


def test_scores_from_the_old_scale_are_left_out():
    sets = saved(*CURLS)
    del sets[0]["scoring"]
    history.write_json(history.path(), {"version": 1, "sets": sets})
    assert chart.words(chart.comparable("me"), "curl")["delta"] == "+8 since 8 Nov 2026"


def test_nothing_to_draw_is_explained():
    with pytest.raises(FormCoachError, match="No sets"):
        chart.picture("me")


def test_the_line_is_really_drawn():
    saved(*CURLS)
    blue = np.abs(np.asarray(chart.picture("me").convert("RGB")).astype(int) - chart.BLUE).sum(2) < 40
    assert blue.sum() > 1000


def test_no_video_name_in_the_words():
    saved(*CURLS)
    assert "private_name" not in json.dumps(chart.words(history.load(), "curl"))
