"""What makes each exercise different when looking for reps."""

from dataclasses import dataclass

import numpy as np

from .pose import ANKLE, EAR, ELBOW, HEEL, HIP, KNEE, NOSE, SHOULDER, TOE, WRIST, angle


@dataclass(frozen=True)
class Move:
    title: str
    lowers_first: bool = False  # the rep starts at the top, like a push-up
    film: str = "the side"  # where the camera should be
    overhead: bool = False  # getting into position looks like part of a rep
    toward: tuple = (HIP, SHOULDER)  # from the first to the second landmark is the way the person faces
    least: float = 40  # degrees of movement that count as a rep

    @property
    def both_arms(self):
        """Both arms are clearly visible, so both are measured."""
        return self.film != "the side"


EXERCISES = {
    "curl": Move("BICEP CURL", toward=(EAR, NOSE)),
    "curl-front": Move("CURL (FRONT)", film="the front"),
    "row": Move("ROW"),
    "pushup": Move("PUSH-UP", lowers_first=True),
    "rdl": Move("ROMANIAN DEADLIFT", lowers_first=True, toward=(HEEL, TOE), least=25),
    "press": Move("SEATED PRESS", lowers_first=True, overhead=True, toward=(HIP, KNEE)),
    "press-angle": Move("SEATED PRESS (ANGLED)", film="the front at an angle", lowers_first=True, overhead=True),
    "triceps": Move("TRICEPS EXTENSION", lowers_first=True, overhead=True, toward=(HIP, KNEE)),
}


def bend(body, exercise):
    """An angle that is smallest at the turning point of every rep."""
    if exercise == "rdl":
        return 180 - np.abs(body.angles["torso"])
    if EXERCISES[exercise].both_arms:
        p = body.points
        return (body.angles["elbow"] + angle(p[:, SHOULDER + 1], p[:, ELBOW + 1], p[:, WRIST + 1])) / 2
    return body.angles["elbow"]


def in_position(body, exercise):
    """Frames where the body is clearly seen in the posture of this exercise."""
    return posture(body, exercise) & (body.seen > 0.5)


def posture(body, exercise):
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
            ok = seated & above(ELBOW if exercise == "triceps" else WRIST, SHOULDER)
    return ok


def height_signal(body, exercise, cm_per_px):
    """Height in cm of the weight, or of the shoulders above the planted hand for push-ups."""
    if exercise == "pushup":  # relative to the hand, so a moving phone does not matter
        return (body.points[:, WRIST, 1] - body.points[:, SHOULDER, 1]) * cm_per_px
    if EXERCISES[exercise].both_arms:
        return -(body.hand[:, 1] + body.far_hand[:, 1]) / 2 * cm_per_px
    return -body.hand[:, 1] * cm_per_px
