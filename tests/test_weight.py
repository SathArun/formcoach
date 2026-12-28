"""The weight lifted is remembered with every set."""

import pytest
from test_chart import saved
from test_history import clip, curl, day  # noqa: F401  clip is a fixture
from test_settings import score  # noqa: F401  a fixture
from test_workout import gym  # noqa: F401  a fixture

from formcoach import FormCoachError, chart, cli, history


@pytest.mark.parametrize("text, kg", [("10", 10), (" 12,5 ", 12.5), ("7.5 kg", 7.5), ("0", 0), ("", None),
                                      (None, None)])
def test_reading_a_weight(text, kg):
    assert history.kilos(text) == kg


@pytest.mark.parametrize("text", ["heavy", "-5", "nan", "inf", "501", "10 lb"])
def test_an_impossible_weight_is_refused(text):
    with pytest.raises(FormCoachError, match="kilograms"):
        history.kilos(text)


def test_the_weight_is_saved_and_shown(score):  # noqa: F811
    code, _ = score("curl", "--height", "165", "--weight", "12.5")
    assert code == 0 and history.load()[0]["weight"] == 12.5
    assert "12.5 kg" in history.report("me")


def test_a_bad_weight_is_found_before_the_slow_part(score, monkeypatch):  # noqa: F811
    monkeypatch.setattr("formcoach.cli.probe", lambda *a: pytest.fail("too late"))
    code, said = score("curl", "--height", "165", "--weight", "heavy")
    assert code == 1 and "kilograms" in said


def test_scoring_again_without_a_weight_keeps_the_old_one(clip):  # noqa: F811
    f = clip("a.mp4", "a")
    history.save(curl(), f, day(1), "me", weight=10)
    history.save(curl(), f, day(1), "me")
    assert history.load()[0]["weight"] == 10
    history.save(curl(), f, day(1), "me", weight=0)
    assert history.load()[0]["weight"] == 0


def test_no_weight_column_when_no_weight_is_known(clip):  # noqa: F811
    history.save(curl(), clip("a.mp4", "a"), day(1), "me")
    assert "Weight" not in history.report("me") and "kg" not in history.report("me")


def test_progress_says_that_the_weight_changed(clip):  # noqa: F811
    history.save(curl(), clip("a.mp4", "a"), day(1), "me", weight=10)
    history.save(curl(swing=18), clip("b.mp4", "b"), day(2), "me", weight=12.5)
    assert "10 kg to 12.5 kg" in history.report("me")
    history.save(curl(), clip("c.mp4", "c"), day(3), "me")  # not known for the latest set: nothing to compare
    assert "10 kg to" not in history.report("me")


def test_the_set_before_is_mentioned_with_both_weights(clip, capsys):  # noqa: F811
    history.save(curl(), clip("a.mp4", "a"), day(1), "me", weight=10)
    args = cli.parser().parse_args([str(clip("b.mp4", "b")), "--exercise", "curl", "--date", "2026-12-05",
                                    "--weight", "12"])
    cli.remember(args, curl())
    said = capsys.readouterr().out
    assert "with 10 kg" in said and "with 12 kg" in said


def test_the_chart_mentions_the_weight():
    sets = saved((1, "curl", 80, {}), (8, "curl", 76, {}))
    assert "kg" not in chart.words(sets, "curl")["delta"]
    sets[0]["weight"], sets[1]["weight"] = 10, 12.5
    assert chart.words(sets, "curl")["delta"].endswith("10 kg to 12.5 kg")


def test_a_folder_asks_for_the_weight_of_every_set(gym):  # noqa: F811
    gym.add("a curl.mp4", "curl")
    gym.add("b curl.mp4", "curl")
    code, said, _ = gym("", "", weights=("12,5", "lots", ""))
    assert code == 0 and "kilograms" in said
    assert {s["video"]: s["weight"] for s in history.load()} == {"a curl.mp4": 12.5, "b curl.mp4": None}


def test_skipped_videos_are_not_asked_for_a_weight(gym):  # noqa: F811
    gym.add("curl.mp4", "curl")
    assert gym("s", weights=())[0] == 0
