"""What makes each exercise different when looking for reps."""

from dataclasses import dataclass

import numpy as np

from .pose import ANKLE, EAR, ELBOW, HEEL, HIP, KNEE, NOSE, SHOULDER, TOE, WRIST, angle


@dataclass(frozen=True)
class Move:
    title: str
    lowers_first: bool = False  # the rep starts at the top, like a push-up
    film: str = "the side"  # where the camera should be
    overhead: bool = False  # getting the weight into position, or away, looks like part of a rep
    toward: tuple = (HIP, SHOULDER)  # from the first to the second landmark is the way the person faces
    least: float = 40  # degrees of movement that count as a rep
    follows: str = "Weight"  # what goes up and down
    hold: str = "Squeeze"  # what the pause at the top is called
    short: str = ""  # for the video, where a long title gets too small to read

    @property
    def both_arms(self):
        """Both arms are clearly visible, so both are measured."""
        return self.film != "the side"


EXERCISES = {
    "curl": Move("BICEP CURL", toward=(EAR, NOSE)),
    "curl-front": Move("CURL (FRONT)", film="the front"),
    "row": Move("ROW"),
    "pushup": Move("PUSH-UP", lowers_first=True, follows="Shoulder", hold="Top hold"),
    "rdl": Move("ROMANIAN DEADLIFT", lowers_first=True, toward=(HEEL, TOE), least=25, hold="Top hold"),
    "press": Move("SEATED PRESS", lowers_first=True, overhead=True, toward=(HIP, KNEE), hold="Top hold"),
    "press-angle": Move("SEATED PRESS (ANGLED)", film="the front at an angle", lowers_first=True, overhead=True,
                        hold="Top hold"),
    "press-standing": Move("STANDING PRESS", toward=(HEEL, TOE), hold="Top hold"),
    "pullup": Move("PULL-UP", film="the front or back", overhead=True, follows="Shoulder",
                   hold="Top hold"),
    "triceps": Move("TRICEPS EXTENSION", lowers_first=True, overhead=True, toward=(HIP, KNEE), hold="Top hold"),
    "squat-goblet": Move("GOBLET SQUAT", lowers_first=True, overhead=True, toward=(HEEL, TOE), follows="Hip",
                         hold="Top hold"),
    "row-incline": Move("CHEST-SUPPORTED INCLINE ROW", short="INCLINE ROW"),
    "press-incline": Move("INCLINE DUMBBELL PRESS", lowers_first=True, overhead=True, toward=(HIP, KNEE),
                          hold="Top hold", short="INCLINE PRESS"),
}


def bend(body, exercise):
    """An angle that is smallest at the turning point of every rep."""
    if exercise == "rdl":
        return 180 - np.abs(body.angles["torso"])
    if exercise == "squat-goblet":
        return body.angles["knee"]
    if exercise == "press-standing":  # the turning point is at the top, where the arm is straight
        return 180 - body.angles["elbow"]
    return both_elbows(body) if EXERCISES[exercise].both_arms else body.angles["elbow"]


def both_elbows(body):
    """The average angle of the two elbows."""
    p = body.points
    return (body.angles["elbow"] + angle(p[:, SHOULDER + 1], p[:, ELBOW + 1], p[:, WRIST + 1])) / 2


def over_hands(body):
    """How far the middle of the shoulders is above the middle of the hands, in pixels."""
    p = body.points
    return (p[:, WRIST, 1] + p[:, WRIST + 1, 1] - p[:, SHOULDER, 1] - p[:, SHOULDER + 1, 1]) / 2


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
        elif exercise in ("press-standing", "pullup"):
            # At the bottom of a press and the top of a pull-up the hands can be a little below the shoulders.
            torso = np.linalg.norm(p[:, SHOULDER] - p[:, HIP], axis=1)
            ok = (lean < 40) & (p[:, WRIST, 1] < p[:, SHOULDER, 1] + 0.35 * torso)
            if exercise == "pullup":
                ok &= p[:, WRIST + 1, 1] < p[:, SHOULDER + 1, 1] + 0.35 * torso
            else:
                ok &= (a["knee"] > 140) & (a["hip"] > 135)
        elif exercise == "squat-goblet":  # the weight is held at the chest, so the elbows stay bent
            ok = (lean < 65) & (a["elbow"] < 110) & above(HIP, ANKLE) & above(WRIST, HIP)
        elif exercise == "row-incline":
            ok = (lean > 25) & (lean < 100) & (a["hip"] > 130) & above(SHOULDER, WRIST) & above(SHOULDER, HIP)
        elif exercise == "press-incline":  # lying back; at the bottom the hands can be a little below the shoulders
            torso = np.linalg.norm(p[:, SHOULDER] - p[:, HIP], axis=1)
            ok = (a["torso"] * np.sign(p[:, HIP, 0] - p[:, KNEE, 0]) > 25) & (lean < 85) & (a["knee"] < 150)
            ok &= p[:, WRIST, 1] < p[:, SHOULDER, 1] + 0.35 * torso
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
    if exercise == "squat-goblet":  # the hands can move against the chest, the hips tell the depth
        return -body.points[:, HIP, 1] * cm_per_px
    if exercise == "pullup":  # relative to the hands on the bar, for the same reason
        return over_hands(body) * cm_per_px
    if EXERCISES[exercise].both_arms:
        return -(body.hand[:, 1] + body.far_hand[:, 1]) / 2 * cm_per_px
    return -body.hand[:, 1] * cm_per_px
