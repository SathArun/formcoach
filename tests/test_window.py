"""The window, and the background command behind it."""

import queue
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest

from formcoach import FormCoachError, cli, settings, window
from formcoach.exercises import EXERCISES
from formcoach.job import Job, command
from formcoach.window import LABELS, read_form

PRESS = next(label for label, name in LABELS.items() if name == "press")
CURL = next(label for label, name in LABELS.items() if name == "curl")


def wait_for(done, seconds=20):
    end = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < end, "waited too long"
        time.sleep(0.05)


def everything(job):
    out = []
    while not out or out[-1][0] != "end":
        out.append(job.events.get(timeout=20))
    return out


# What is sent to the command

def test_every_exercise_has_its_own_label():
    assert sorted(LABELS.values()) == sorted(EXERCISES)


@pytest.mark.parametrize("exercise", list(EXERCISES))
@pytest.mark.parametrize("coached", [True, False])
def test_the_command_understands_what_the_window_sends(exercise, coached):
    args = cli.parser().parse_args(command(Path("my set.mp4"), exercise, 165.5, 15, coached))
    assert (args.video.name, args.exercise, args.height) == ("my set.mp4", exercise, 165.5)
    assert args.no_video != coached
    assert args.bench == ("15" if exercise == "press" else None)


def test_an_empty_bench_angle_is_forgotten_not_reused():
    assert command("a.mp4", "press", 165)[-2:] == ["--bench", "off"]


@pytest.mark.parametrize("form, why", [
    ((None, CURL, "165", ""), "video"), (("a.mp4", "", "165", ""), "exercise"),
    (("a.mp4", CURL, "", ""), "height"), (("a.mp4", CURL, "tall", ""), "height"),
    (("a.mp4", CURL, "5.6", ""), "between 100"), (("a.mp4", PRESS, "165", "80"), "between 0")])
def test_mistakes_are_explained(form, why):
    with pytest.raises(FormCoachError, match=why):
        read_form(*form)


def test_a_comma_works_and_the_bench_only_counts_for_the_seated_press():
    assert read_form("a.mp4", CURL, " 165,5 ", "nonsense") == (Path("a.mp4"), "curl", 165.5, None)
    assert read_form("a.mp4", PRESS, "165", "15")[3] == 15


# Running it

def python(code):
    return Job([], program=(sys.executable, "-c", code))


def test_a_job_passes_on_both_kinds_of_text_and_the_exit_code():
    said = everything(python("import sys; sys.stdout.reconfigure(encoding='utf-8'); print('scores 5°'); "
                             "print('busy', file=sys.stderr); sys.exit(3)"))
    assert ("report", "scores 5°") in said and ("status", "busy") in said and said[-1] == ("end", 3)


def test_the_real_command_explains_a_missing_video(tmp_path):
    said = everything(Job(command(tmp_path / "none.mp4", "curl", 165)))
    assert said[-1] == ("end", 1)
    assert any(kind == "status" and line.startswith("Error: ") and "not found" in line for kind, line in said)


def test_stop_ends_everything_and_leaves_no_files(tmp_path):
    ticks = tmp_path / "ticks"
    child = f"import time\nwhile True:\n open({str(ticks)!r}, 'a').write('x'); time.sleep(0.05)"
    job = python(f"import subprocess, sys, tempfile; open(tempfile.mkdtemp() + '/half', 'w').write('x'); "
                 f"subprocess.run([sys.executable, '-c', {child!r}])")
    wait_for(lambda: ticks.exists() and ticks.stat().st_size > 2)
    scratch = Path(job._scratch.name)
    assert list(scratch.iterdir())
    job.stop()
    assert job.stopped and everything(job)[-1][0] == "end"
    size = ticks.stat().st_size
    time.sleep(0.4)
    assert ticks.stat().st_size == size  # the process it had started is gone too
    assert not scratch.exists()


# The window itself

class FakeJob:
    def __init__(self, options):
        self.options, self.events, self.stopped = options, queue.Queue(), False

    def stop(self):
        self.stopped = True
        self.events.put(("end", 1))


@pytest.fixture
def win():
    tk = pytest.importorskip("tkinter")
    settings.save("me", height=165, bench=15)
    try:
        w = window.Window(start_job=FakeJob)
    except tk.TclError as e:
        if not sys.platform.startswith("linux"):
            raise
        pytest.skip(f"no screen: {e}")
    w.root.withdraw()
    yield w
    w.root.destroy()


def usable(part):
    return not part.instate(["disabled"])


def test_it_starts_with_the_remembered_numbers_and_shows_the_bench_only_for_the_press(win):
    assert (win.height.get(), win.bench.get()) == ("165", "15")
    assert not win.bench_row[1].winfo_manager()
    win.label.set(PRESS)
    win.show_bench()
    assert win.bench_row[1].winfo_manager()


def test_a_video_gives_a_hint_but_the_exercise_is_never_picked(win, tmp_path):
    clip = tmp_path / "Bicep Curl.mp4"
    clip.touch()
    win.dropped((str(clip),))
    assert win.video == clip and CURL in win.hint["text"] and win.label.get() == ""
    win.start()
    assert win.job is None and "exercise" in win.status["text"]


def test_dropping_a_folder_or_several_files_is_explained(win, tmp_path):
    win.dropped((str(tmp_path),))
    assert win.video is None and "one video" in win.status["text"]


def begin(win):
    win.pick("set.mp4")
    win.label.set(CURL)
    win.start()
    return win.job


def test_a_whole_run(win, monkeypatch, tmp_path):
    job = begin(win)
    assert job.options == command(Path("set.mp4"), "curl", 165)
    assert usable(win.halt) and not usable(win.go) and not usable(win.play)
    made = tmp_path / "set_coached.mp4"
    for event in (("status", "Tracking 60 frames..."), ("report", "BICEP CURL: 2 reps"),
                  ("status", f"Video saved: {made}"), ("status", "Note: careful"), ("status", "Done in 9 s."),
                  ("end", 0)):
        job.events.put(event)
    win.listen()
    said = win.report.get("1.0", "end")
    assert "BICEP CURL: 2 reps" in said and "Note: careful" in said and win.status["text"] == "Done in 9 s."
    assert usable(win.go) and usable(win.play) and not usable(win.halt)
    opened = []
    monkeypatch.setattr(window, "show_file", opened.append)
    win.play.invoke()
    win.folder.invoke()
    assert opened == [made, tmp_path]


def test_stop_and_errors_are_shown(win):
    begin(win)
    win.halt.invoke()
    win.listen()
    assert win.status["text"] == "Stopped." and usable(win.go) and not usable(win.play)
    job = begin(win)
    job.events.put(("status", "Error: This looks like a side view."))
    job.events.put(("end", 1))
    win.listen()
    assert win.status["text"] == "Error: This looks like a side view."


def test_the_video_line_matches_what_the_command_prints(tmp_path, monkeypatch, capsys):
    import synth
    from test_video import make_clip, small

    marks = small(synth.curl(2))
    clip = make_clip(tmp_path / "set.mp4", len(marks), audio=False)
    monkeypatch.setattr("formcoach.tracking.track", lambda *a, **k: marks)
    monkeypatch.setattr(cli, "render", lambda source, result, target, workers: target)
    assert cli.main(command(clip, "curl", 165)) == 0
    assert f"{window.SAVED}{tmp_path / 'set_coached.mp4'}" in capsys.readouterr().err.splitlines()


def test_the_command_opens_the_window(monkeypatch):
    opened = []
    monkeypatch.setattr(window, "open_window", lambda: opened.append(1))
    assert cli.main(["window"]) == 0 and opened


@pytest.mark.parametrize("problem, tries", [("couldn't read file text.tcl", 3), ("no display name", 1)])
def test_a_hiccup_while_opening_is_tried_again_but_a_missing_screen_is_not(monkeypatch, problem, tries):
    tk = pytest.importorskip("tkinter")
    from tkinterdnd2 import TkinterDnD

    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise tk.TclError(problem)
        return "window"

    monkeypatch.setattr(TkinterDnD, "Tk", flaky)
    if tries == 1:
        with pytest.raises(tk.TclError):
            window._root()
    else:
        assert window._root() == "window"
    assert len(calls) == tries


def test_no_screen_is_explained(monkeypatch, capsys):
    tk = pytest.importorskip("tkinter")

    def fail():
        raise tk.TclError("no display")

    monkeypatch.setattr(window, "Window", fail)
    assert cli.main(["window"]) == 1
    assert "could not open a window" in capsys.readouterr().err


def test_opening_a_file_uses_the_right_program(monkeypatch):
    calls = []
    monkeypatch.setattr(window, "os", types.SimpleNamespace(name="posix"))
    monkeypatch.setattr(subprocess, "Popen", calls.append)
    monkeypatch.setattr(sys, "platform", "darwin")
    window.show_file(Path("a.mp4"))
    assert calls == [["open", "a.mp4"]]
