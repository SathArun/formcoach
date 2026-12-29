"""Overlay, video files and the command line, on a small generated clip."""

import subprocess

import cv2
import imageio_ffmpeg
import numpy as np
import pytest
import synth

from formcoach import FormCoachError, cli
from formcoach.analysis import analyze
from formcoach.overlay import Overlay
from formcoach.video import free_name, probe, render, shaking, writer


def make_clip(path, frames, size=(360, 640), audio=True, shift=0):
    rng = np.random.default_rng(0)
    big = cv2.GaussianBlur(rng.integers(0, 255, (size[1] + 200, size[0] + 200, 3), np.uint8), (0, 0), 3)
    big = cv2.normalize(big, None, 0, 255, cv2.NORM_MINMAX)
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", f"{size[0]}x{size[1]}", "-r", "30", "-i", "-"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=duration={frames / 30}", "-c:a", "aac"]
    p = subprocess.Popen(cmd + ["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)
    for i in range(frames):
        x = int(shift * i / frames)
        p.stdin.write(big[50 : 50 + size[1], x : x + size[0]].tobytes())
    p.stdin.close()
    assert p.wait() == 0
    return path


def small(marks):
    out = marks.copy()
    out[..., :2] /= 2
    return out


def has_audio(path):
    info = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", str(path)], capture_output=True)
    return b"Audio:" in info.stderr


@pytest.mark.parametrize("audio", [True, False])
def test_rendered_video_keeps_every_frame_and_the_sound(tmp_path, audio):
    marks = small(synth.curl(2))
    src = make_clip(tmp_path / "in.mp4", len(marks), audio=audio)
    result = analyze(marks, 30, 360, 640, "curl", 165)
    out = render(src, result, tmp_path / "out.mp4", workers=2)
    assert probe(out).frames == len(marks)
    assert probe(out).fps == pytest.approx(30, abs=0.01)
    assert has_audio(out) == audio


@pytest.mark.parametrize("exercise, size", [("curl", (720, 1280)), ("row", (720, 1280)), ("pushup", (1280, 720))])
def test_overlay_draws_every_moment(exercise, size):
    marks = getattr(synth, exercise)(3)
    result = analyze(marks, 30, *size, exercise, 165)
    overlay = Overlay(result)
    picture = np.zeros((size[1], size[0], 3), np.uint8)
    shapes = {overlay.draw(picture.copy(), i).shape for i in range(0, len(marks), 9)}
    assert len(shapes) == 1
    h, w, _ = shapes.pop()
    assert h % 2 == 0 and w % 2 == 0


def test_skeleton_is_drawn_on_the_person_when_facing_right():
    marks = synth.mirror(synth.curl(3))
    result = analyze(marks, 30, 720, 1280, "curl", 165)
    overlay = Overlay(result)
    picture = overlay.draw(np.zeros((1280, 720, 3), np.uint8), 60)
    x, y = marks[60, 26, :2].astype(int)  # near knee
    assert picture[overlay.band + y, x].max() > 150


def test_shaking_camera_is_noticed(tmp_path):
    assert shaking(make_clip(tmp_path / "still.mp4", 90)) < 0.01
    assert shaking(make_clip(tmp_path / "moving.mp4", 90, shift=60)) > 0.05


def test_a_moving_person_is_not_a_moving_camera(tmp_path):
    rng = np.random.default_rng(0)
    wall = cv2.GaussianBlur(rng.integers(90, 130, (640, 360, 3), np.uint8), (0, 0), 3)
    person = cv2.GaussianBlur(rng.integers(0, 255, (400, 300, 3), np.uint8), (0, 0), 3)
    writer = cv2.VideoWriter(str(tmp_path / "p.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 30, (360, 640))
    for i in range(90):
        picture = wall.copy()
        picture[100 + i : 500 + i, 30:330] = person
        writer.write(picture)
    writer.release()
    assert shaking(tmp_path / "p.mp4", person=(30, 100, 330, 590)) < 0.01


def test_tracking_is_split_the_same_way_for_any_number_of_workers(monkeypatch):
    from formcoach import tracking

    seen = []
    monkeypatch.setattr(tracking, "probe", lambda path: type("I", (), {"frames": 1000}))
    monkeypatch.setattr(tracking, "_download_model", lambda: None)
    monkeypatch.setattr(tracking, "run_jobs", lambda work, jobs, n: seen.append(jobs) or [np.zeros((1, 33, 4))])
    for workers in (1, 3, 8):
        tracking.track("x.mp4", workers=workers)
    assert seen[0] == seen[1] == seen[2]


def test_never_overwrites(tmp_path):
    first = free_name(tmp_path / "a.mp4")
    first.touch()
    second = free_name(tmp_path / "a.mp4")
    assert second.name == "a_v2.mp4"


def test_missing_and_broken_files(tmp_path):
    with pytest.raises(FormCoachError, match="not found"):
        probe(tmp_path / "none.mp4")
    (tmp_path / "bad.mp4").write_text("hello")
    with pytest.raises(FormCoachError, match="open"):
        probe(tmp_path / "bad.mp4")


def test_command_line_end_to_end(tmp_path, monkeypatch, capsys):
    marks = small(synth.curl(2, lower=0.8))
    src = make_clip(tmp_path / "set.mp4", len(marks))
    monkeypatch.setattr("formcoach.tracking.track", lambda *a, **k: marks)  # no person in the generated clip
    code = cli.main([str(src), "--exercise", "curl", "--height", "165", "--json", str(tmp_path / "r.json")])
    assert code == 0
    assert (tmp_path / "set_coached.mp4").exists() and (tmp_path / "r.json").exists()
    assert "Fix this first" in capsys.readouterr().out


def test_command_line_explains_errors(tmp_path, capsys):
    assert cli.main([str(tmp_path / "none.mp4"), "--exercise", "curl", "--height", "165"]) == 1
    err = capsys.readouterr().err
    assert "not found" in err and "Traceback" not in err


def test_tracking_an_empty_scene_finds_nobody_and_prints_no_noise(tmp_path, capfd):
    from formcoach.tracking import track

    clip = make_clip(tmp_path / "empty.mp4", 40)
    marks = track(clip, workers=1)
    assert marks.shape == (40, 33, 4) and np.isnan(marks[:, 0, 0]).mean() > 0.9
    assert "W0000" not in capfd.readouterr().err


def test_command_line_saves_progress_unless_told_not_to(tmp_path, monkeypatch, capsys):
    from formcoach import history

    marks = small(synth.curl(2))
    src = make_clip(tmp_path / "set.mp4", len(marks))
    monkeypatch.setattr("formcoach.tracking.track", lambda *a, **k: marks)
    base = [str(src), "--exercise", "curl", "--height", "165", "--no-video"]
    assert cli.main([*base, "--no-history"]) == 0
    assert history.load() == []
    assert cli.main([*base, "--date", "2026-12-01"]) == 0
    assert history.load()[0]["when"].startswith("2026-12-01")
    capsys.readouterr()
    make_clip(tmp_path / "set2.mp4", len(marks), shift=3)
    assert cli.main([str(tmp_path / "set2.mp4"), *base[1:], "--date", "2026-12-05"]) == 0
    assert "2026-12-01" in capsys.readouterr().out  # compared with the last set


def test_the_quick_look_reads_a_real_file_and_prints_no_noise(tmp_path, capfd):
    from conftest import real_glimpse

    clip = make_clip(tmp_path / "empty.mp4", 40)
    marks = real_glimpse(clip, 5, 40, count=4)
    assert marks.shape == (4, 33, 4) and np.isnan(marks).all()
    assert "W0000" not in capfd.readouterr().err


def test_a_video_that_cannot_be_written_is_explained(tmp_path):
    with pytest.raises(FormCoachError, match="disk full"), writer(tmp_path / "no_folder" / "x.mp4", 30) as write:
        for _ in range(100):
            write(np.zeros((640, 360, 3), np.uint8))


def test_a_browser_recording_without_a_length_can_be_scored(tmp_path, monkeypatch):
    marks = small(synth.curl(2))
    src = make_clip(tmp_path / "in.mp4", len(marks), audio=False)
    live = tmp_path / "live.webm"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-i", str(src), "-c:v", "libvpx",
                    "-live", "1", str(live)], check=True)
    assert probe(live).frames == len(marks) and probe(live).fps == pytest.approx(30, abs=0.1)
    monkeypatch.setattr("formcoach.tracking.track", lambda *a, **k: marks)
    assert cli.main([str(live), "--exercise", "curl", "--height", "165", "--no-video", "--no-history"]) == 0


def test_the_folder_for_the_numbers_is_made_before_the_slow_part(tmp_path, monkeypatch, capsys):
    marks = small(synth.curl(2))
    src = make_clip(tmp_path / "set.mp4", len(marks))
    monkeypatch.setattr("formcoach.tracking.track", lambda *a, **k: marks)
    base = [str(src), "--exercise", "curl", "--height", "165", "--no-video", "--no-history"]
    assert cli.main([*base, "--json", str(tmp_path / "new" / "r.json")]) == 0
    assert (tmp_path / "new" / "r.json").exists()
    monkeypatch.setattr("formcoach.tracking.track", lambda *a, **k: pytest.fail("too late to complain"))
    assert cli.main([*base, "--out", str(src)]) == 1
    assert "cannot save" in capsys.readouterr().err
