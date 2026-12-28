"""formcoach VIDEO --exercise curl --height 165"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

from . import FormCoachError, __version__, tracking
from .analysis import analyze
from .report import as_dict, as_text
from .scoring import load_limits
from .setfinder import EXERCISES
from .video import free_name, probe, render, safe_stem, shaking


def parser():
    p = argparse.ArgumentParser(prog="formcoach", description="Score every rep of a side-view workout video. "
                                "Everything runs on this computer; your video is not uploaded.")
    p.add_argument("video", type=Path)
    p.add_argument("--exercise", required=True, choices=list(EXERCISES))
    p.add_argument("--height", required=True, type=float, metavar="CM", help="your height in centimeters")
    p.add_argument("--start", type=float, metavar="SEC", help="ignore everything before this time")
    p.add_argument("--end", type=float, metavar="SEC", help="ignore everything after this time")
    p.add_argument("--out", type=Path, metavar="FOLDER", help="where to save (default: next to the video)")
    p.add_argument("--limits", type=Path, metavar="FILE", help="your own scoring limits (TOML)")
    p.add_argument("--json", type=Path, metavar="FILE", help="also save the numbers as JSON")
    p.add_argument("--no-video", action="store_true", help="print the scores only")
    p.add_argument("--cm-per-px", type=float, metavar="N", help="set the scale yourself")
    p.add_argument("--workers", type=int, default=max(1, min(8, (os.cpu_count() or 2) // 2)),
                   help="processes to use (default: %(default)s)")
    p.add_argument("--version", action="version", version=__version__)
    return p


def run(args):
    limits = load_limits(args.limits)  # find mistakes before the slow part
    info = probe(args.video)
    if args.cm_per_px is not None and not args.cm_per_px > 0:
        raise FormCoachError("--cm-per-px must be more than 0.")
    first = int((args.start or 0) * info.fps)
    last = info.frames if args.end is None else int(args.end * info.fps)
    if not 0 <= first < min(last, info.frames):
        raise FormCoachError(f"--start and --end must be inside the video (0 to {info.frames / info.fps:.1f} s).")
    say = lambda text: print(text, file=sys.stderr, flush=True)
    say(f"Tracking {info.frames} frames...")
    began = time.time()
    marks = tracking.track(args.video, workers=max(1, args.workers))
    window = (first, last) if args.start is not None or args.end is not None else None
    result = analyze(marks, info.fps, info.width, info.height, args.exercise, args.height, args.cm_per_px, window,
                     limits)
    if shaking(args.video, result.first, result.last, result.person_box) > 0.02:
        result.warnings.append("The camera moved during the set, so speeds and centimeters are less reliable.")
    print(as_text(result))
    folder = args.out or args.video.parent
    folder.mkdir(parents=True, exist_ok=True)
    if args.json:
        target = free_name(args.json)
        target.write_text(json.dumps(as_dict(result), indent=2, ensure_ascii=False), encoding="utf-8")
        say(f"Numbers saved: {target}")
    if not args.no_video:
        say("Drawing the video...")
        target = folder / f"{safe_stem(args.video)}_coached.mp4"
        say(f"Video saved: {render(args.video, result, target, args.workers)}")
    say(f"Done in {time.time() - began:.0f} s.")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = parser().parse_args(argv)
    try:
        run(args)
    except FormCoachError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
        return 130
    return 0
