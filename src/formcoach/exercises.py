"""What makes each exercise different when looking for reps."""

from dataclasses import dataclass

import numpy as np

from .pose import ANKLE, EAR, ELBOW, HEEL, HIP, KNEE, NOSE, SHOULDER, TOE, WRIST, angle


@dataclass(frozen=True)
class Move:
    title: str
    lowers_first: bool = False  # the rep starts at the top, like a push-up
    front: bool = False  # filmed from the front instead of the side
    overhead: bool = False  # getting into position looks like part of a rep
    toward: tuple = (HIP, SHOULDER)  # from the first to the second landmark is the way the person faces
    least: float = 40  # degrees of movement that count as a rep


EXERCISES = {
    "curl": Move("BICEP CURL", toward=(EAR, NOSE)),
    "curl-front": Move("CURL (FRONT)", front=True),
    "row": Move("ROW"),
    "pushup": Move("PUSH-UP", lowers_first=True),
    "rdl": Move("ROMANIAN DEADLIFT", lowers_first=True, toward=(HEEL, TOE), least=25),
    "press": Move("SEATED PRESS", lowers_first=True, overhead=True, toward=(HIP, KNEE)),
    "triceps": Move("TRICEPS EXTENSION", lowers_first=True, overhead=True, toward=(HIP, KNEE)),
}


def bend(body, exercise):
    """An angle that is smallest at the turning point of every rep."""
    if exercise == "rdl":
        return 180 - np.abs(body.angles["torso"])
    if exercise == "curl-front":
        p = body.points
        return (body.angles["elbow"] + angle(p[:, SHOULDER + 1], p[:, ELBOW + 1], p[:, WRIST + 1])) / 2
    return body.angles["elbow"]


def in_position(body, exercise):
    """Frames where the body is in the posture of this exercise."""
    a, p = body.angles, body.points
    lean = np.abs(a["torso"])
    above = lambda i, j: p[:, i, 1] < p[:, j, 1]
    with np.errstate(invalid="ignore"):
        if exercise in ("curl", "curl-front"):
            ok = (lean < 35) & (a["knee"] > 140) & (a["hip"] > 135)
        elif exercise == "row":
            ok = (lean > 35) & (lean < 115) & above(SHOULDER, WRIST)
        elif exercise == "pushup":
            ok = (lean > 50) & (lean < 115) & (a["knee"] > 145) & (a["hip"] > 140)
        elif exercise == "rdl":
            ok = (lean < 115) & (a["knee"] > 100) & above(SHOULDER, WRIST) & above(HIP, ANKLE)
        else:
            seated = (lean < 50) & (a["knee"] < 150) & (a["hip"] < 155)
            ok = seated & above(WRIST if exercise == "press" else ELBOW, SHOULDER)
    return ok & (body.seen > 0.5)


def height_signal(body, exercise, cm_per_px):
    """Height in cm of the weight, or of the shoulders above the planted hand for push-ups."""
    if exercise == "pushup":  # relative to the hand, so a moving phone does not matter
        return (body.points[:, WRIST, 1] - body.points[:, SHOULDER, 1]) * cm_per_px
    if exercise == "curl-front":
        return -(body.hand[:, 1] + body.far_hand[:, 1]) / 2 * cm_per_px
    return -body.hand[:, 1] * cm_per_px
