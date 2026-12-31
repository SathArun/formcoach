"""Scoring every video in a folder."""

from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

import pytest
import synth
from test_video import make_clip, small

from formcoach import cli, history
from formcoach.workout import score_all, suggest, videos


@pytest.fixture
def gym(tmp_path, monkeypatch, capsys):
    """A folder of made-up sets. Call it with the typed answers; it returns (exit code, output, questions)."""
    folder = tmp_path / "videos"
    folder.mkdir()
    moves = {}

    class Gym:
        path = folder

        def add(self, name, move, **kw):
            moves[name] = small(getattr(synth, move)(2, **kw))
            make_clip(folder / name, len(moves[name]), audio=False, shift=len(moves))

        def __call__(self, *answers, options=("--height", "165", "--no-video"), weights=None):
            """`weights` are the answers to the weight questions; None leaves them all empty."""
            left, asked, heavy = list(answers), [], None if weights is None else list(weights)

            def reply(question=""):
                if "Weight" in question:
                    return "" if heavy is None else heavy.pop(0)
                asked.append(question)
                if not left:
                    raise EOFError
                return left.pop(0)
            monkeypatch.setattr("builtins.input", reply)
            monkeypatch.setattr("formcoach.tracking.track", lambda path, **k: moves[path.name])
            code = cli.main(["workout", str(folder), *options])
            said = capsys.readouterr()
            return code, said.out + said.err, asked
    return Gym()


@pytest.mark.parametrize("name, exercise", [
    ("BicepCurl.MP4", "curl"), ("curl-front 2.mov", "curl-front"), ("SinglehandRows.MP4", "row"),
    ("Push-up_1.mp4", "pushup"), ("Dumbell_RDL.MP4", "rdl"), ("Shoulder_Press_2.MP4", "press"),
    ("TricepsExtn.MP4", "triceps"), ("IMG_2041.MP4", None), ("BenchPress.mp4", None), ("leg press.mp4", None),
    ("leg curl.mp4", None), ("LateralRaise.mp4", None)])
def test_the_file_name_suggests_the_exercise(name, exercise):
    assert suggest(name) == exercise


def test_finds_videos_but_not_the_ones_formcoach_made(tmp_path):
    for name in ("b.MP4", "a.mov", "a_coached.mp4", "a_coached_v2.mp4", "notes.txt"):
        (tmp_path / name).touch()
    (tmp_path / "folder.mp4").mkdir()
    assert [v.name for v in videos(tmp_path)] == ["a.mov", "b.MP4"]


def test_scores_every_video_and_ends_with_one_summary(gym):
    gym.add("curl.mp4", "curl", lower=0.8)
    gym.add("row.mp4", "row", lower=0.8)
    code, said, asked = gym("", "")
    assert code == 0 and len(asked) == 2
    summary = said[said.index("WORKOUT SUMMARY"):]
    assert "curl.mp4" in summary and "row.mp4" in summary
    assert "Lowering" in summary and "2 of 2 sets" in summary
    assert {s["exercise"] for s in history.load()} == {"curl", "row"}


def test_the_answer_beats_the_suggestion(gym):
    gym.add("Dumbell_RDL_2.mp4", "row")
    assert gym("row")[0] == 0
    assert history.load()[0]["exercise"] == "row"


def test_a_number_works_and_a_typing_mistake_is_asked_again(gym):
    gym.add("IMG_1.mp4", "curl")
    code, _, asked = gym("", "crul", "1")
    assert code == 0 and len(asked) == 3
    assert history.load()[0]["exercise"] == "curl"


def test_skipped_videos_are_not_scored(gym):
    gym.add("a curl.mp4", "curl")
    gym.add("b curl.mp4", "curl")
    assert gym("s", "")[0] == 0
    assert [s["video"] for s in history.load()] == ["b curl.mp4"]


def test_enter_skips_what_was_already_scored(gym):
    gym.add("IMG_1.mp4", "curl")
    gym("curl")
    code, said, asked = gym("")
    assert "already scored" in asked[0] and "curl" in asked[0]
    assert code == 0 and "Nothing to score" in said


def test_one_bad_video_does_not_stop_the_rest(gym):
    gym.add("a pushup.mp4", "curl")  # not a push-up at all
    gym.add("b curl.mp4", "curl")
    (gym.path / "c curl.mp4").write_text("broken")
    code, said, _ = gym("", "", "")
    summary = said[said.index("WORKOUT SUMMARY"):]
    assert code == 0 and len(history.load()) == 1
    assert "Not scored: a pushup.mp4" in summary and "Not scored: c curl.mp4" in summary


def test_fails_if_no_video_could_be_scored(gym):
    gym.add("pushup.mp4", "curl")
    assert gym("")[0] == 1


def test_problems_are_found_before_any_question(gym):
    gym.add("curl.mp4", "curl")
    for options, word in (((), "--height"), (("--height", "30"), "height"),
                          (("--height", "165", "--bench", "99"), "--bench")):
        code, said, asked = gym("", options=options)
        assert code == 1 and word in said and not asked


def test_height_is_saved_and_mentioned_once(gym):
    gym.add("a curl.mp4", "curl")
    gym.add("b curl.mp4", "curl")
    gym("", "")
    _, said, _ = gym("curl", "curl", options=("--no-video",))
    assert said.count("saved height") == 1


def test_empty_and_missing_folders_are_explained(gym, tmp_path, capsys):
    assert "No videos" in gym()[1]
    assert cli.main(["workout", str(tmp_path / "nowhere"), "--height", "165"]) == 1
    assert "not a folder" in capsys.readouterr().err


def test_no_keyboard_is_explained(gym):
    gym.add("curl.mp4", "curl")
    code, said, _ = gym()
    assert code == 1 and "Traceback" not in said and "which exercise" in said


def test_a_folder_given_as_a_video_points_to_the_workout_command(tmp_path, capsys):
    assert cli.main([str(tmp_path), "--exercise", "curl", "--height", "165"]) == 1
    assert "formcoach workout" in capsys.readouterr().err


def test_an_unexpected_error_in_one_video_does_not_stop_the_others():
    def score(video, *_):
        if video.name == "b.mp4":
            raise BrokenProcessPool("a worker died")
        return "scored"

    results, problems = score_all([(Path(f"{n}.mp4"), "curl", None) for n in "abc"], score, lambda _: None)
    assert [name for name, _ in results] == ["a.mp4", "c.mp4"]
    assert problems[0][0] == "b.mp4" and "a worker died" in str(problems[0][1])


def test_a_set_still_counts_when_its_video_cannot_be_made(gym, monkeypatch):
    def full(*args):
        raise OSError("No space left on device")
    monkeypatch.setattr(cli, "render", full)
    monkeypatch.setattr("formcoach.best_worst.make", full)
    gym.add("curl.mp4", "curl", lower=0.8)
    code, said, _ = gym("", options=("--height", "165", "--best-worst"))
    summary = said[said.index("WORKOUT SUMMARY"):]
    assert code == 0 and "curl.mp4" in summary and "Not scored" not in summary
    assert said.count("No space left on device") == 2 and "Video saved" not in said and len(history.load()) == 1


def test_an_unexpected_error_in_the_camera_check_keeps_the_other_answers(gym, monkeypatch):
    def view(video, info, exercise, *part):
        if video.name == "a.mp4":
            raise RuntimeError("the tracker failed")
        return []
    monkeypatch.setattr("formcoach.precheck.check", view)
    for name in ("a.mp4", "b.mp4"):
        gym.add(name, "curl")
    code, said, _ = gym("curl", "curl")
    assert code == 0 and "Not scored: a.mp4. the tracker failed" in said
    assert [s["exercise"] for s in history.load()] == ["curl"]


@pytest.mark.parametrize("option", ["--start", "--end", "--cm-per-px"])
@pytest.mark.parametrize("value", ["nan", "inf"])
def test_a_number_that_is_none_is_refused_at_once(option, value, capsys):
    with pytest.raises(SystemExit):
        cli.main(["a.mp4", "--exercise", "curl", option, value])
    assert option in capsys.readouterr().err
