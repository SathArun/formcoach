"""A quick look at a video, to find a bad camera angle before the slow part."""

import numpy as np

from . import FormCoachError, tracking
from .exercises import EXERCISES, posture
from .pose import HIP, MAIN, SHOULDER, make_body

SAMPLES = 24
ENOUGH = 5  # sampled frames in the right position before saying anything
# Shoulder width / torso length. Real side views measured up to 0.37 and front or angled views from 0.42.
SIDE_ON = 0.45
TWINS = {"curl": "curl-front", "curl-front": "curl", "press": "press-angle", "press-angle": "press"}


class WrongView(FormCoachError):
    """The camera angle does not fit the exercise."""


def check_view(points, exercise):
    """Raise WrongView if these frames (frames, 33, 2) do not show the side this exercise needs."""
    wide = np.nanmedian(np.abs(points[:, SHOULDER, 0] - points[:, SHOULDER + 1, 0]))
    torso = np.nanmedian(np.linalg.norm(points[:, SHOULDER] - points[:, HIP], axis=1))
    from_front, move, twin = wide > SIDE_ON * torso, EXERCISES[exercise], TWINS.get(exercise)
    if move.both_arms and not from_front:
        raise WrongView("This looks like a side view. " + (f"Use --exercise {twin} for it, or film" if twin else "Film")
                        + f" from {move.film}.")
    if from_front and not move.both_arms:
        hint = f" For this set filmed from {EXERCISES[twin].film}, use --exercise {twin}." if twin else ""
        raise WrongView("This looks like a front, back or angled view. Film from the side, with the working arm "
                        "nearest the camera." + hint)


def outside(body, frames):
    """Which of these frames show a body that is partly out of the picture."""
    p = body.points[frames][:, MAIN]
    return ((p[..., 0] < 0) | (p[..., 0] >= body.width) | (p[..., 1] < 0) | (p[..., 1] >= body.height)).any(1)


def look(landmarks, width, height, exercise):
    """Check a few frames from all over the video. Returns warnings, or raises WrongView."""
    found = landmarks[~np.isnan(landmarks[:, 0, 0])]
    if not len(found):
        return []
    sides = ("left",) if EXERCISES[exercise].both_arms else ("left", "right")
    bodies = [make_body(found, 30, width, height, side) for side in sides]
    body = max(bodies, key=lambda b: (posture(b, exercise) * b.visibility[:, MAIN].mean(1)).sum())
    ok = posture(body, exercise)
    if ok.sum() < ENOUGH:  # the set may be a small part of the video
        return []
    check_view(body.points[ok], exercise)
    if outside(body, ok).mean() > 0.5:
        return ["Part of your body seems to be outside the frame, so some numbers will be guesses. Film from further "
                "back if you can."]
    return []


def check(path, info, exercise, first=0, last=None):
    """Look at a video file. Takes a few seconds."""
    marks = tracking.glimpse(path, first, min(last or info.frames, info.frames), SAMPLES)
    return look(marks, info.width, info.height, exercise)
