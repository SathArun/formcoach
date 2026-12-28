"""Turn pixels into centimeters from the person's height."""

import numpy as np

from . import FormCoachError
from .pose import ANKLE, EAR, ELBOW, HEEL, HIP, KNEE, SHOULDER, WRIST

# Share of standing height, from average adult proportions. Individuals differ by a few percent.
EAR_TO_HEEL = 0.90
LEG = 0.491  # hip to ankle
ARM = 0.332  # shoulder to wrist


def cm_per_pixel(body, height_cm, first, last, both_arms=False, hanging=False):
    """Return (scale, how it was measured). Standing frames are preferred; limb lengths are the fallback.

    With `both_arms` (seated, filmed at an angle) the thighs point at the camera and look short, so only the arms count.
    `hanging` people have straight legs too, but their feet point down or their knees bend away from the camera.
    """
    a, frames = body.angles, slice(first, last)
    with np.errstate(invalid="ignore"):
        standing = (np.abs(a["torso"]) < 12) & (a["knee"] > 165) & (a["hip"] > 165) & (body.seen > 0.6)
    standing = standing[frames]
    if not hanging and standing.sum() >= body.fps / 2:
        p = body.points[frames][standing]
        floor = (p[:, HEEL, 1] + p[:, HEEL + 1, 1]) / 2
        tall = np.nanmedian(floor - p[:, EAR, 1])
        if tall > 0:
            return EAR_TO_HEEL * height_cm / tall, "standing height"
    p = body.points[frames]
    length = lambda i, j: np.linalg.norm(p[:, i] - p[:, j], axis=1)
    leg = np.nanmedian(length(HIP, KNEE) + length(KNEE, ANKLE))
    reach = lambda k: np.nanpercentile(length(SHOULDER + k, ELBOW + k) + length(ELBOW + k, WRIST + k), 95)
    arm = np.mean([reach(0), reach(1)]) if both_arms else reach(0)
    if not (leg > 0 and arm > 0):
        raise FormCoachError("I could not measure your body in this video. Pass the scale with --cm-per-px.")
    if both_arms:
        return float(ARM * height_cm / arm), "arm length"
    return float(np.mean([LEG * height_cm / leg, ARM * height_cm / arm])), "limb lengths"
