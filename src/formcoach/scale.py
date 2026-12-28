"""Turn pixels into centimeters from the person's height."""

import numpy as np

from . import FormCoachError
from .pose import ANKLE, EAR, ELBOW, HEEL, HIP, KNEE, SHOULDER, WRIST

# Share of standing height, from average adult proportions. Individuals differ by a few percent.
EAR_TO_HEEL = 0.90
LEG = 0.491  # hip to ankle
ARM = 0.332  # shoulder to wrist


def cm_per_pixel(body, height_cm, first, last):
    """Return (scale, how it was measured). Standing frames are preferred; limb lengths are the fallback."""
    a, frames = body.angles, slice(first, last)
    with np.errstate(invalid="ignore"):
        standing = (np.abs(a["torso"]) < 12) & (a["knee"] > 165) & (a["hip"] > 165) & (body.seen > 0.6)
    standing = standing[frames]
    if standing.sum() >= body.fps / 2:
        p = body.points[frames][standing]
        floor = (p[:, HEEL, 1] + p[:, HEEL + 1, 1]) / 2
        tall = np.nanmedian(floor - p[:, EAR, 1])
        if tall > 0:
            return EAR_TO_HEEL * height_cm / tall, "standing height"
    p = body.points[frames]
    length = lambda i, j: np.linalg.norm(p[:, i] - p[:, j], axis=1)
    leg = np.nanmedian(length(HIP, KNEE) + length(KNEE, ANKLE))
    arm = np.nanpercentile(length(SHOULDER, ELBOW) + length(ELBOW, WRIST), 95)
    if not (leg > 0 and arm > 0):
        raise FormCoachError("I could not measure your body in this video. Pass the scale with --cm-per-px.")
    return float(np.mean([LEG * height_cm / leg, ARM * height_cm / arm])), "limb lengths"
