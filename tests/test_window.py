"""The window, and the background command behind it."""

import datetime as dt
import json
import queue
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest

from formcoach import FormCoachError, chart, cli, history, settings, window
from formcoach.exercises import EXERCISES
from formcoach.job import CLIP, NO_CLIP, SAVED, Job, Outcome, command
from formcoach.window import LABELS, read_day, read_form, read_span

PRESS = next(label for label, name in LABELS.items() if name == "press")
FRONT = next(label for label, name in LABELS.items() if name == "curl-front")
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
    args = cli.parser().parse_args(command(Path("my set.mp4"), exercise, 165.5, 15, coached, 12.5, "-Sam O", "n.json"))
    assert (args.weight, args.person, args.json) == ("12.5", "-Sam O", Path("n.json"))
    assert (args.video.name, args.exercise, args.height) == ("my set.mp4", exercise, 165.5)
    assert args.no_video != coached
    assert args.bench == ("15" if exercise == "press" else None)


def test_an_empty_bench_angle_is_forgotten_not_reused():
    options = command("a.mp4", "press", 165)
    assert options[options.index("--bench") + 1] == "off"


def test_an_unknown_weight_is_not_sent():
    assert "--weight" not in " ".join(command("a.mp4", "curl", 165))


def test_the_best_and_worst_clip_is_only_asked_for_when_wanted():
    asked = [cli.parser().parse_args(command("a.mp4", "curl", 165, **clip)).best_worst
             for clip in ({}, {"best_worst": False}, {"best_worst": True})]
    assert asked == [False, False, True]


def test_only_part_of_a_video_can_be_asked_for():
    args = cli.parser().parse_args(command("a.mp4", "curl", 165, start=5.0, end=65.5))
    assert (args.start, args.end) == (5, 65.5)
    args = cli.parser().parse_args(command("a.mp4", "curl", 165, start=0.0))
    assert (args.start, args.end) == (0, None)


def test_date_folder_and_not_saving_reach_the_command():
    args = cli.parser().parse_args(command("a.mp4", "curl", 165, save=False, out=Path("my out"),
                                           date=dt.date(2026, 12, 1)))
    assert args.no_history and args.out == Path("my out") and args.date == dt.datetime(2026, 12, 1)
    args = cli.parser().parse_args(command("a.mp4", "curl", 165))
    assert (args.no_history, args.out, args.date) == (False, None, None)


def test_a_date_is_read_or_explained():
    assert read_day(" 2026-12-01 ") == dt.date(2026, 12, 1) and read_day(" ") is None
    for typed in ("yesterday", "2026-13-01", str(dt.date.today() + dt.timedelta(days=1))):
        with pytest.raises(FormCoachError, match="date"):
            read_day(typed)


@pytest.mark.parametrize("typed, seconds", [
    (("", " "), (None, None)), (("5", ""), (5, None)), (("", "12,5"), (None, 12.5)), (("0:05", "1:05.5"), (5, 65.5))])
def test_start_and_end_are_seconds_or_minutes_and_seconds(typed, seconds):
    assert read_span(*typed) == seconds


@pytest.mark.parametrize("typed", [("soon", ""), ("", "1:75"), ("-3", ""), ("1:-5", ""), ("20", "10"), ("5", "5"),
                                   ("", "0"), ("nan", ""), ("1:2:3", ""), ("inf", "")])
def test_a_wrong_start_or_end_is_explained(typed):
    with pytest.raises(FormCoachError, match="start|end"):
        read_span(*typed)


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


@pytest.mark.parametrize("kind", ["look", "check"])
def test_a_folder_with_hundreds_of_videos_can_be_looked_at(tmp_path, kind):
    pytest.importorskip("tkinter")
    from formcoach import app

    videos = [str(tmp_path / f"{n:03} {'long name ü ' * 10}.mp4") for n in range(400)]  # too long for one command
    job = app._start_look(videos) if kind == "look" else app._start_check([p for v in videos for p in ("curl", v)])
    said = everything(job)
    assert said[-1] == ("end", 0)
    assert [json.loads(line)[0] for kind, line in said if kind == "report"] == videos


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


NUMBERS = {"exercise": "curl", "average": 84.4, "fixes": ["Lower slower"], "reps": [
    {"score": s, "partial": False, "checks": {"lowering": {"name": "Lowering", "points_lost": 100 - s}}}
    for s in (92, 80, 70)]}


def test_an_outcome_collects_what_the_command_says(tmp_path):
    numbers = tmp_path / "n.json"
    numbers.write_text(json.dumps(NUMBERS), encoding="utf-8")
    out = Outcome()
    for kind, line in (("status", "Tracking 60 frames..."), ("report", "BICEP CURL: 3 reps"),
                       ("status", f"Numbers saved: {numbers}"), ("status", "Video saved: a_coached.mp4"),
                       ("status", "Note: careful"), ("status", "Done in 9 s.")):
        out.hear(kind, line)
    assert out.numbers == NUMBERS and out.video == Path("a_coached.mp4") and out.stage == "Done in 9 s."
    assert out.report == ["BICEP CURL: 3 reps", "Note: careful"]


def test_an_outcome_knows_the_best_and_worst_clip():
    out = Outcome()
    out.hear("status", f"{CLIP}a_best_worst.mp4")
    assert out.clip == Path("a_best_worst.mp4") and out.video is None


def test_a_missing_best_and_worst_clip_is_explained_in_the_report():
    out = Outcome()
    out.hear("status", f"{NO_CLIP}it needs two full reps with different scores.")
    out.hear("status", "Done in 9 s.")
    assert out.clip is None and "two full reps" in out.report[0]


def test_advice_about_options_is_put_in_the_words_of_the_window():
    out = Outcome()
    out.hear("report", "Note: I did not score your back. Add --bench with the backrest's lean in degrees.")
    out.hear("status", "Error: I saw nobody. Check --exercise, and film from the side.")
    assert out.problem == "I saw nobody. Check the exercise, and film from the side."
    assert "Fill in the backrest's lean" in out.report[0]
    out.hear("status", "Error: This looks like a front view. Use --exercise curl-front for it.")
    assert 'Use the exercise "Curl, filmed from the front" for it' in out.problem
    out.hear("status", "Error: If a set is there, point to it with --start and --end (seconds).")
    assert "--" not in out.problem


def plain_words(line):
    out = Outcome()
    out.hear("report", line)
    return out.report[0]


def test_the_set_before_points_to_the_progress_page(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(history, "previous", lambda *a: {"when": "2026-12-20", "score": 78})
    monkeypatch.setattr(history, "save", lambda *a: None)
    monkeypatch.setattr(history, "recorded", lambda video: None)
    cli.remember(cli.parser().parse_args(["a.mp4", "--exercise", "curl"]), types.SimpleNamespace(average=81))
    said = plain_words(capsys.readouterr().out.strip())
    assert "2026-12-20" in said and "Progress page" in said and "formcoach progress" not in said


def test_no_message_mentions_an_option_the_window_does_not_have():
    """Every message in the code that names an option, as the window would show it."""
    import ast
    import inspect

    from formcoach import analysis, precheck, scale, setfinder

    seen = 0
    for module in (analysis, precheck, scale, setfinder):
        for node in ast.walk(ast.parse(inspect.getsource(module))):
            if isinstance(node, (ast.JoinedStr, ast.Constant)):
                parts = node.values if isinstance(node, ast.JoinedStr) else [node]
                line = "".join(p.value if isinstance(p, ast.Constant) and isinstance(p.value, str) else "curl"
                               for p in parts)
                if "--" in line:
                    seen += 1
                    assert "--" not in plain_words(line)
    assert seen >= 5


def test_a_time_outside_the_video_is_explained_without_options():
    said = plain_words("Error: --start and --end must be inside the video (0 to 9.0 s).")
    assert said == "Error: Start and end must be inside the video (0 to 9.0 s)."


# The window itself

class FakeJob:
    def __init__(self, options):
        self.options, self.events, self.stopped = options, queue.Queue(), False

    def stop(self):
        self.stopped = True
        self.events.put(("end", 1))

    def says(self, *lines, code=0):
        for line in lines:
            self.events.put(("status", line))
        self.events.put(("end", code))

    def scores(self, tmp_path, **changes):
        numbers = tmp_path / "numbers.json"
        numbers.write_text(json.dumps({**NUMBERS, **changes}), encoding="utf-8")
        self.says(f"Numbers saved: {numbers}", "Done in 9 s.")


@pytest.fixture
def win():
    tk = pytest.importorskip("tkinter")
    from formcoach import app

    settings.save("me", height=165, bench=15)
    settings.save("Sam", height=180)
    try:
        w = app.Window(start_job=FakeJob, start_look=FakeJob, start_check=FakeJob)
    except tk.TclError as e:
        if not sys.platform.startswith("linux"):
            raise
        pytest.skip(f"no screen: {e}")
    w.root.withdraw()
    yield w
    w.close()


def usable(part):
    return part.cget("state") != "disabled"


def shown(part):
    return bool(part.winfo_manager())


def make(folder, *names):
    for name in names:
        (folder / name).write_text(name)
    return [folder / name for name in names]


def test_it_starts_with_the_remembered_numbers_and_shows_the_bench_only_for_the_press(win):
    assert (win.height.get(), win.bench.get()) == ("165", "15")
    assert not shown(win.score.bench_row)
    win.score.choose_exercise(PRESS)
    assert shown(win.score.bench_row)


def test_a_video_gives_a_hint_but_the_exercise_is_never_picked(win, tmp_path):
    clip, = make(tmp_path, "Bicep Curl.mp4")
    win.dropped((str(clip),))
    page = win.score
    assert page.video == clip and CURL in page.hint.cget("text") and page.label.get() not in LABELS
    page.start()
    assert win.job is None and "exercise" in win.status.cget("text")
    page.hint.invoke()  # agreeing with the hint is one click
    assert page.label.get() == CURL


def test_a_new_video_forgets_the_last_exercise_and_weight(win):
    begin(win, weight="10")
    win.stop()
    win.listen()
    win.score.pick("next.mp4")
    assert win.score.label.get() not in LABELS and win.score.weight.get() == ""


def begin(win, weight=""):
    page = win.score
    page.pick("set.mp4")
    page.choose_exercise(CURL)
    page.weight.set(weight)
    page.start()
    return win.job


def test_a_whole_run(win, monkeypatch, tmp_path):
    job, page = begin(win, weight="12,5"), win.score
    assert job.options == command(Path("set.mp4"), "curl", 165, weight=12.5, numbers=win.numbers)
    assert shown(page.halt) and not shown(page.go) and not shown(page.play)
    made = tmp_path / "set_coached.mp4"
    job.events.put(("report", "BICEP CURL: 3 reps"))
    job.says("Note: careful", f"Video saved: {made}")
    job.scores(tmp_path)
    win.listen()
    win.listen()
    said = page.report.get("1.0", "end")
    assert "BICEP CURL: 3 reps" in said and "Note: careful" in said
    assert shown(page.go) and shown(page.play) and not shown(page.halt)
    opened = []
    monkeypatch.setattr(window, "show_file", opened.append)
    page.play.invoke()
    page.folder.invoke()
    assert opened == [made, tmp_path]


def test_the_best_and_worst_clip_can_be_opened_without_a_coached_video(win, monkeypatch, tmp_path):
    page, made = win.score, tmp_path / "set_best_worst.mp4"
    win.coached.set(False)
    page.clip_tick.toggle()
    job = begin(win)
    assert "--best-worst" in job.options and "--no-video" in job.options and not usable(page.clip_tick)
    job.says(f"{CLIP}{made}", "Done in 9 s.")
    win.listen()
    assert shown(page.watch) and shown(page.folder) and not shown(page.play)
    opened = []
    monkeypatch.setattr(window, "show_file", opened.append)
    page.watch.invoke()
    page.folder.invoke()
    assert opened == [made, tmp_path]
    page.pick("next.mp4")
    assert not shown(page.watch) and not shown(page.folder)


def test_the_best_and_worst_clip_is_off_until_ticked(win):
    assert "--best-worst" not in begin(win).options


def test_the_score_shows_before_the_video_is_drawn(win, tmp_path):
    job, page = begin(win), win.score
    numbers = tmp_path / "n.json"
    numbers.write_text(json.dumps(NUMBERS), encoding="utf-8")
    job.events.put(("status", f"Numbers saved: {numbers}"))
    job.events.put(("status", "Drawing the video..."))
    win.listen()
    assert win.job and page.points.cget("text") == "84" and "Lower slower" in page.fix.cget("text")
    assert [chip.cget("text") for chip in page.chips] == ["92", "80", "70"]


def test_a_set_with_nothing_to_fix(win, tmp_path):
    begin(win).scores(tmp_path, fixes=[])
    win.listen()
    assert "Nothing to fix" in win.score.fix.cget("text")


def test_stop_and_errors_are_shown(win):
    begin(win)
    win.score.halt.invoke()
    win.listen()
    assert win.status.cget("text") == "Stopped." and shown(win.score.go) and not shown(win.score.play)
    begin(win).says("Error: This looks like a side view.", code=1)
    win.listen()
    assert win.status.cget("text") == "This looks like a side view."


def test_start_and_end_are_sent_and_forgotten_with_the_next_video(win):
    page = win.score
    page.pick("set.mp4")
    page.choose_exercise(CURL)
    page.first.set("0:05")
    page.last.set("20")
    page.start()
    args = cli.parser().parse_args(win.job.options)
    assert (args.start, args.end) == (5, 20)
    win.stop()
    win.listen()
    page.pick("next.mp4")
    assert page.first.get() == page.last.get() == ""


def test_the_date_of_the_video_is_shown_and_only_sent_when_changed(win, monkeypatch):
    monkeypatch.setattr(history, "recorded", lambda video: dt.datetime(2026, 12, 20, 18, 30))
    page = win.score
    options = begin(win).options
    assert page.date.get() == "2026-12-20" and "--date" not in " ".join(options)  # the command knows the time as well
    win.stop()
    win.listen()
    page.date.set("2026-12-19")
    page.start()
    assert "--date=2026-12-19" in win.job.options


def test_a_wrong_date_stops_before_scoring(win):
    page = win.score
    page.pick("set.mp4")
    page.choose_exercise(CURL)
    page.date.set("soon")
    page.start()
    assert win.job is None and "date" in win.status.cget("text")


def test_sets_are_saved_unless_the_tick_is_taken_away(win):
    assert "--no-history" not in begin(win).options
    assert not usable(win.keep)
    win.stop()
    win.listen()
    win.keep.toggle()
    win.score.start()
    assert "--no-history" in win.job.options


def test_videos_can_go_to_another_folder_and_back(win, tmp_path, monkeypatch):
    from formcoach import app

    monkeypatch.setattr(app.filedialog, "askdirectory", lambda **k: str(tmp_path))
    win.place(app.ELSEWHERE)
    assert win.where.get() == tmp_path.name and f"--out={tmp_path}" in begin(win).options and not usable(win.where)
    win.stop()
    win.listen()
    monkeypatch.setattr(app.filedialog, "askdirectory", lambda **k: "")  # cancelled: keeps the folder
    win.place(app.ELSEWHERE)
    assert win.where.get() == tmp_path.name and win.out == tmp_path
    win.place(app.BESIDE)
    win.score.start()
    assert "--out" not in " ".join(win.job.options)


def test_a_wrong_start_stops_before_scoring(win):
    page = win.score
    page.pick("set.mp4")
    page.choose_exercise(CURL)
    page.first.set("soon")
    page.start()
    assert win.job is None and "start" in win.status.cget("text")


def test_a_wrong_weight_is_explained(win):
    assert begin(win, weight="lots") is None and "kilograms" in win.status.cget("text")


# People

def test_another_person_has_their_own_numbers_and_progress(win):
    assert win.people() == ["me", "Sam"]
    win.pick_person("Sam")
    assert (win.height.get(), win.bench.get()) == ("180", "")
    assert "--person=Sam" in begin(win).options


def test_someone_new_can_be_added(win):
    win.add_person("  Asha ")
    assert win.person == "Asha" and "Asha" in win.people() and win.height.get() == ""
    win.add_person("")
    assert win.person == "Asha"
    win.add_person("ME")
    assert win.person == "me"


def test_the_person_cannot_change_during_a_run(win):
    begin(win)
    assert not usable(win.who)


# A whole workout

def test_a_folder_or_several_videos_go_to_the_workout(win, tmp_path):
    clips = make(tmp_path, "a.mp4", "b curl.mp4", "b curl_coached.mp4", "notes.txt")
    win.dropped((str(tmp_path),))
    assert win.page is win.workout and [r.video for r in win.workout.rows] == clips[:2]
    win.dropped(tuple(map(str, clips[1:2] + clips[3:])))
    assert [r.video for r in win.workout.rows] == clips[1:2]
    win.dropped((str(clips[3]),))
    assert "video" in win.status.cget("text")


def fill(win, tmp_path, *names):
    make(tmp_path, *names)
    win.dropped((str(tmp_path),))
    return win.workout


def go(win, problems=None):
    """Press Start and let the check of the camera angles say what is wrong with which video."""
    page = win.workout
    page.start()
    if win.job and "--exercise" not in win.job.options:
        for row in list(page.queue):
            wrong = (problems or {}).get(row.video.name)
            win.job.events.put(("report", json.dumps([str(row.video), wrong, []])))
        win.job.says()
        win.listen()


def test_all_angles_are_checked_before_the_first_set(win, tmp_path):
    page = fill(win, tmp_path, "a.mp4", "b.mp4")
    for row in page.rows:
        row.choose(CURL)
    page.start()
    a, b = page.rows
    assert win.job.options == ["curl", str(a.video), "curl", str(b.video)] and "Checking" in b.said.cget("text")
    win.job.events.put(("report", json.dumps([str(a.video), None, ["Part of your body seems to be outside."]])))
    win.job.events.put(("report", json.dumps([str(b.video), "A front view. Use --exercise curl-front for it.", []])))
    win.listen()
    assert "outside" in a.said.cget("text") and not usable(a.menu)
    assert "Curl, filmed from the front" in b.said.cget("text") and usable(b.menu)  # said at once, not after the others
    win.job.says()
    win.listen()
    assert str(a.video) in win.job.options and "--exercise" in win.job.options


def test_a_wrong_angle_can_be_corrected_while_the_others_are_scored(win, tmp_path):
    page = fill(win, tmp_path, "a.mp4", "b.mp4")
    for row in page.rows:
        row.choose(CURL)
    go(win, {"b.mp4": "A front view."})
    a, b = page.rows
    b.choose(PRESS)
    b.choose(FRONT)  # changed again: still scored once
    b.weight.set("12")
    win.job.scores(tmp_path)
    win.listen()
    assert str(b.video) in win.job.options and "curl-front" in win.job.options and "--weight=12" in win.job.options
    assert not usable(b.menu)
    win.job.scores(tmp_path)
    win.listen()
    assert win.job is None and "2 sets scored" in win.status.cget("text")


def test_a_correction_with_a_wrong_weight_is_explained_and_the_rest_goes_on(win, tmp_path):
    page = fill(win, tmp_path, "a.mp4", "b.mp4")
    for row in page.rows:
        row.choose(CURL)
    go(win, {"b.mp4": "A front view."})
    page.rows[1].choose(FRONT)
    page.rows[1].weight.set("lots")
    win.job.scores(tmp_path)
    win.listen()
    assert win.job is None and "kilograms" in page.rows[1].said.cget("text")
    assert "1 set scored" in win.status.cget("text") and "1 not scored" in win.status.cget("text")


def test_a_video_left_uncorrected_is_not_scored(win, tmp_path):
    page = fill(win, tmp_path, "a.mp4", "b.mp4")
    for row in page.rows:
        row.choose(CURL)
    go(win, {"a.mp4": "A front view.", "b.mp4": "A front view."})
    assert win.job is None and "0 sets scored" in win.status.cget("text") and shown(page.go)
    assert "front view" in page.rows[0].said.cget("text") and "2 sets" in page.go.cget("text")


def test_a_wrong_video_can_be_taken_off_the_list_during_the_run(win, tmp_path):
    page = fill(win, tmp_path, "a.mp4", "b.mp4")
    for row in page.rows:
        row.choose(CURL)
    go(win, {"b.mp4": "A front view."})
    page.rows[1].choose(FRONT)
    page.rows[1].drop.invoke()
    win.job.scores(tmp_path)
    win.listen()
    assert win.job is None and "not scored" not in win.status.cget("text")


def test_stopping_the_check_scores_nothing(win, tmp_path):
    page = fill(win, tmp_path, "a.mp4", "b.mp4")
    for row in page.rows:
        row.choose(CURL)
    page.start()
    page.halt.invoke()
    win.listen()
    assert win.job is None and "Stopped" in win.status.cget("text") and "Checking" not in page.rows[0].said.cget("text")


def test_a_check_that_breaks_off_does_not_stop_the_scoring(win, tmp_path):
    page = fill(win, tmp_path, "a.mp4", "b.mp4")
    for row in page.rows:
        row.choose(CURL)
    page.start()
    win.job.says(code=1)
    win.listen()
    assert str(page.rows[0].video) in win.job.options and "--exercise" in win.job.options


def test_workout_exercises_are_only_hinted(win, tmp_path):
    page = fill(win, tmp_path, "a.mp4", "b curl.mp4")
    assert not shown(page.rows[0].hint) and shown(page.rows[1].hint)
    page.start()
    assert win.job is None and "exercise" in win.status.cget("text")
    page.rows[1].hint.invoke()
    assert page.rows[1].exercise() == "curl"


def test_a_workout_scores_one_after_the_other_and_sums_up(win, tmp_path):
    page = fill(win, tmp_path, "a.mp4", "b.mp4", "c.mp4", "d.mp4")
    for row in page.rows[:3]:
        row.choose(CURL)
    page.rows[0].weight.set("10")
    go(win)
    assert "--weight=10" in win.job.options and str(tmp_path / "a.mp4") in win.job.options
    win.job.scores(tmp_path)
    win.listen()
    assert "--weight=10" not in win.job.options and str(tmp_path / "b.mp4") in win.job.options
    win.job.says("Error: This looks like a front view.", code=1)
    win.listen()
    win.job.scores(tmp_path)
    win.listen()
    assert win.job is None
    assert "84" in page.rows[0].said.cget("text") and "front view" in page.rows[1].said.cget("text")
    said = win.status.cget("text")
    assert "2 sets scored" in said and "1 not scored" in said and "Lowering" in said and "2 of 2 sets" in said
    page.start()  # only the one that failed is left
    assert str(tmp_path / "b.mp4") in win.job.options


def test_a_workout_can_make_best_and_worst_clips(win, tmp_path):
    page = fill(win, tmp_path, "a.mp4", "b.mp4")
    for row in page.rows:
        row.choose(CURL)
    page.clip_tick.toggle()
    go(win)
    assert "--best-worst" in win.job.options and not usable(page.clip_tick)
    win.job.scores(tmp_path)
    win.listen()
    assert "--best-worst" in win.job.options


def score_first(win, tmp_path, **changes):
    page = fill(win, tmp_path, "a.mp4", "b.mp4")
    for row in page.rows:
        row.choose(CURL)
    go(win)
    win.job.events.put(("report", "BICEP CURL: 3 reps"))
    win.job.events.put(("status", "Note: careful"))
    win.job.scores(tmp_path, **changes)
    win.listen()
    return page.rows


def test_the_full_report_of_a_workout_set_opens_and_closes(win, tmp_path):
    first, second = score_first(win, tmp_path)
    assert shown(first.more) and not shown(first.details) and not shown(second.more)
    first.more.invoke()  # also while the next set is being scored
    assert shown(first.details) and "BICEP CURL: 3 reps" in first.details.cget("text")
    assert "Note: careful" in first.details.cget("text")
    first.more.invoke()
    assert not shown(first.details)


def test_a_new_choice_of_exercise_takes_the_old_report_away(win, tmp_path):
    first, _ = score_first(win, tmp_path)
    first.more.invoke()
    win.stop()
    win.listen()
    first.choose(PRESS)
    assert not shown(first.more) and not shown(first.details)


@pytest.mark.parametrize("drop, said", [(None, False), ({"from_rep": 8}, True)])
def test_a_workout_says_where_the_form_dropped(win, tmp_path, drop, said):
    first, _ = score_first(win, tmp_path, drop=drop)
    assert ("Form drops from rep 8." in first.said.cget("text")) == said


def test_all_mistakes_are_found_before_the_first_set(win, tmp_path):
    page = fill(win, tmp_path, "a.mp4", "b.mp4")
    for row in page.rows:
        row.choose(CURL)
    page.rows[1].weight.set("lots")
    page.start()
    assert win.job is None and "b.mp4" in win.status.cget("text") and "kilograms" in win.status.cget("text")


def test_stopping_a_workout_leaves_the_rest(win, tmp_path):
    page = fill(win, tmp_path, "a.mp4", "b.mp4")
    for row in page.rows:
        row.choose(CURL)
    page.start()
    page.halt.invoke()
    win.listen()
    assert win.job is None and "Stopped" in win.status.cget("text") and shown(page.go)


def test_videos_scored_before_are_marked_and_left_alone(win, tmp_path, monkeypatch):
    monkeypatch.setattr(history, "scored_as", lambda video, person: "curl" if video.name == "a.mp4" else None)
    page = fill(win, tmp_path, "a.mp4", "b.mp4")
    assert "Already scored" in page.rows[0].said.cget("text") and page.rows[0].exercise() is None


def test_a_video_can_be_removed_from_the_list_but_not_from_the_computer(win, tmp_path):
    page = fill(win, tmp_path, "a.mp4", "b.mp4")
    for row in page.rows:
        row.choose(CURL)
    page.rows[0].drop.invoke()
    assert [r.video.name for r in page.rows] == ["b.mp4"] and (tmp_path / "a.mp4").exists()
    assert "1 set" in page.go.cget("text") and not shown(page.empty)
    page.start()
    assert not usable(page.rows[0].drop)  # not while it runs
    win.stop()
    win.listen()
    page.rows[0].drop.invoke()
    assert not page.rows and shown(page.empty)


def test_clicking_a_name_plays_the_video(win, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(window, "show_file", opened.append)
    row = fill(win, tmp_path, "a.mp4").rows[0]
    row.view()
    assert opened == [tmp_path / "a.mp4"]


# Suggestions from the video

def sees(win, video, exercise):
    win.looker.events.put(("report", json.dumps([str(video), exercise])))
    win.hear_look()


def test_the_video_gives_a_suggestion_that_must_be_accepted(win, tmp_path):
    clip, = make(tmp_path, "IMG_1.mp4")
    page = win.score
    page.pick(clip)
    assert win.looker.options == [str(clip)] and "Looking" in page.hint.cget("text")
    page.hint.invoke()
    assert page.label.get() not in LABELS
    sees(win, clip, "curl")
    assert CURL in page.hint.cget("text") and page.label.get() not in LABELS
    page.hint.invoke()
    assert page.label.get() == CURL


def test_what_the_video_shows_beats_the_file_name(win, tmp_path):
    clip, = make(tmp_path, "Overhead Press.mp4")
    win.score.pick(clip)
    assert "Standing press" in win.score.hint.cget("text")
    sees(win, clip, None)  # not sure: the name is still a hint
    assert "Standing press" in win.score.hint.cget("text")
    win.seen.clear()
    win.score.pick(clip)
    sees(win, clip, "curl")
    assert CURL in win.score.hint.cget("text")


def test_it_says_so_when_nothing_is_recognised(win, tmp_path):
    clip, = make(tmp_path, "IMG_1.mp4")
    win.score.pick(clip)
    sees(win, clip, None)
    assert "Not sure" in win.score.hint.cget("text")
    before = win.score.label.get()
    win.score.hint.invoke()  # there is nothing to accept
    assert win.score.label.get() == before


def test_a_choice_already_made_is_left_alone(win, tmp_path):
    clip, = make(tmp_path, "IMG_1.mp4")
    win.score.pick(clip)
    win.score.choose_exercise(PRESS)
    sees(win, clip, "curl")
    assert win.score.label.get() == PRESS and not shown(win.score.hint)


def test_every_video_of_a_workout_is_looked_at_once(win, tmp_path):
    page = fill(win, tmp_path, "a.mp4", "b.mp4", "c.mp4")
    a, b, c = page.rows
    assert win.looker.options == [str(r.video) for r in page.rows] and "Looking" in b.said.cget("text")
    sees(win, a.video, "row")
    sees(win, b.video, None)
    assert "Row?" in a.hint.cget("text") and shown(a.hint) and a.exercise() is None
    assert not shown(b.hint) and "not sure" in b.said.cget("text") and "Looking" in c.said.cget("text")
    c.drop.invoke()
    sees(win, c.video, "curl")  # removed meanwhile
    win.looker.events.put(("end", 0))
    win.hear_look()
    assert win.looker is None
    win.dropped((str(tmp_path),))
    assert win.looker is None  # all seen before
    assert "Row?" in page.rows[0].hint.cget("text")


def test_scoring_comes_first_and_looking_goes_on_afterwards(win, tmp_path):
    page = fill(win, tmp_path, "a.mp4", "b.mp4")
    looker = win.looker
    page.rows[0].choose(CURL)
    go(win)
    assert looker.stopped and win.looker is None and "Looking" not in page.rows[1].said.cget("text")
    win.job.scores(tmp_path)
    win.listen()
    assert win.looker.options == [str(page.rows[1].video)]


def test_a_look_that_breaks_off_leaves_no_message(win, tmp_path):
    page = fill(win, tmp_path, "a.mp4")
    win.looker.events.put(("end", 1))
    win.hear_look()
    assert "Looking" not in page.rows[0].said.cget("text")


# Progress

def test_progress_shows_the_chart_and_the_numbers(win, tmp_path):
    from test_chart import CURLS, saved

    win.show("progress")
    assert "No sets" in win.progress.words.cget("text") and not usable(win.progress.keep)
    saved(*CURLS, (3, "row", 75, {}))
    win.show("progress")
    page = win.progress
    assert "2026-11-08" in page.words.cget("text") and usable(page.keep) and page.picture.cget("image")
    page.choose_exercise(chart.EXERCISES["row"].title.capitalize())
    assert "2026-11-08" not in page.words.cget("text") and "2026-11-03" in page.words.cget("text")
    page.save_to(tmp_path / "p.png")
    assert (tmp_path / "p.png").exists() and "p.png" in win.status.cget("text")


def edit_sets(win, *sets):
    from test_chart import saved

    saved(*sets)
    win.show("progress")
    page = win.progress
    page.edit.invoke()
    return page


def test_saved_sets_are_listed_newest_first_for_the_chosen_exercise(win):
    from test_chart import CURLS

    page = edit_sets(win, *CURLS, (3, "row", 75, {}))
    assert [row.date.get() for row in page.sets] == ["2026-11-20", "2026-11-08", "2026-11-03", "2026-11-01"]
    assert not shown(page.words)
    page.choose_exercise(chart.EXERCISES["row"].title.capitalize())
    assert [row.date.get() for row in page.sets] == ["2026-11-03"]
    page.edit.invoke()
    assert shown(page.words) and not page.sets


def test_a_set_is_only_deleted_after_a_second_click(win):
    from test_chart import CURLS

    page = edit_sets(win, *CURLS)
    page.sets[1].drop.invoke()
    assert len(history.load()) == 3 and "sure" in page.sets[1].drop.cget("text")
    page.sets[1].drop.invoke()
    assert [s["score"] for s in history.load()] == [70, 84] and len(page.sets) == 2
    assert "Deleted" in win.status.cget("text")


def test_a_set_can_be_corrected_and_mistakes_are_explained(win):
    from test_chart import CURLS

    page = edit_sets(win, *CURLS)
    row = page.sets[0]
    row.weight.set("lots")
    row.keep.invoke()
    assert "kilograms" in win.status.cget("text")
    row.weight.set("12,5")
    row.date.set("")
    row.keep.invoke()
    assert "date" in win.status.cget("text") and history.load()[-1].get("weight") is None
    row.date.set("2026-11-02")
    row.keep.invoke()
    assert [(s["when"][:10], s.get("weight")) for s in history.load()][1] == ("2026-11-02", 12.5)
    assert [r.date.get() for r in page.sets] == ["2026-11-08", "2026-11-02", "2026-11-01"]


def test_deleting_the_last_set_goes_back_to_the_empty_page(win):
    page = edit_sets(win, (1, "curl", 70, {}))
    page.sets[0].drop.invoke()
    page.sets[0].drop.invoke()
    assert "No sets" in page.words.cget("text") and shown(page.words) and not usable(page.edit)


def test_a_long_list_of_sets_shows_the_newest_and_then_more(win):
    page = edit_sets(win, *((1 + n % 28, "curl", 70, {}) for n in range(25)))
    assert len(page.sets) == 20 and shown(page.older)
    page.older.invoke()
    assert len(page.sets) == 25 and not shown(page.older)


def test_the_list_belongs_to_the_person_who_is_chosen(win):
    page = edit_sets(win, (1, "curl", 70, {}))
    win.pick_person("Sam")
    assert not page.sets and "No sets" in page.words.cget("text")


# Gym card

def test_the_gym_card_follows_the_ticks(win, tmp_path, monkeypatch):
    from test_card import CURL, RDL, ROW
    from test_chart import saved

    copied = []  # never the real clipboard: it belongs to whoever runs the tests
    monkeypatch.setattr(win.root, "clipboard_clear", copied.clear)
    monkeypatch.setattr(win.root, "clipboard_append", copied.append)
    page = win.card
    win.show("card")
    assert "No sets" in page.words.cget("text") and not usable(page.keep) and not usable(page.copy)
    saved(ROW, RDL, CURL)
    win.show("card")
    assert list(page.ticks) == ["curl", "rdl", "row"] and page.chosen() == ["curl", "rdl", "row"]
    assert page.picture.cget("image") and usable(page.keep)
    page.ticks["rdl"].set(False)
    page.draw()
    page.copy.invoke()
    assert "ROW" in copied[0] and "ROMANIAN" not in copied[0]
    page.save_to(tmp_path / "gym.png")
    page.save_to(tmp_path / "gym.png")
    assert (tmp_path / "gym.png").exists() and (tmp_path / "gym_v2.png").exists()
    win.show("score")
    win.show("card")
    assert page.chosen() == ["curl", "row"]  # a choice is kept


def test_all_ticks_of_the_gym_card_at_once(win):
    from test_card import RDL, ROW
    from test_chart import saved

    saved(ROW, RDL)
    page = win.card
    win.show("card")
    page.every.invoke()
    assert page.chosen() == [] and not usable(page.keep) and "Tick" in page.words.cget("text")
    page.every.invoke()
    assert page.chosen() == ["rdl", "row"] and usable(page.keep)


def test_the_gym_card_belongs_to_the_person_who_is_chosen(win):
    from test_card import ROW
    from test_chart import saved

    saved(ROW)
    win.show("card")
    win.pick_person("Sam")
    assert not win.card.ticks and "No sets" in win.card.words.cget("text")


def test_the_dark_chart_is_dark():
    from test_chart import CURLS, saved

    saved(*CURLS)
    assert sum(chart.picture("me", dark=True).getpixel((2, 2))) < 150 < sum(chart.picture("me").getpixel((2, 2)))


def test_the_video_line_matches_what_the_command_prints(tmp_path, monkeypatch, capsys):
    import synth
    from test_video import make_clip, small

    marks = small(synth.curl(2))
    clip = make_clip(tmp_path / "set.mp4", len(marks), audio=False)
    monkeypatch.setattr("formcoach.tracking.track", lambda *a, **k: marks)
    monkeypatch.setattr(cli, "render", lambda source, result, target, workers: target)
    assert cli.main(command(clip, "curl", 165)) == 0
    assert f"{SAVED}{tmp_path / 'set_coached.mp4'}" in capsys.readouterr().err.splitlines()


@pytest.mark.parametrize("line", [CLIP, NO_CLIP])
def test_the_best_and_worst_line_matches_what_the_command_prints(tmp_path, monkeypatch, capsys, line):
    target = tmp_path / "set_best_worst.mp4"
    import synth
    from test_video import make_clip, small

    marks = small(synth.curl(2))
    clip = make_clip(tmp_path / "set.mp4", len(marks), audio=False)
    monkeypatch.setattr("formcoach.tracking.track", lambda *a, **k: marks)
    monkeypatch.setattr("formcoach.best_worst.make", lambda *a: target if line == CLIP else None)
    assert cli.main(command(clip, "curl", 165, coached=False, best_worst=True)) == 0
    said = [x for x in capsys.readouterr().err.splitlines() if x.startswith(line)]
    assert len(said) == 1 and (line == NO_CLIP or said[0] == f"{CLIP}{target}")


def test_the_command_opens_the_window(monkeypatch):
    opened = []
    monkeypatch.setattr(window, "open_window", lambda: opened.append(1))
    assert cli.main(["window"]) == 0 and opened


@pytest.mark.parametrize("problem, tries", [("couldn't read file text.tcl", 3), ("no display name", 1)])
def test_a_hiccup_while_opening_is_tried_again_but_a_missing_screen_is_not(monkeypatch, problem, tries):
    tk = pytest.importorskip("tkinter")
    from formcoach import app

    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise tk.TclError(problem)
        return "window"

    monkeypatch.setattr(app, "Root", flaky)
    if tries == 1:
        with pytest.raises(tk.TclError):
            app._root()
    else:
        assert app._root() == "window"
    assert len(calls) == tries


def test_no_screen_is_explained(monkeypatch, capsys):
    tk = pytest.importorskip("tkinter")

    def fail():
        raise tk.TclError("no display")

    monkeypatch.setattr("formcoach.app.Window", fail)
    assert cli.main(["window"]) == 1
    assert "could not open a window" in capsys.readouterr().err


def test_opening_a_file_uses_the_right_program(monkeypatch):
    calls = []
    monkeypatch.setattr(window, "os", types.SimpleNamespace(name="posix"))
    monkeypatch.setattr(subprocess, "Popen", calls.append)
    monkeypatch.setattr(sys, "platform", "darwin")
    window.show_file(Path("a.mp4"))
    assert calls == [["open", "a.mp4"]]
