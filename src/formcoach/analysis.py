"""From tracked landmarks to a scored set."""

from dataclasses import dataclass, field

import numpy as np

from . import FormCoachError
from .pose import HIP, MAIN, SHOULDER, Body, smooth
from .scale import cm_per_pixel
from .scoring import load_limits, score_reps
from .setfinder import EXERCISES, find_turns, pick_side, split_reps

# Shoulder width / torso length. Real side views measured up to 0.28 and a front view 0.62.
SIDE_ON = 0.45


@dataclass
class Result:
    exercise: str
    body: Body
    reps: list
    height: np.ndarray  # cm, 0 = lowest point
    speed: np.ndarray  # m/s
    first: int
    last: int
    cm_per_px: float
    scale_source: str
    limits: dict
    warnings: list = field(default_factory=list)

    @property
    def person_box(self):
        """Left, top, right and bottom of everywhere the body goes in the set, with some room around it."""
        p = self.body.to_image(self.body.points[self.first : self.last]).reshape(-1, 2)
        low, high = np.nanmin(p, 0), np.nanmax(p, 0)
        room = 0.1 * (high - low).max()
        return (*(low - room), *(high + room))

    @property
    def average(self):
        return float(np.mean([r.score for r in self.reps]))


def analyze(landmarks, fps, width, height, exercise, height_cm, cm_per_px=None, window=None, limits=None):
    """Score one set. `landmarks` is (frames, 33, 4) in pixels with NaN where nobody was found.

    `window` limits the search to (first, last) frames. `limits` comes from scoring.load_limits().
    """
    if exercise not in EXERCISES:
        raise FormCoachError(f"Unknown exercise '{exercise}'. Use one of: {', '.join(EXERCISES)}.")
    if not 100 <= height_cm <= 230:
        raise FormCoachError(f"The height must be in centimeters, between 100 and 230 (got {height_cm:g}).")
    if np.isnan(landmarks[:, 0, 0]).all():
        raise FormCoachError("I could not find a person in this video.")
    limits = (limits or load_limits())[exercise]
    body = pick_side(smooth(landmarks, fps), fps, width, height, exercise)
    turns, a, b = find_turns(body, exercise, window)
    _check_side_view(body, turns)
    if cm_per_px is None:
        scale, source = cm_per_pixel(body, height_cm, a, b)
    else:
        scale, source = cm_per_px, "given by you"
    reps, heights, speed, a, b = split_reps(body, exercise, scale, window)
    score_reps(body, exercise, reps, scale, limits)
    return Result(exercise, body, reps, heights, speed, a, b, scale, source, limits, _warnings(body, reps, fps))


def _check_side_view(body, turns):
    p = body.points[turns[0] : turns[-1] + 1]
    wide = np.nanmedian(np.abs(p[:, SHOULDER, 0] - p[:, SHOULDER + 1, 0]))
    torso = np.nanmedian(np.linalg.norm(p[:, SHOULDER] - p[:, HIP], axis=1))
    if wide > SIDE_ON * torso:
        raise FormCoachError("This looks like a front or back view. Film from the side, with the working arm "
                             "nearest the camera.")


def _warnings(body, reps, fps):
    out = []
    p = body.points[reps[0].start : reps[-1].end + 1][:, MAIN]
    outside = (p[..., 0] < 0) | (p[..., 0] >= body.width) | (p[..., 1] < 0) | (p[..., 1] >= body.height)
    if outside.any(1).mean() > 0.1:
        out.append("Part of your body is outside the frame, so some numbers are guesses. Film from further back.")
    if body.seen[reps[0].start : reps[-1].end + 1].mean() < 0.7:
        out.append("Parts of your body are hard to see, so treat these numbers as approximate.")
    if fps < 24:
        out.append(f"The video has only {fps:.0f} frames per second, so the times are rough.")
    return out
