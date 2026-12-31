"""formcoach VIDEO --exercise curl --height 165"""

import argparse
import datetime as dt
import json
import math
import os
import sys
import time
from pathlib import Path

from . import FormCoachError, __version__, best_worst, chart, history, precheck, settings, tracking, window, workout
from .analysis import analyze, check_height
from .exercises import EXERCISES
from .report import as_dict, as_text
from .scoring import load_limits
from .video import free_name, probe, render, safe_stem, shaking


def add_common(p):
    """Options for scoring one video and for scoring a folder."""
    p.add_argument("--height", type=float, metavar="CM", help="your height in centimeters (needed the first time, "
                   "then remembered)")
    p.add_argument("--out", type=Path, metavar="FOLDER", help="where to save (default: next to the video)")
    p.add_argument("--limits", type=Path, metavar="FILE", help="your own scoring limits (TOML)")
    p.add_argument("--no-video", action="store_true", help="print the scores only")
    p.add_argument("--best-worst", action="store_true",
                   help="also make a short clip with your best and worst rep side by side")
    p.add_argument("--bench", metavar="DEG", help="seated press: how far the backrest leans back from upright, "
                   "in degrees (then remembered; 'off' forgets it)")
    p.add_argument("--workers", type=int, default=max(1, min(8, (os.cpu_count() or 2) // 2)),
                   help="processes to use (default: %(default)s)")
    p.add_argument("--person", default="me", metavar="NAME", help="whose progress this counts for (default: me)")
    p.add_argument("--no-history", action="store_true",
                   help="do not save anything: no progress, height or bench angle")


def moment(text):
    """When a set was done, from --date, in local time like every saved set."""
    try:
        when = dt.datetime.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError("type the date as year-month-day, like 2026-12-28") from None
    if when.tzinfo:
        when = when.astimezone().replace(tzinfo=None)
    if when.date() > dt.date.today():
        raise argparse.ArgumentTypeError("the date of the set is in the future")
    return when


def number(text):
    if not math.isfinite(value := float(text)):  # "nan" and "inf" are numbers to Python
        raise ValueError
    return value


def parser():
    p = argparse.ArgumentParser(prog="formcoach", description="Score every rep of a side-view workout video. "
                                "Everything runs on this computer; your video is not uploaded.",
                                epilog="Prefer a window? formcoach window. "
                                "Score a whole folder: formcoach workout FOLDER. "
                                "See how you change over time: formcoach progress")
    p.add_argument("video", type=Path)
    p.add_argument("--exercise", required=True, choices=list(EXERCISES))
    add_common(p)
    p.add_argument("--weight", metavar="KG", help="the weight you lifted, saved with your progress (for dumbbells, "
                   "always give the weight of one; 0 for body weight only)")
    p.add_argument("--start", type=number, metavar="SEC", help="ignore everything before this time")
    p.add_argument("--end", type=number, metavar="SEC", help="ignore everything after this time")
    p.add_argument("--json", type=Path, metavar="FILE", help="also save the numbers as JSON")
    p.add_argument("--cm-per-px", type=number, metavar="N", help="set the scale yourself")
    p.add_argument("--date", type=moment, metavar="YYYY-MM-DD",
                   help="when the set was done (default: read from the video)")
    p.add_argument("--version", action="version", version=__version__)
    return p


def workout_parser():
    p = argparse.ArgumentParser(prog="formcoach workout", description="Score every video in a folder. You are asked "
                                "for the exercise of each one first; then it runs on its own.")
    p.add_argument("folder", type=Path)
    add_common(p)
    return p


def window_parser():
    return argparse.ArgumentParser(prog="formcoach window", description="Score videos and see your progress in a "
                                   "window instead of typing commands.")


def progress_parser():
    p = argparse.ArgumentParser(prog="formcoach progress", description="Show how your sets change over time.")
    p.add_argument("--exercise", choices=list(EXERCISES))
    p.add_argument("--person", default="me", metavar="NAME")
    p.add_argument("--chart", type=Path, metavar="FILE", help="also save a picture of your scores over time (.png)")
    p.add_argument("--limits", type=Path, metavar="FILE", help="your own scoring limits (TOML)")
    return p


def show_progress(args):
    limits = load_limits(args.limits)
    if args.chart and args.chart.suffix.lower() != ".png":
        raise FormCoachError("The chart is a picture: use a file name that ends in .png.")
    print(history.report(args.person, args.exercise, limits))
    if args.chart:
        args.chart.parent.mkdir(parents=True, exist_ok=True)
        target = free_name(args.chart)
        chart.picture(args.person, args.exercise, limits).save(target)
        say(f"Chart saved: {target}")


def remember(args, result):
    when = (args.date or history.corrected(args.video, args.person, args.exercise)
            or history.recorded(args.video))
    weight = history.kilos(args.weight)
    before = history.previous(args.person, args.exercise, when)
    if before:
        print(f"Your set before this one ({before['when'][:10]}) scored {before['score']:.0f}"
              f"{history.with_weight(before.get('weight'))}; this one scored {result.average:.0f}"
              f"{history.with_weight(weight)}: {history.score_word(before['score'], result.average)}. "
              f"Details: formcoach progress --exercise {args.exercise}")
    history.save(result, args.video, when, args.person, weight)


def bench_angle(text):
    """Degrees from --bench. None if it was not given or is 'off'."""
    if text is None or text.lower() == "off":
        return None
    try:
        angle = float(text)
    except ValueError:
        angle = -1
    if not 0 <= angle <= 60:
        raise FormCoachError("--bench must be between 0 (upright) and 60 degrees, or 'off'.")
    return angle


def fill_in(args, bench):
    """Height and bench angle: from the command, else as remembered for this person."""
    height, ask_bench = args.height, args.exercise == "press" and args.bench is None
    saved = settings.load(args.person) if height is None or ask_bench else {}
    if height is None:
        height = saved.get("height")
        if height is None:
            who = "" if args.person == "me" else f" for {args.person}"
            raise FormCoachError(f"I do not know the height{who} yet. Add --height with the height in centimeters, "
                                 "for example --height 165. It is remembered after that.")
        say(f"Using the saved height, {height:g} cm. Change it with --height.")
    check_height(height)
    if ask_bench and "bench" in saved:
        bench = saved["bench"]
        say(f"Using the saved bench angle, {bench:g}°. If this bench is different, add --bench with its angle, "
            "or --bench off.")
    return height, bench


def say(text):
    print(text, file=sys.stderr, flush=True)


def run_workout(args):
    load_limits(args.limits)  # find mistakes before asking anything
    bench_angle(args.bench)
    found = workout.videos(args.folder)
    args.exercise = None
    height, _ = fill_in(args, None)
    jobs = workout.ask(found, args.person, say)
    if not jobs:
        say("Nothing to score.")
        return 0
    jobs, problems = workout.check(jobs, lambda video, exercise: precheck.check(video, probe(video), exercise), say)

    def score(video, exercise, weight):
        kg = [] if weight is None else ["--weight", f"{weight:g}"]
        return run(parser().parse_args([str(video.absolute()), "--exercise", exercise, *kg], argparse.Namespace(
            **{**vars(args), "height": height, "checked": True})))

    results, failed = workout.score_all(jobs, score, say)
    print(workout.summary(results, problems + failed))
    return 0 if results else 1


def run(args):
    """Score one video and return the result."""
    if args.video.is_dir():
        raise FormCoachError(f"{args.video} is a folder. To score every video in it: formcoach workout FOLDER")
    limits = load_limits(args.limits)  # find mistakes before the slow part
    weight = history.kilos(args.weight)
    info = probe(args.video)
    if args.cm_per_px is not None and not args.cm_per_px > 0:
        raise FormCoachError("--cm-per-px must be more than 0.")
    bench = bench_angle(args.bench)
    first = int((args.start or 0) * info.fps)
    last = info.frames if args.end is None else int(args.end * info.fps)
    if not 0 <= first < min(last, info.frames):
        raise FormCoachError(f"--start and --end must be inside the video (0 to {info.frames / info.fps:.1f} s).")
    height, bench = fill_in(args, bench)
    if not getattr(args, "checked", False):
        for note in precheck.check(args.video, info, args.exercise, first, last):
            say(f"Note: {note}")
    folder = args.out or args.video.parent
    for place in [folder] + ([args.json.parent] if args.json else []):  # find out before the slow part
        try:
            place.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise FormCoachError(f"I cannot save anything in {place}: {e}") from e
    say(f"Tracking {info.frames} frames...")
    began = time.time()
    marks = tracking.track(args.video, workers=max(1, args.workers))
    window = (first, last) if args.start is not None or args.end is not None else None
    result = analyze(marks, info.fps, info.width, info.height, args.exercise, height, args.cm_per_px, window,
                     limits, bench)
    if shaking(args.video, result.first, result.last, result.person_box) > 0.02:
        result.warnings.append("The camera moved during the set, so speeds and centimeters are less reliable.")
    print(as_text(result))
    if not args.no_history:
        try:
            remember(args, result)
        except (FormCoachError, OSError) as e:  # never lose a finished result over this
            say(f"Note: progress was not saved. {e}")
        given = {} if args.height is None else {"height": height}
        if args.exercise == "press" and args.bench is not None:
            given["bench"] = bench
        try:
            if given:
                settings.save(args.person, **given)
        except (FormCoachError, OSError) as e:
            say(f"Note: your height and bench angle were not saved. {e}")
    if args.json:
        target = free_name(args.json)
        numbers = {**as_dict(result), "weight_kg": weight}
        target.write_text(json.dumps(numbers, indent=2, ensure_ascii=False), encoding="utf-8")
        say(f"Numbers saved: {target}")
    if not args.no_video:
        say("Drawing the video...")
        target = folder / f"{safe_stem(args.video)}_coached.mp4"
        try:
            say(f"Video saved: {render(args.video, result, target, args.workers)}")
        except Exception as e:  # the set is scored and saved, so it still counts
            say(f"Note: the coached video was not made. {e}")
    if args.best_worst:
        try:
            made = best_worst.make(args.video, result, folder / f"{safe_stem(args.video)}_best_worst.mp4")
            say(f"Best and worst rep saved: {made}" if made else
                "No best and worst clip: it needs two full reps with different scores.")
        except Exception as e:
            say(f"No best and worst clip: {e}")
    say(f"Done in {time.time() - began:.0f} s.")
    return result


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    argv = sys.argv[1:] if argv is None else argv
    commands = {"progress": (show_progress, progress_parser), "workout": (run_workout, workout_parser),
                "window": (lambda _: window.open_window(), window_parser)}
    work, options = commands.get(argv[0] if argv else None, (run, parser))
    args = options().parse_args(argv[1:] if work is not run else argv)
    try:
        code = work(args)
    except (FormCoachError, OSError) as e:  # OSError: a full disk, a file in use, a folder that may not be changed
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
        return 130
    return code if isinstance(code, int) else 0
