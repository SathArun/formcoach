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


def two_link(sh, wr, side):
    """Elbow between a shoulder and a wrist. side = -1 puts it to the left, 1 to the right."""
    line = wr - sh
    reach = np.linalg.norm(line)
    a = np.degrees(np.arccos(np.clip((UPPER**2 + reach**2 - FORE**2) / (2 * UPPER * reach), -1, 1)))
    return sh + d(np.degrees(np.arctan2(line[0], -line[1])) - side * -a) * UPPER


def rdl(reps=5, lower=1.8, pause=0.2, lift=1.0, rest=0.5, hinge=70, knee=165, away=0, fps=30, **kw):
    """Hip hinge facing left. `away` = cm the weights are held in front of the middle of the foot."""
    out = []
    for p in profile(reps, lower, pause, lift, rest, fps, **kw):
        an = np.array([420.0, 1150.0])
        kn = an + d(0) * SHIN
        hi = kn + d((180 - knee) * p) * THIGH
        sh = hi + d(-hinge * p) * TORSO
        foot = an[0] - 13
        arm = UPPER + FORE - 1
        x = np.clip(foot - away / CM_PER_PX - sh[0], -0.8 * arm, 0.8 * arm)
        wr = sh + [x, np.sqrt(arm**2 - x**2)]
        ear = sh + d(-hinge * p) * 0.12 * PX
        out.append(frame(sh, sh + (wr - sh) * UPPER / arm, wr, hi, kn, an, ear, ear + [-25, 5]))
    return np.array(out)


def _seat(lean):
    hi = np.array([420.0, 850.0])
    kn = hi + d(-80) * THIGH
    return hi, kn, kn + d(180) * SHIN, hi + d(lean) * TORSO


def press(reps=5, lower=1.3, pause=0.2, lift=1.0, rest=0.8, bench=15, arch=0, low=0.25, high=0.995, fps=30, **kw):
    """Seated dumbbell press, facing left, leaning back on a bench."""
    out = []
    for p in profile(reps, lower, pause, lift, rest, fps, **kw):
        hi, kn, an, sh = _seat(bench + arch)
        wr = sh + [0, -(high + (low - high) * p) * (UPPER + FORE)]
        ear = sh + d(bench) * 60
        out.append(frame(sh, two_link(sh, wr, -1), wr, hi, kn, an, ear, ear + [-25, 5]))
    return np.array(out)


def triceps(reps=5, lower=1.8, pause=0.2, lift=0.8, rest=0.5, bottom=75, top=175, drift=0, fps=30, **kw):
    """Seated overhead extension, facing left: the weight goes down behind the head."""
    out = []
    for p in profile(reps, lower, pause, lift, rest, fps, **kw):
        hi, kn, an, sh = _seat(10)
        up = -drift * p
        el = sh + d(up) * UPPER
        wr = el + d(up + 180 - (top + (bottom - top) * p)) * FORE
        ear = sh + d(0) * 60
        out.append(frame(sh, el, wr, hi, kn, an, ear, ear + [-25, 5]))
    return np.array(out)


def curl_front(reps=5, lift=0.8, pause=0.4, lower=1.7, rest=0.5, flare=0, tilt=0, lean=0, fps=30, **kw):
    """Curl facing the camera. The forearm swings toward the camera, so it looks shorter halfway."""
    out = []
    for p in profile(reps, lift, pause, lower, rest, fps, **kw):
        marks = np.zeros((33, 4))
        marks[:, 3] = 0.95
        floor, middle = 1150.0, 360.0
        hips, chest = np.array([middle, floor - THIGH - SHIN]), None
        chest = hips + d(lean * p) * TORSO
        marks[:11, :2] = chest + [0, -0.11 * PX]
        marks[7:9, 1] = floor + 0.036 * PX - 0.90 * PX
        for k, side in ((0, 1), (1, -1)):  # the person's left is on the right of the picture
            sh, hi = chest + [side * 80, 0], hips + [side * 45, 0]
            el = sh + d(180 - side * (4 + flare * p)) * UPPER * (1 - 0.2 * p)  # elbows come forward a little
            wr = el + [side * 14, np.cos(np.radians(165 * p)) * FORE - side * tilt / CM_PER_PX / 2 * p]
            for j, at in ((11, sh), (13, el), (15, wr), (17, wr), (19, wr), (21, wr), (23, hi),
                          (25, hi + [0, THIGH]), (27, hi + [0, THIGH + SHIN]),
                          (29, hi + [0, THIGH + SHIN + 0.036 * PX]),
                          (31, hi + [side * 12, THIGH + SHIN + 0.036 * PX])):
                marks[j + k, :2] = at
        out.append(marks)
    return np.array(out)


def press_angle(reps=5, lower=1.3, pause=0.2, lift=1.0, rest=0.8, bottom=115, tilt=0, sway=0, left_short=0, fps=30,
                **kw):
    """Seated press filmed from the front at an angle. `left_short` = degrees the left elbow stays bent at the top."""
    out = []
    for p in profile(reps, lower, pause, lift, rest, fps, **kw):
        marks = np.zeros((33, 4))
        marks[:, 3] = 0.95
        hips = np.array([420.0, 850.0])
        chest = hips + d(sway * p) * TORSO
        marks[:11, :2] = chest + [0, -60]
        for k, side in ((0, 1), (1, -1)):  # the person's left is on the right of the picture
            sh, hi = chest + [side * 60, 0], hips + [side * 35, 0]
            up = 3 + (bottom - 3) * p
            el = sh + [side * 0.9 * np.sin(np.radians(up)) * UPPER, -np.cos(np.radians(up)) * UPPER]
            wr = el + d(-side * (left_short * (1 - p) if k == 0 else 0) + side * tilt * p) * FORE
            kn = hi + d(-110) * THIGH * 0.7
            an = kn + d(180) * SHIN
            for j, at in ((11, sh), (13, el), (15, wr), (17, wr), (19, wr), (21, wr), (23, hi), (25, kn), (27, an),
                          (29, an + [4, 0.036 * PX]), (31, an + [-20, 0.036 * PX])):
                marks[j + k, :2] = at
        out.append(marks)
    return np.array(out)


def press_standing(reps=5, lift=1.0, pause=0.4, lower=1.4, rest=0.5, lean=0, ahead=0, high=0.995, fps=30, **kw):
    """Standing press facing left, starting with the bar at the shoulders. `ahead` = cm the bar ends up in front."""
    out = []
    for p in profile(reps, lift, pause, lower, rest, fps, **kw):
        an = np.array([400.0, 1200.0])
        kn = an + d(0) * SHIN
        hi = kn + d(0) * THIGH
        sh = hi + d(lean * p) * TORSO
        wr = sh + [-60 * (1 - p) - ahead / CM_PER_PX * p, -high * (UPPER + FORE) * p]
        ear = np.array([sh[0], an[1] + 0.036 * PX - 0.90 * PX])
        out.append(frame(sh, two_link(sh, wr, -1), wr, hi, kn, an, ear, ear + [-25, 5]))
    return np.array(out)


def reach_at(elbow):
    """Distance from shoulder to wrist in pixels at this elbow angle."""
    return np.sqrt(UPPER**2 + FORE**2 - 2 * UPPER * FORE * np.cos(np.radians(elbow)))


def pullup(reps=5, lift=0.9, pause=0.4, lower=1.8, rest=0.5, hang=170, top=55, sway=0, behind=False, fps=30, **kw):
    """Pull-up filmed from the front, or from `behind`. `sway` = cm the hips move sideways."""
    out = []
    for p in profile(reps, lift, pause, lower, rest, fps, **kw):
        marks = np.zeros((33, 4))
        marks[:, 3] = 0.95
        reach = reach_at(hang) + (reach_at(top) - reach_at(hang)) * p
        chest = np.array([360.0, 250 + np.sqrt(reach**2 - 40**2)])
        hips = chest + [sway / CM_PER_PX * p, TORSO]
        marks[:11, :2] = chest + [0, -0.11 * PX]
        for k in (0, 1):
            side = (1 if k == 0 else -1) * (-1 if behind else 1)  # from behind, left is on the left
            sh, hi = chest + [side * 80, 0], hips + [side * 45, 0]
            wr = np.array([360.0 + side * 120, 250.0])
            for j, at in ((11, sh), (13, two_link(sh, wr, side)), (15, wr), (17, wr), (19, wr), (21, wr), (23, hi),
                          (25, hi + [0, THIGH]), (27, hi + [0, THIGH + SHIN]),
                          (29, hi + [0, THIGH + SHIN + 0.036 * PX]),
                          (31, hi + [side * 12, THIGH + SHIN + 0.05 * PX])):
                marks[j + k, :2] = at
        out.append(marks)
    return np.array(out)


def squat_goblet(reps=5, lower=1.8, pause=0.2, lift=0.9, rest=0.5, thigh=92, lean=28, stand=0, heels=0, ahead=0,
                 fps=30, **kw):
    """Squat facing left with the weight at the chest. `thigh` = degrees from upright at the bottom (90 = level).

    `stand` = degrees the knees stay bent at the top, `heels` = cm they lift, `ahead` = cm the weight is pushed away.
    """
    out = []
    for p in profile(reps, lower, pause, lift, rest, fps, **kw):
        toe = np.array([370.0, 1150.0 + 0.036 * PX])
        an = np.array([400.0, 1150.0]) - [0, heels / CM_PER_PX * p]
        kn = an + d(-28 * p) * SHIN
        hi = kn + d(stand + (thigh - stand) * p) * THIGH
        sh = hi + d(-lean * p) * TORSO
        wr = sh + [-60 - ahead / CM_PER_PX * p, 45]
        ear = np.array([sh[0], sh[1] - (0.90 * PX - 0.036 * PX - SHIN - THIGH - TORSO)])
        marks = frame(sh, two_link(sh, wr, 1), wr, hi, kn, an, ear, ear + [-25, 5])
        marks[31:33, :2] = toe
        out.append(marks)
    return np.array(out)


def row_incline(reps=5, lift=0.7, pause=0.6, lower=1.8, rest=0.6, bottom=168, reach=1, rise=0, fps=30, **kw):
    """Row lying face down on a sloped bench, head to the left. `rise` = degrees the chest comes off the pad."""
    out = []
    for p in profile(reps, lift, pause, lower, rest, fps, **kw):
        hi = np.array([420.0, 750.0])
        kn = hi + d(130) * THIGH
        an = kn + d(130) * SHIN
        t = -62 + rise * p
        sh = hi + d(t) * TORSO
        up = 180 - 85 * p * reach
        el = sh + d(up) * UPPER
        wr = el + d(up + 180 - (bottom + (80 - bottom) * p * reach)) * FORE
        ear = sh + d(t) * 60
        out.append(frame(sh, el, wr, hi, kn, an, ear, ear + [-20, 15]))
    return np.array(out)


def press_incline(reps=5, lower=1.6, pause=0.2, lift=1.0, rest=0.8, bottom=125, short=0, ahead=0, tilt=0, arch=0,
                  bridge=0, fps=30, **kw):
    """Dumbbell press lying back on a sloped bench, facing left. The elbows also point sideways, so they look closer.

    `bottom` = degrees the upper arm goes down, `short` = degrees the elbow stays bent, `ahead` = cm off the shoulder,
    `bridge` = cm the hips lift.
    """
    out = []
    for p in profile(reps, lower, pause, lift, rest, fps, **kw):
        hi = np.array([330.0, 850.0 - bridge / CM_PER_PX * p])
        kn = hi + d(-75) * THIGH
        sh = hi + d(62 - arch * p) * TORSO
        up = bottom * p
        el = sh + [-0.3 * np.sin(np.radians(up)) * UPPER, -np.cos(np.radians(up)) * UPPER]
        wr = el + d(-short * (1 - p) - tilt * p) * FORE - [ahead / CM_PER_PX * (1 - p), 0]
        ear = sh + d(62) * 60
        out.append(frame(sh, el, wr, hi, kn, kn + d(180) * SHIN, ear, ear + [-10, -20]))
    return np.array(out)
