"""A made-up person whose reps, timing and angles are known exactly."""

import numpy as np

from formcoach.pose import SWAP

CM_PER_PX = 0.2
HEIGHT_CM = 165
W, H = 720, 1280
PX = HEIGHT_CM / CM_PER_PX  # body height in pixels
TORSO, THIGH, SHIN, UPPER, FORE = 0.288 * PX, 0.245 * PX, 0.246 * PX, 0.186 * PX, 0.146 * PX


def d(deg):
    """Unit vector: 0 = up, positive = to the right."""
    return np.array([np.sin(np.radians(deg)), -np.cos(np.radians(deg))])


def profile(reps, first, pause, second, rest, fps, lead=1.0, tail=1.0):
    """0 = start position, 1 = turning point, moving smoothly in between."""
    n = lambda s: int(round(s * fps))
    ease = lambda k: (1 - np.cos(np.pi * np.arange(1, k + 1) / k)) / 2
    one = [ease(n(first)), np.ones(n(pause)), 1 - ease(n(second)), np.zeros(n(rest))]
    return np.concatenate([np.zeros(n(lead))] + one * reps + [np.zeros(n(tail))])


def frame(sh, el, wr, hi, kn, an, ear, nose):
    p = np.zeros((33, 4))
    p[:, 3] = 0.95
    p[:11, :2] = nose
    for j, at in ((7, ear), (11, sh), (13, el), (15, wr), (17, wr), (19, wr), (21, wr), (23, hi), (25, kn), (27, an),
                  (29, an + [4, 0.036 * PX]), (31, an + [-30, 0.036 * PX])):
        p[j, :2] = at
        p[j + 1, :2] = at + np.array([5, 0])
        p[j + 1, 3] = 0.6
    return p


def curl(reps=5, lift=0.8, pause=0.4, lower=1.6, rest=0.5, bottom=165, top=45, swing=0, drift=0, fps=30, **kw):
    out = []
    for p in profile(reps, lift, pause, lower, rest, fps, **kw):
        an = np.array([360.0, 1150.0])
        kn = an + d(0) * SHIN
        hi = kn + d(0) * THIGH
        sh = hi + d(swing * p) * TORSO
        up = 180 + swing * p + drift * p
        el = sh + d(up) * UPPER
        wr = el + d(up + 180 - (bottom + (top - bottom) * p)) * FORE
        ear = np.array([sh[0], an[1] + 0.036 * PX - 0.90 * PX])
        out.append(frame(sh, el, wr, hi, kn, an, ear, ear + [-25, 5]))
    return np.array(out)


def row(reps=5, lift=0.7, pause=0.5, lower=1.6, rest=0.5, rise=0, reach=1, fps=30, **kw):
    out = []
    for p in reach * profile(reps, lift, pause, lower, rest, fps, **kw):
        an = np.array([460.0, 1150.0])
        kn = an + d(0) * SHIN
        hi = kn + d(0) * THIGH
        t = -75 + rise * p
        sh = hi + d(t) * TORSO
        up = 180 - 85 * p
        el = sh + d(up) * UPPER
        wr = el + d(up + 15 + 80 * p) * FORE
        ear = sh + d(t) * 60
        out.append(frame(sh, el, wr, hi, kn, an, ear, ear + [-20, 15]))
    return np.array(out)


def pushup(reps=5, lower=1.2, pause=0.2, lift=0.8, rest=0.4, sag=0, high=0.985, low=0.68, fps=30, **kw):
    out = []
    hand, an = np.array([250.0, 700.0]), np.array([1000.0, 660.0])
    for p in profile(reps, lower, pause, lift, rest, fps, **kw):
        reach = (high + (low - high) * p) * (UPPER + FORE)
        sh = hand + [0, -reach]
        a = np.arccos((UPPER**2 + reach**2 - FORE**2) / (2 * UPPER * reach))
        el = sh + d(180 - np.degrees(a)) * UPPER
        line = an - sh
        across = np.array([-line[1], line[0]]) / np.linalg.norm(line)
        hi, kn = sh + line * 0.37 + across * sag / CM_PER_PX, sh + line * 0.69
        ear = sh - line / np.linalg.norm(line) * 60
        out.append(frame(sh, el, hand, hi, kn, an, ear, ear + [-20, 15]))
    return np.array(out)


def mirror(marks, width=W):
    """The same movement filmed from the person's other side."""
    out = marks[:, SWAP].copy()
    out[..., 0] = width - out[..., 0]
    return out


def noisy(marks, px=1.5, seed=1):
    out = marks.copy()
    out[..., :2] += np.random.default_rng(seed).normal(0, px, out[..., :2].shape)
    return out
