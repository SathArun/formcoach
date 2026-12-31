"""Suggest the exercise from a quick look at the video.

Only ever a suggestion: the person confirms it. When two exercises look alike, or it may be one that formcoach does not
know, there is no suggestion.
"""

import json
import sys
from pathlib import Path

import numpy as np

from . import FormCoachError, tracking
from .pose import ANKLE, ELBOW, HIP, KNEE, SHOULDER, WRIST, angle, incline
from .precheck import ENOUGH, SIDE_ON, WrongView, look
from .video import probe

SAMPLES = 48  # with 24, a seated press showed its low position only once
HALFWAY = 0.38  # shoulders wider than this, but not SIDE_ON yet, may be a side or an angled view
EDGE = 0.15  # part of the video left out at both ends: walking in, picking up the weight, stopping the camera
SOME = 3  # frames that must show a telling position


def guess(landmarks, width, height):
    """The exercise these frames seem to show, or None. `landmarks` comes from tracking.glimpse()."""
    found = landmarks[~np.isnan(landmarks[:, 0, 0])]
    if len(found) < 2 * ENOUGH:
        return None
    exercise = _guess(found)
    if exercise:
        try:
            look(landmarks, width, height, exercise)
        except WrongView:  # never suggest what would be refused a moment later
            return None
    return exercise


def _guess(marks):
    p, seen = marks[..., :2], marks[..., 3]
    near = int(seen[:, [ELBOW + 1, WRIST + 1]].mean() > seen[:, [ELBOW, WRIST]].mean())
    at = lambda joint: p[:, joint + near]
    middle = lambda joint: (p[:, joint] + p[:, joint + 1]) / 2
    shoulders, hips = middle(SHOULDER), middle(HIP)
    torso = np.median(np.linalg.norm(shoulders - hips, axis=1))
    wide = np.abs(p[:, SHOULDER, 0] - p[:, SHOULDER + 1, 0]) / torso
    lean = np.abs(incline(hips, shoulders))  # 0 = upright
    thigh = np.abs(incline(at(KNEE), at(HIP)))  # 0 = standing, 90 = level
    knee = angle(at(HIP), at(KNEE), at(ANKLE))
    elbow = angle(at(SHOULDER), at(ELBOW), at(WRIST))
    arm = angle(at(ELBOW), at(SHOULDER), at(HIP))  # 0 = upper arm hangs down, 180 = straight up
    hand = (shoulders[:, 1] - at(WRIST)[:, 1]) / torso  # above the shoulders, in torso lengths
    spread = lambda values: np.subtract(*np.percentile(values, [90, 10])) if len(values) else 0
    front = lambda frames: np.median(wide[frames]) > SIDE_ON

    # Lying back on a sloped bench: the shoulders and the knees are on opposite sides of the hips.
    back = (shoulders[:, 0] - hips[:, 0]) * (at(KNEE)[:, 0] - hips[:, 0]) < 0
    sloped = (lean > 40) & (lean < 82) & (knee < 140) & back & (hand > -0.2)
    if sloped.mean() > 0.4:
        pressing = spread(elbow[sloped]) > 40 and spread(arm[sloped]) > 40  # else a fly, or a triceps extension
        return "press-incline" if pressing and not front(sloped) else None

    # Lying face down on one: straight like a plank, but the hands move and the body does not.
    hip = angle(at(SHOULDER), at(HIP), at(KNEE))
    prone = (lean > 35) & (lean < 82) & (hip > 145) & (knee > 140) & (hand < 0)
    if prone.mean() > 0.4 and spread(at(WRIST)[prone, 1]) > 2 * spread(shoulders[prone, 1]):
        return "row-incline" if spread(elbow[prone]) > 40 and not front(prone) else None

    lying = (lean > 55) & (thigh > 45) & (knee > 140) & (hand < 0)
    if lying.mean() > 0.4:
        # On the floor the hands stay and the body moves. Lying on a bench and rowing it is the other way round.
        body, hands = spread(shoulders[lying, 1]), spread(at(WRIST)[lying, 1])
        return "pushup" if spread(elbow[lying]) > 30 and body > hands else None

    upright = lean < 40
    raised = upright & (hand > 0.3)
    if raised.sum() >= ENOUGH and raised.mean() > 0.2:
        if front(raised):
            body, hands = spread(shoulders[raised, 1]) / torso, spread(at(WRIST)[raised, 1]) / torso
            if max(body, hands) < 0.2:
                return None
            return "pullup" if body > 2 * hands else "press-angle" if hands > 2 * body else None
        if np.median(wide[raised]) > HALFWAY:
            return None
        low = upright & (hand > -0.2) & (elbow < 140)  # the lower half of a rep
        if low.sum() < SOME or spread(elbow[raised | low]) < 30:
            return None
        still, drops = np.median(arm[low]) > 143, np.median(arm[low]) < 137
        if np.median(knee[raised]) > 150 and np.median(thigh[raised]) < 35:
            return "press-standing" if drops else None
        return "triceps" if still else "press" if drops else None

    standing = upright & (knee > 140) & (thigh < 35)
    bent, straight = standing & (elbow < 100), standing & (elbow > 130)

    over = (lean > 40) & (thigh < 45) & (hand < 0.3)
    if over.sum() >= ENOUGH and not front(over):
        if (over & (elbow < 115)).sum() >= SOME and over.mean() > 0.5:
            return "row" if spread(elbow[over]) > 30 else None
        if bent.sum() >= SOME:  # curls, and picking up the weight for them
            return None
        hinges = np.percentile(elbow[over], 20) > 130 and (lean < 20).sum() >= SOME
        return "rdl" if hinges and np.median(knee[over]) > 120 else None

    squatting = (knee < 120) & (thigh > 40) & (elbow < 100) & (lean < 60)  # with the weight held at the chest
    if squatting.sum() >= SOME:
        held = (squatting | standing) & (elbow < 110)
        chest = -0.6 < np.median(hand[held]) < -0.05  # a bar on the back or shoulders is higher
        return "squat-goblet" if chest and held.mean() > 0.5 and not front(held) else None
    if standing.mean() > 0.6 and bent.sum() >= SOME and straight.sum() >= SOME and np.median(arm[bent]) < 60:
        return "curl-front" if front(bent) else "curl"
    return None


def main(videos=None):
    """For the window: look at each video and print [video, exercise or null] as one line of JSON.

    Without `videos` the list comes as JSON from the input.
    """
    for video in json.load(sys.stdin) if videos is None else videos:
        try:
            info = probe(Path(video))
            skip = int(EDGE * info.frames)
            exercise = guess(tracking.glimpse(Path(video), skip, info.frames - skip, SAMPLES), info.width, info.height)
        except (FormCoachError, OSError, ValueError):  # scoring it will explain what is wrong
            exercise = None
        print(json.dumps([video, exercise]), flush=True)


if __name__ == "__main__":
    main()
