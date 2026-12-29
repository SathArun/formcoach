"""The gym card: what to fix in the chosen exercises, to take along on a phone."""

import datetime as dt
import json

import pytest
import synth
from test_chart import saved

from formcoach import FormCoachError, card, history
from formcoach.analysis import analyze
from formcoach.overlay import text_width
from formcoach.report import fixes
from formcoach.scoring import load_limits

ROW = (3, "row", 75, {"squeeze": 0.08, "lowering": 0.82, "torso": 11})
RDL = (4, "rdl", 80, {"lowering": 0.97, "knee": 141})
CURL = (5, "curl", 95, {"swing": 3})


def test_the_latest_set_of_each_exercise_counts():
    saved((1, "row", 60, {"torso": 30}), ROW, RDL)
    cards = card.cards("me")
    assert [c.exercise for c in cards] == ["rdl", "row"]  # the exercise done last comes first
    row = cards[1]
    assert (row.day, row.score) == (dt.date(2026, 11, 3), 75)
    assert [(f.do, f.numbers) for f in row.fixes] == [("Hold the top", "0.08 s now, aim for 0.4 s+"),
                                                      ("Lower slower", "0.82 s down, aim for 1.5 s+")]  # two at most


def test_only_the_chosen_exercises_of_this_person():
    sets = saved(ROW, RDL, CURL)
    sets[0]["person"] = "Sam"
    history.write_json(history.path(), {"version": 1, "sets": sets})
    assert [c.exercise for c in card.cards("me", ["curl", "row"])] == ["curl"]
    assert [c.exercise for c in card.cards("Sam")] == ["row"]


def test_a_new_set_keeps_the_fixes_of_its_report(tmp_path):
    video = tmp_path / "a.mp4"
    video.write_text("a")
    result = analyze(synth.curl(3, lower=0.9, swing=18), 30, synth.W, synth.H, "curl", 165)
    history.save(result, video, dt.datetime(2026, 12, 1, 9), "me", 12.5)
    mine, = card.cards("me")
    assert [f"{f.do}, {f.numbers}" for f in mine.fixes] == [f.advice for f in fixes(result)[:2]]
    assert mine.weight == 12.5


def test_saved_fixes_win_over_averages():
    sets = saved(ROW)
    sets[0]["fixes"] = [{"advice": "Pull higher, elbow 99°, aim for 90° or less", "lost": 3}]
    history.write_json(history.path(), {"version": 1, "sets": sets})
    assert [f.do for f in card.cards("me")[0].fixes] == ["Pull higher"]


def test_what_several_exercises_share_comes_first():
    saved(ROW, RDL, CURL)
    cards = card.cards("me")
    assert card.shared(cards) == ("Lower slower", 2)
    assert card.shared(cards[:1]) is None
    assert "In 2 of 3 exercises: Lower slower" in card.as_text(cards, "me")


def test_the_text_can_be_read_without_formcoach():
    saved(ROW, CURL)
    said = card.as_text(card.cards("me"), "me", dt.date(2026, 11, 9))
    assert "9 Nov 2026" in said and "ROW" in said and "3 Nov 2026, 75 points" in said
    assert "1. Hold the top, 0.08 s now, aim for 0.4 s+" in said
    assert "Nothing to fix" in said  # the curl
    assert "private_name" not in said and "medical" in said


def test_an_old_score_is_not_shown():
    sets = saved(ROW)
    del sets[0]["scoring"]
    history.write_json(history.path(), {"version": 1, "sets": sets})
    assert "75" not in card.as_text(card.cards("me"), "me")


def test_the_picture_is_phone_wide_and_grows_with_every_exercise():
    saved(ROW, RDL, CURL)
    cards = card.cards("me")
    whole, one = card.picture(cards, "me"), card.picture(cards[:1], "me")
    assert whole.width == one.width == 1080 and whole.height > one.height
    assert sum(card.picture(cards, "me", dark=True).getpixel((2, 2))) < 150 < sum(whole.getpixel((2, 2)))


def test_every_possible_advice_fits():
    for limits in load_limits().values():
        for limit in limits.values():
            fix = card.split(limit.advice(limit.bad))
            assert text_width(fix.do, card.BIG) < card.ROOM, fix
            assert text_width(fix.numbers, card.SMALL, False) < card.ROOM, fix


def test_nothing_chosen_is_explained():
    with pytest.raises(FormCoachError, match="exercise"):
        card.picture([], "me")


def test_the_progress_file_has_no_more_than_needed(tmp_path):
    video = tmp_path / "a.mp4"
    video.write_text("a")
    history.save(analyze(synth.curl(3, swing=18), 30, synth.W, synth.H, "curl", 165), video,
                 dt.datetime(2026, 12, 1), "me")
    assert set(json.loads(history.path().read_text(encoding="utf-8"))["sets"][0]["fixes"][0]) == {"advice", "lost"}
