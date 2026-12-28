"""The clip with the best and the worst rep side by side."""

from dataclasses import replace

import numpy as np
import pytest
import synth
from test_video import has_audio, make_clip, small

from formcoach import cli
from formcoach.analysis import analyze
from formcoach.best_worst import clip, differences, pick, schedule
from formcoach.video import probe
from formcoach.workout import videos


def marks():
    return np.concatenate([synth.curl(2, lower=2.2, tail=0), synth.curl(2, lower=0.8, swing=14, lead=0)])


@pytest.fixture(scope="module")
def result():
    return analyze(marks(), 30, synth.W, synth.H, "curl", 165)


def test_picks_the_best_and_the_worst(result):
    best, worst = pick(result)
    assert best in (0, 1) and worst in (2, 3)


def test_cut_off_reps_are_not_picked(result):
    best, _ = pick(result)
    reps = list(result.reps)
    reps[best] = replace(reps[best], cut_end=True)
    assert pick(replace(result, reps=reps))[0] == 1 - best


def test_no_clip_when_all_reps_score_the_same():
    same = analyze(synth.curl(3, lower=2.2), 30, synth.W, synth.H, "curl", 165)
    assert pick(same) is None


def test_names_what_makes_the_difference(result):
    keys = differences(result, *pick(result))
    assert set(keys) == {"swing", "lowering"}


def test_both_reps_start_together_and_the_shorter_one_waits():
    plan = schedule((100, 160), (200, 230), fps=30)
    fast = [(a, b) for a, b, slow in plan if not slow]
    slow = [(a, b) for a, b, slow in plan if slow]
    assert fast[0] == slow[0] == (100, 200)
    assert fast[29] == (129, 229) and fast[45] == (145, 229)
    assert fast[-1] == (159, 229)
    assert len(slow) > 1.8 * len(fast) - 30


def test_command_makes_the_clip(tmp_path, monkeypatch, capsys):
    m = small(marks())
    src = make_clip(tmp_path / "set.mp4", len(m))
    monkeypatch.setattr("formcoach.tracking.track", lambda *a, **k: m)
    base = [str(src), "--exercise", "curl", "--height", "165", "--no-video", "--best-worst"]
    assert cli.main(base) == 0
    made = tmp_path / "set_best_worst.mp4"
    info = probe(made)
    assert info.width % 2 == 0 and info.height % 2 == 0 and info.width > info.height / 2
    assert 3 < info.frames / info.fps < 25 and not has_audio(made)
    assert videos(tmp_path) == [src]  # not mistaken for a new set
    assert "set_best_worst.mp4" in capsys.readouterr().err


def test_command_explains_when_there_is_no_clip(tmp_path, monkeypatch, capsys):
    m = small(synth.curl(2, lower=2.2))
    src = make_clip(tmp_path / "set.mp4", len(m))
    monkeypatch.setattr("formcoach.tracking.track", lambda *a, **k: m)
    assert cli.main([str(src), "--exercise", "curl", "--height", "165", "--no-video", "--best-worst"]) == 0
    assert "No best and worst clip" in capsys.readouterr().err


@pytest.mark.parametrize("size", [(720, 1280), (1280, 720)])
def test_every_frame_has_the_same_size(result, size):
    wide = analyze(marks(), 30, *size, "curl", 165)
    frames = clip(wide, lambda i: np.zeros((size[1], size[0], 3), np.uint8), 30)
    assert len({f.shape for f, _ in zip(frames, range(5))}) == 1
