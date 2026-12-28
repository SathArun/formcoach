"""Body geometry on MediaPipe landmarks. Arrays are (frames, 33 points, x/y/z/visibility) in pixels."""

from dataclasses import dataclass, field

import numpy as np
from scipy.signal import medfilt, savgol_filter

NOSE, EAR = 0, 7
SHOULDER, ELBOW, WRIST, PINKY, INDEX = 11, 13, 15, 17, 19
HIP, KNEE, ANKLE, HEEL, TOE = 23, 25, 27, 29, 31
MAIN = [SHOULDER, ELBOW, WRIST, HIP, KNEE, ANKLE]
# Index map that swaps left and right landmarks.
SWAP = np.array([0, 4, 5, 6, 1, 2, 3, 8, 7, 10, 9] + [j + 1 if j % 2 else j - 1 for j in range(11, 33)])


def angle(a, b, c):
    """Angle at b, in degrees (180 = straight)."""
    u, v = a - b, c - b
    norm = np.linalg.norm(u, axis=-1) * np.linalg.norm(v, axis=-1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.degrees(np.arccos(np.clip((u * v).sum(-1) / norm, -1, 1)))


def incline(a, b):
    """Direction from a to b in degrees: 0 = straight up, positive = to the right."""
    d = b - a
    return np.degrees(np.arctan2(d[..., 0], -d[..., 1]))


def odd(n, least=5):
    return max(least, int(round(n)) | 1)


def runs(mask):
    """(start, end) of every stretch of True values; end is exclusive."""
    edges = np.flatnonzero(np.diff(np.r_[0, np.asarray(mask, int), 0]))
    return list(zip(edges[::2], edges[1::2]))


def smooth(landmarks, fps):
    """Remove jitter without flattening fast movement. Gaps stay gaps."""
    out = landmarks.copy()
    window = odd(7 * fps / 30)
    for a, b in runs(~np.isnan(out[:, 0, 0])):
        if b - a < window + 2:
            continue
        for k in range(33):
            for d in (0, 1):
                clean = medfilt(np.pad(out[a:b, k, d], 2, mode="edge"), 3)[2:-2]
                out[a:b, k, d] = savgol_filter(clean, window, 2)
    return out


@dataclass
class Body:
    """Landmarks turned so the near side is always "left" and the person always faces left."""

    points: np.ndarray  # (frames, 33, 2)
    visibility: np.ndarray  # (frames, 33)
    fps: float
    width: int
    height: int
    flipped: bool = False
    near: str = "left"
    angles: dict = field(default_factory=dict)

    def __post_init__(self):
        p = lambda j: self.points[:, j]
        hips, shoulders = (p(HIP) + p(HIP + 1)) / 2, (p(SHOULDER) + p(SHOULDER + 1)) / 2
        self.angles = {
            "elbow": angle(p(SHOULDER), p(ELBOW), p(WRIST)),
            "upper_arm": angle(p(ELBOW), p(SHOULDER), p(HIP)),
            "hip": angle(p(SHOULDER), p(HIP), p(KNEE)),
            "knee": angle(p(HIP), p(KNEE), p(ANKLE)),
            "body": angle(p(SHOULDER), p(HIP), p(ANKLE)),
            "head": angle(p(EAR), p(SHOULDER), p(HIP)),
            "torso": incline(p(HIP), p(SHOULDER)),
            "torso_mid": incline(hips, shoulders),
        }

    @property
    def hand(self):
        return (self.points[:, WRIST] + self.points[:, PINKY] + self.points[:, INDEX]) / 3

    @property
    def far_hand(self):
        return (self.points[:, WRIST + 1] + self.points[:, PINKY + 1] + self.points[:, INDEX + 1]) / 3

    @property
    def seen(self):
        """How clearly the near side is visible, smoothed, 0 where nobody is tracked."""
        return medfilt(np.nan_to_num(self.visibility[:, MAIN].mean(1)), 9)

    def to_image(self, xy):
        """Back from turned coordinates to the real picture."""
        xy = np.asarray(xy, float)
        return np.stack([self.width - xy[..., 0], xy[..., 1]], -1) if self.flipped else xy


def make_body(landmarks, fps, width, height, side="left", face_right=False):
    marks = landmarks[:, SWAP] if side == "right" else landmarks
    points = marks[..., :2].copy()
    if face_right:
        points[..., 0] = width - points[..., 0]
    return Body(points, marks[..., 3], fps, width, height, face_right, side)
