"""Progress over time."""

import datetime as dt

import pytest
import synth

from formcoach import FormCoachError, cli, history
from formcoach.analysis import analyze


def curl(**kw):
    return analyze(synth.curl(3, lower=2.2, **kw), 30, synth.W, synth.H, "curl", 165)


def day(n, hour=9):
    return dt.datetime(2026, 12, n, hour)


@pytest.fixture
def clip(tmp_path):
    def make(name, content):
        f = tmp_path / name
        f.write_bytes(content.encode())
        return f
    return make


def test_shows_improvement(clip):
    history.save(curl(swing=18), clip("a.mp4", "a"), day(1), "me")
    history.save(curl(swing=8), clip("b.mp4", "b"), day(15), "me")
    text = history.report("me")
    line = next(x for x in text.splitlines() if "No torso swing" in x)
    assert "18°" in line and "8°" in line and "better" in line
    assert text.index("2026-12-01") < text.index("2026-12-15")


def test_getting_worse_and_tiny_changes_are_named_honestly(clip):
    history.save(curl(swing=8, drift=20), clip("a.mp4", "a"), day(1), "me")
    history.save(curl(swing=18, drift=21), clip("b.mp4", "b"), day(2), "me")
    lines = history.report("me").splitlines()
    assert "worse" in next(x for x in lines if "No torso swing" in x)
    assert "about the same" in next(x for x in lines if "Elbow pinned" in x)


def test_scoring_the_same_video_again_replaces_the_old_entry(clip):
    f = clip("a.mp4", "a")
    history.save(curl(swing=18), f, day(1), "me")
    history.save(curl(swing=17), f, day(1), "me")
    assert len(history.load()) == 1


def test_people_and_exercises_are_kept_apart(clip):
    history.save(curl(), clip("a.mp4", "a"), day(1), "me")
    history.save(curl(), clip("b.mp4", "b"), day(2), "Sam")
    row = analyze(synth.row(3), 30, synth.W, synth.H, "row", 165)
    history.save(row, clip("c.mp4", "c"), day(3), "me")
    text = history.report("me")
    assert "BICEP CURL" in text and "ROW" in text and "2026-12-02" not in text
    assert "ROW" not in history.report("me", "curl")


def test_previous_set_is_the_latest_one_before_this(clip):
    for n, swing in ((1, 18), (5, 8)):
        history.save(curl(swing=swing), clip(f"{n}.mp4", str(n)), day(n), "me")
    assert history.previous("me", "curl", day(4))["when"].startswith("2026-12-01")
    assert history.previous("me", "curl", day(1)) is None


def test_a_set_can_be_deleted(clip):
    video = clip("a.mp4", "a")
    history.save(curl(), video, day(1), "me")
    history.save(curl(), video, day(1), "Sam")
    mine = next(s for s in history.load() if s["person"] == "me")
    history.delete(mine["id"])
    assert [s["person"] for s in history.load()] == ["Sam"]
    with pytest.raises(FormCoachError, match="no longer"):
        history.delete(mine["id"])


def test_date_and_weight_can_be_corrected_and_nothing_else_changes(clip):
    video = clip("a.mp4", "a")
    history.save(curl(), video, day(5, 18), "me", 10)
    before, = history.load()
    history.correct(before["id"], dt.date(2026, 3, 1), 12.5)
    after, = history.load()
    assert after["when"] == "2026-03-01T18:00:00" and after["weight"] == 12.5  # the time of day stays
    same = lambda s: {k: v for k, v in s.items() if k not in ("when", "weight", "dated")}
    assert same(after) == same(before)
    history.correct(before["id"], dt.date(2026, 3, 1), None)
    assert history.load()[0]["weight"] is None


def test_a_corrected_date_survives_scoring_the_video_again(clip):
    video = clip("a.mp4", "a")
    history.save(curl(), video, day(5), "me")
    assert history.corrected(video, "me", "curl") is None
    saved, = history.load()
    history.correct(saved["id"], day(5).date(), 10)  # only the weight
    assert history.corrected(video, "me", "curl") is None
    history.correct(saved["id"], dt.date(2026, 3, 1), 10)
    when = history.corrected(video, "me", "curl")
    assert when == dt.datetime(2026, 3, 1, day(5).hour)
    history.save(curl(), video, when, "me")
    assert history.corrected(video, "me", "curl") == when  # and the time after that
    assert history.corrected(video, "Sam", "curl") is None


def test_no_history_yet():
    with pytest.raises(FormCoachError, match="No sets"):
        history.report("me")


def test_a_damaged_file_is_never_overwritten(clip):
    history.path().parent.mkdir(parents=True)
    history.path().write_text("{broken", encoding="utf-8")
    with pytest.raises(FormCoachError, match="damaged"):
        history.save(curl(), clip("a.mp4", "a"), day(1), "me")
    assert history.path().read_text(encoding="utf-8") == "{broken"


def test_the_file_has_numbers_only_not_video_or_folder(clip, tmp_path):
    history.save(curl(), clip("a.mp4", "a"), day(1), "me")
    assert str(tmp_path.name) not in history.path().read_text(encoding="utf-8")


def test_date_comes_from_the_video_when_it_has_one(tmp_path):
    import subprocess

    import imageio_ffmpeg
    f = tmp_path / "v.mp4"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi", "-i", "color=s=64x64:d=0.2",
                    "-metadata", "creation_time=2026-03-04T12:00:00Z", str(f)], check=True)
    want = dt.datetime(2026, 3, 4, 12, tzinfo=dt.UTC).astimezone().replace(tzinfo=None)
    assert history.recorded(f) == want


def test_progress_command(clip, capsys):
    history.save(curl(), clip("a.mp4", "a"), day(1), "me")
    assert cli.main(["progress"]) == 0
    assert "2026-12-01" in capsys.readouterr().out
    assert cli.main(["progress", "--exercise", "row"]) == 1


def forget_scale():
    """Make every saved set look like it came from version 0.2, which had hard cutoffs."""
    import json

    data = json.loads(history.path().read_text(encoding="utf-8"))
    for entry in data["sets"]:
        del entry["scoring"]
    history.path().write_text(json.dumps(data), encoding="utf-8")


def test_scores_from_the_old_scale_are_marked_and_not_compared(clip):
    history.save(curl(swing=18), clip("a.mp4", "a"), day(1), "me")
    forget_scale()
    history.save(curl(swing=8), clip("b.mp4", "b"), day(15), "me")
    assert history.previous("me", "curl", day(15)) is None
    text = history.report("me")
    old, new = (next(x for x in text.splitlines() if x.startswith(d)) for d in ("2026-12-01", "2026-12-15"))
    assert "*" in old and "*" not in new
    assert "older scoring" in text
    assert "18°" in text and "better" in text  # measurements still compare


def test_no_word_about_older_scoring_when_there_is_none(clip):
    history.save(curl(), clip("a.mp4", "a"), day(1), "me")
    assert "older scoring" not in history.report("me")


def scored(clip, *scores):
    """Save curls with these average scores, one a day."""
    for n, score in enumerate(scores, 1):
        result = curl()
        for rep in result.reps:
            rep.score = score
        history.save(result, clip(f"{n}.mp4", str(n)), day(n), "me")


@pytest.mark.parametrize("gain, word", [(0, "about the same"), (history.SAME_SCORE, "about the same"),
                                        (history.SAME_SCORE + 1, "better"), (-history.SAME_SCORE - 1, "worse")])
def test_a_score_change_must_be_larger_than_the_tracking_noise(clip, gain, word):
    scored(clip, 80, 80 + gain)
    line = next(x for x in history.report("me").splitlines() if x.startswith("Score from"))
    assert f"80 to {80 + gain}" in line and word in line


def test_one_set_has_no_score_change(clip):
    scored(clip, 80)
    assert "Score from" not in history.report("me")


def test_score_change_skips_the_old_scale(clip):
    scored(clip, 60)
    forget_scale()
    history.save(curl(), clip("b.mp4", "b"), day(9), "me")
    assert "Score from" not in history.report("me")


def test_a_tiny_change_from_the_set_before_is_called_the_same(clip, capsys):
    scored(clip, 80)
    args = cli.parser().parse_args([str(clip("b.mp4", "b")), "--exercise", "curl", "--date", "2026-12-05"])
    now = curl()
    for rep in now.reps:
        rep.score = 81
    cli.remember(args, now)
    assert "about the same" in capsys.readouterr().out


def test_the_chart_calls_a_tiny_change_the_same(clip):
    from formcoach import chart

    scored(clip, 80, 81)
    assert chart.words(history.load(), "curl")["delta"].startswith("About the same since")


def test_the_date_of_a_set_is_saved_in_local_time_and_not_in_the_future(capsys):
    def date(text):
        return cli.parser().parse_args(["a.mp4", "--exercise", "curl", "--date", text]).date
    utc = dt.datetime(2026, 12, 5, 10, tzinfo=dt.UTC)
    assert date("2026-12-05T10:00:00Z") == utc.astimezone().replace(tzinfo=None)  # else the chart crashes
    assert date("2026-12-05") == dt.datetime(2026, 12, 5)
    for wrong, why in ((f"{dt.date.today() + dt.timedelta(1)}", "future"), ("5 December", "2026-12-28")):
        with pytest.raises(SystemExit):
            date(wrong)
        assert why in capsys.readouterr().err
