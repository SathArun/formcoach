"""Height and bench angle are remembered for each person."""

import subprocess
import sys

import pytest
import synth
from test_video import make_clip, small

from formcoach import cli, settings


@pytest.fixture
def score(tmp_path, monkeypatch, capsys):
    """Run the command on a made-up set. Returns (exit code, everything it said)."""
    def go(exercise, *options):
        marks = small(getattr(synth, exercise)(2))
        monkeypatch.setattr("formcoach.tracking.track", lambda *a, **k: marks)
        clip = tmp_path / f"{exercise}.mp4"
        if not clip.exists():
            make_clip(clip, len(marks), audio=False)
        code = cli.main([str(clip), "--exercise", exercise, "--no-video", *options])
        said = capsys.readouterr()
        return code, said.out + said.err
    return go


def test_height_is_needed_only_the_first_time(score):
    assert score("curl", "--height", "165")[0] == 0
    code, said = score("curl")
    assert code == 0 and "165 cm" in said


def test_without_any_height_it_says_what_to_add(score):
    code, said = score("curl")
    assert code == 1 and "--height" in said and "Traceback" not in said


def test_a_new_height_replaces_the_old_one(score):
    score("curl", "--height", "165")
    score("curl", "--height", "170")
    assert "170 cm" in score("curl")[1]


def test_people_have_their_own_height(score):
    score("curl", "--height", "165")
    assert score("curl", "--person", "Sam")[0] == 1
    score("curl", "--person", "Sam", "--height", "180")
    assert "165 cm" in score("curl")[1]


def test_an_impossible_height_is_not_remembered(score):
    assert score("curl", "--height", "30")[0] == 1
    assert settings.load("me") == {}


def test_bench_angle_is_remembered_and_mentioned(score):
    score("press", "--height", "165", "--bench", "15")
    said = score("press")[1]
    assert "15°" in said and "I did not score your back" not in said


def test_an_upright_bench_is_remembered_too(score):
    score("press", "--height", "165", "--bench", "0")
    assert "I did not score your back" not in score("press")[1]


def test_bench_off_forgets_the_angle(score):
    score("press", "--height", "165", "--bench", "15")
    assert "I did not score your back" in score("press", "--bench", "off")[1]
    assert "I did not score your back" in score("press")[1]


def test_bench_is_not_mentioned_for_other_exercises(score):
    score("press", "--height", "165", "--bench", "15")
    assert "bench" not in score("curl")[1].lower()


@pytest.mark.parametrize("bad", ["90", "nan", "steep"])
def test_an_impossible_bench_angle_is_refused(score, bad):
    code, said = score("press", "--height", "165", "--bench", bad)
    assert code == 1 and "between 0" in said


def test_no_history_remembers_nothing(score):
    score("curl", "--height", "165", "--no-history")
    assert settings.load("me") == {}


def test_a_damaged_file_is_explained_and_never_overwritten(score):
    settings.path().parent.mkdir(parents=True, exist_ok=True)
    settings.path().write_text("{broken", encoding="utf-8")
    code, said = score("curl")
    assert code == 1 and "damaged" in said
    assert score("curl", "--height", "165")[0] == 0  # nothing needed from the file
    assert settings.path().read_text(encoding="utf-8") == "{broken"


def test_saving_at_the_same_moment_loses_nothing():
    """Separate programs, like the window and the command."""
    code = ("import sys; from formcoach import settings\n"
            "for k in range(5): settings.save(sys.argv[1] + str(k), height=170)")
    running = [subprocess.Popen([sys.executable, "-c", code, name]) for name in "abcd"]
    assert [p.wait(timeout=60) for p in running] == [0] * 4
    assert len(settings.people()) == 20
