"""MediaPipe Pose, heavy model, on every frame."""

import os
from contextlib import contextmanager

import numpy as np

from .video import open_video, probe, read_frames, run_jobs

CHUNK = 300  # fixed, so the same video gives the same scores with any number of workers
WARM_UP = 30  # frames each worker tracks before its own part, so the joins are not visible


@contextmanager
def _quiet():
    """Hide MediaPipe's internal log lines. Python errors are raised as usual, outside this block."""
    saved, sink = os.dup(2), os.open(os.devnull, os.O_WRONLY)
    os.dup2(sink, 2)
    try:
        yield
    finally:
        os.dup2(saved, 2)
        os.close(saved)
        os.close(sink)


def _track_chunk(job):
    import cv2
    import mediapipe as mp

    path, first, last = job
    out = np.full((last - first, 33, 4), np.nan)
    with _quiet(), mp.solutions.pose.Pose(model_complexity=2, smooth_landmarks=False, min_detection_confidence=0.5,
                                          min_tracking_confidence=0.6) as pose:
        for i, picture in read_frames(path, max(0, first - WARM_UP), last):
            found = pose.process(cv2.cvtColor(picture, cv2.COLOR_BGR2RGB)).pose_landmarks
            if i >= first and found:
                h, w = picture.shape[:2]
                out[i - first] = [[p.x * w, p.y * h, p.z * w, p.visibility] for p in found.landmark]
    return out


def track(path, workers=4):
    """Landmarks as (frames, 33, x/y/z/visibility) in pixels. NaN where nobody was found."""
    frames = probe(path).frames
    jobs = [(path, a, min(frames, a + CHUNK)) for a in range(0, frames, CHUNK)]
    # Fetch the model once, before the workers start, so they do not all download it.
    _download_model()
    return np.concatenate(run_jobs(_track_chunk, jobs, workers))


def glimpse(path, first, last, count=24):
    """Landmarks of a few frames spread over the video, in the same form as track()."""
    import cv2
    import mediapipe as mp

    out = np.full((count, 33, 4), np.nan)
    cap = open_video(path)
    with _quiet(), mp.solutions.pose.Pose(static_image_mode=True, model_complexity=2) as pose:
        for n, i in enumerate(np.linspace(first, last - 1, count).astype(int)):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))  # close enough: which frame exactly does not matter here
            ok, picture = cap.read()
            found = pose.process(cv2.cvtColor(picture, cv2.COLOR_BGR2RGB)).pose_landmarks if ok else None
            if found:
                h, w = picture.shape[:2]
                out[n] = [[p.x * w, p.y * h, p.z * w, p.visibility] for p in found.landmark]
    cap.release()
    return out


def _download_model():
    import mediapipe as mp

    with _quiet():
        mp.solutions.pose.Pose(model_complexity=2).close()
