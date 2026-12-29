"""From tracked landmarks to a scored set."""

from dataclasses import dataclass, field

import numpy as np

from . import FormCoachError
from .exercises import EXERCISES
from .pose import ELBOW, SHOULDER, WRIST, Body, angle, smooth
from .precheck import check_view, outside
from .scale import cm_per_pixel
from .scoring import load_limits, score_reps
from .setfinder import find_turns, pick_side, split_reps

UNEVEN = 10  # degrees between the left and right lockout worth mentioning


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
    bench: float | None = None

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


def check_height(height_cm):
    if not 100 <= height_cm <= 230:
        raise FormCoachError(f"The height must be in centimeters, between 100 and 230 (got {height_cm:g}).")


def analyze(landmarks, fps, width, height, exercise, height_cm, cm_per_px=None, window=None, limits=None,
            bench=None):
    """Score one set. `landmarks` is (frames, 33, 4) in pixels with NaN where nobody was found.

    `window` limits the search to (first, last) frames. `limits` comes from scoring.load_limits().
    `bench` is how far the backrest leans back from upright, in degrees. Only the seated press uses it.
    """
    if exercise not in EXERCISES:
        raise FormCoachError(f"Unknown exercise '{exercise}'. Use one of: {', '.join(EXERCISES)}.")
    check_height(height_cm)
    if np.isnan(landmarks[:, 0, 0]).all():
        raise FormCoachError("I could not find a person in this video.")
    limits = dict((limits or load_limits())[exercise])
    if exercise == "press" and bench is None:
        del limits["pad"]
    body = pick_side(smooth(landmarks, fps), fps, width, height, exercise)
    turns, a, b = find_turns(body, exercise, window)
    check_view(body.points[turns[0] : turns[-1] + 1], exercise)
    if cm_per_px is None:
        scale, source = cm_per_pixel(body, height_cm, a, b, EXERCISES[exercise].both_arms,
                                    hanging=exercise == "pullup")
    else:
        scale, source = cm_per_px, "given by you"
    reps, heights, speed, a, b = split_reps(body, exercise, scale, window)
    score_reps(body, exercise, reps, scale, limits, bench)
    warnings = _warnings(body, reps, fps) + _blind_spots(exercise, bench)
    if exercise == "press-angle":
        warnings += _uneven_lockout(body, reps)
    return Result(exercise, body, reps, heights, speed, a, b, scale, source, limits, warnings, bench)


def _uneven_lockout(body, reps):
    """A straight arm looks straight from every angle, so one elbow that stays bent is worth a remark."""
    p = body.points
    elbows = [angle(p[:, SHOULDER + k], p[:, ELBOW + k], p[:, WRIST + k]) for k in (0, 1)]
    left, right = (np.median([np.nanmax(e[r.end : r.after + 1]) for r in reps]) for e in elbows)
    if not abs(left - right) >= UNEVEN:
        return []
    return [f"Your arms do not lock out evenly: at the top your left elbow reaches {left:.0f}° and your right "
            f"{right:.0f}°."]


def _blind_spots(exercise, bench):
    """What this view cannot tell, so a high score is not misread."""
    if exercise == "curl-front":
        return ["From the front I cannot see torso swing, elbows drifting forward or elbow angles. Do not compare "
                "this score with a side view."]
    if exercise == "pullup":
        return ["From the front or back I cannot see swinging forward and back, only from side to side."]
    if exercise == "squat-goblet":
        return ["From the side I cannot see your knees caving in."]
    if exercise == "press-incline":
        return ["From the side I cannot see how far your elbows flare out, and the weights partly hide your hands."]
    if exercise == "press-angle":
        return ["From this angle I cannot see your back on the pad or the weight over your shoulders. Do not compare "
                "this score with a side view."]
    if exercise == "press" and bench is None:
        return ["I did not score your back on the pad. Add --bench with the backrest's lean in degrees "
                "(0 = upright) to include it."]
    return []


def _warnings(body, reps, fps):
    out = []
    if outside(body, slice(reps[0].start, reps[-1].end + 1)).mean() > 0.1:
        out.append("Part of your body is outside the frame, so some numbers are guesses. Film from further back.")
    if body.seen[reps[0].start : reps[-1].end + 1].mean() < 0.7:
        out.append("Parts of your body are hard to see, so treat these numbers as approximate.")
    if fps < 24:
        out.append(f"The video has only {fps:.0f} frames per second, so the times are rough.")
    return out
