"""Find the working set and split every rep into its phases."""

from dataclasses import dataclass, field

import numpy as np
from scipy.signal import find_peaks, savgol_filter

from . import FormCoachError
from .exercises import EXERCISES, bend, height_signal, in_position
from .pose import make_body, odd, runs

SLOW = 0.10  # m/s: below this the weight counts as stopped...
SLOW_SHARE = 0.25  # ...or below this share of the top speed, so slow, careful lifting is not cut short
SLOWEST = 0.04  # m/s: tracking jitter can look this fast
HOLD_CM = 1.0  # the squeeze lasts while the weight stays this close to its highest point
SEEN_BEND = 10  # degrees that must be visible on both sides of the turning point


@dataclass
class Rep:
    start: int
    turn_in: int  # first and last frame of the pause at the turning point
    turn: int
    turn_out: int
    end: int
    after: int  # where the next rep starts (or the set ends)
    cut_start: bool = False
    cut_end: bool = False
    phases: dict = field(default_factory=dict)  # seconds; None = not in the video
    values: dict = field(default_factory=dict)
    grades: dict = field(default_factory=dict)
    ready: dict = field(default_factory=dict)  # frame from which the final value is known
    live: dict = field(default_factory=dict)  # worst value so far, frame by frame
    score: int = 100

    @property
    def partial(self):
        return self.cut_start or self.cut_end


def pick_side(landmarks, fps, width, height, exercise):
    """Choose the side nearest the camera and turn the body to face left. Front views stay as they are."""
    move = EXERCISES[exercise]
    turned = lambda side, flip=False: make_body(landmarks, fps, width, height, side, flip)
    best = "left" if move.both_arms else max(("left", "right"), key=lambda s: _side_score(turned(s), exercise))
    body = turned(best)
    ok = in_position(body, exercise)
    if not ok.any():
        raise FormCoachError(
            f"I could not see anyone in a {move.title.lower()} position. Check --exercise, and film from {move.film} "
            "with your whole body in the frame.")
    back, forward = move.toward
    toward = np.nanmedian(body.points[ok, forward, 0] - body.points[ok, back, 0])
    return turned(best, bool(not move.both_arms and toward > 0))


def _side_score(body, exercise):
    return float((np.nan_to_num(body.seen) * in_position(body, exercise)).sum())


def find_turns(body, exercise, window=None):
    """Frames where each rep turns around, plus the limits of the set."""
    fps, move, angles = body.fps, EXERCISES[exercise], bend(body, exercise)
    ok = in_position(body, exercise)
    if window:
        ok[: window[0]] = False
        ok[window[1]:] = False
    for a, b in runs(~ok):  # bridge short tracking drop-outs
        if a > 0 and b < len(ok) and b - a <= 0.3 * fps and not np.isnan(angles[a:b]).any():
            ok[a:b] = True
    best = ([], 0, 0)
    for a, b in runs(ok):
        if b - a < 0.8 * fps:
            continue
        turns = _bends(angles[a:b], fps, a, move.least)
        for group in _split_far_apart(turns, fps):
            if len(group) > len(best[0]):
                best = (group, a, b)
    turns, a, b = best
    if not turns:
        raise FormCoachError(
            f"I found no full {move.title.lower()} reps. Check --exercise and that the working arm is on the "
            "camera side. If the set is there, point to it with --start and --end (seconds).")
    margin = int(3 * fps)
    return turns, max(a, turns[0] - margin), min(b, turns[-1] + margin)


def _bends(elbow, fps, offset, least):
    """Frames where the elbow (or hip) is bent the most, one per rep."""
    # Padding with a straight joint keeps a last rep whose second half is not in the video.
    padded = np.r_[np.nanmax(elbow), elbow, np.nanmax(elbow)]
    found, info = find_peaks(-padded, prominence=least, distance=max(1, int(0.5 * fps)))
    out = []
    for t, size in zip(found - 1, info["prominences"]):
        seen_both_ways = min(np.nanmax(elbow[: t + 1]), np.nanmax(elbow[t:])) - elbow[t] >= SEEN_BEND
        if seen_both_ways and size >= 0.5 * np.median(info["prominences"]):
            out.append(int(t) + offset)
    return out


def _drop_setup(turns, height):
    """Remove picking up or putting down the weight: a short movement, well apart from the set."""
    if len(turns) < 4:
        return turns
    gap = np.median(np.diff(turns))
    travel = np.median(height[turns]) - np.nanpercentile(height[turns[0] : turns[-1]], 5)
    short = lambda t: np.median(height[turns]) - height[t] > 0.2 * travel
    if short(turns[0]) and turns[1] - turns[0] > 1.5 * gap:
        turns = turns[1:]
    if short(turns[-1]) and turns[-1] - turns[-2] > 1.5 * gap:
        turns = turns[:-1]
    return turns


def _highest(height, t, near, a, b):
    """Climb from frame t to the top of this rep. The elbow can bend most well after the weight peaks."""
    while True:
        lo, hi = max(a, t - near), min(b, t + near + 1)
        best = lo + int(np.nanargmax(height[lo:hi]))
        if best == t or height[best] <= height[t]:
            return t
        t = best


def _stopped(speed, height, turns, a, b):
    """Frames where the weight stands still, judged separately for every lift and lowering."""
    moving = np.abs(np.nan_to_num(speed, nan=9))
    limit = np.full(len(speed), SLOW)
    ends = [a] + [p + int(np.nanargmin(height[p:q])) for p, q in zip(turns, turns[1:])] + [b]
    edges = sorted({*ends, *turns})
    for p, q in zip(edges, edges[1:]):
        if not np.isnan(speed[p:q]).all():
            limit[p:q] = np.clip(SLOW_SHARE * np.nanmax(np.abs(speed[p:q])), SLOWEST, SLOW)
    return moving < limit


def _split_far_apart(turns, fps):
    if len(turns) < 3:
        return [turns]
    gaps = np.diff(turns)
    limit = max(3 * np.median(gaps), 4 * fps)
    return [list(g) for g in np.split(np.array(turns), np.flatnonzero(gaps > limit) + 1)]


def split_reps(body, exercise, cm_per_px, window=None):
    """Return (reps, height in cm, speed in m/s, first frame, last frame) for the set."""
    fps = body.fps
    turns, a, b = find_turns(body, exercise, window)
    height = height_signal(body, exercise, cm_per_px)
    move = EXERCISES[exercise]
    lowers_first = move.lowers_first
    sign = -1 if lowers_first else 1  # +1: the turning point is the highest point
    near = int(0.35 * fps)
    snapped = [_highest(sign * height, t, near, a, b) for t in turns]
    turns = _drop_setup(sorted(set(snapped)), sign * height)

    # Range of motion: from each turning point to the far end between reps.
    if len(turns) > 1:
        ends = [np.nanmin(sign * height[p:q]) for p, q in zip(turns, turns[1:])]
        travel = float(np.median([sign * height[p] - e for p, e in zip(turns, ends)]))
    else:
        travel = float(sign * height[turns[0]] - np.nanpercentile(sign * height[a:b], 5))
    base = np.nanmin(height[a:b]) if lowers_first or len(turns) < 2 else np.median(ends)
    height = height - base

    speed = np.full(len(height), np.nan)
    pad = int(0.6 * fps)
    lo, hi = max(0, a - pad), min(len(height), b + pad)
    good = ~np.isnan(height[lo:hi])
    first, last = next((r for r in runs(good) if r[0] + lo <= turns[0] < r[1] + lo), (0, 0))
    lo, hi = lo + first, lo + last
    speed[lo:hi] = savgol_filter(height[lo:hi], odd(7 * fps / 30), 2, deriv=1, delta=1 / fps) / 100
    slow = _stopped(speed, sign * height, turns, a, b)
    # A quick turnaround may never look still in any one frame, but the direction changes.
    with np.errstate(invalid="ignore"):
        turned = np.r_[speed[:-1] * speed[1:] < 0, False]

    far = float(np.median(sign * height[turns])) - travel  # usual level at the far end

    def rest(frames):
        """First frame where the weight has stopped at the far end of the movement."""
        for k in frames:
            if (slow[k] or turned[k]) and -0.15 * travel < sign * height[k] - far < 0.25 * travel:
                return k
        return None

    def leaves(frames, otherwise):
        """Where the measured part of a cut-off rep stops: before the weight goes anywhere else."""
        return next((k for k in frames if sign * height[k] - far < 0.25 * travel), otherwise)

    reps = []
    for i, turn in enumerate(turns):
        before = turns[i - 1] if i else a
        beyond = turns[i + 1] if i + 1 < len(turns) else b
        turn_in = turn_out = turn
        still = (lambda k: slow[k]) if lowers_first else (lambda k, top=height[turn]: height[k] > top - HOLD_CM)
        while turn_in - 1 >= a and still(turn_in - 1):
            turn_in -= 1
        while turn_out + 1 < b and still(turn_out + 1):
            turn_out += 1
        start = rest(range(turn_in - 1, before - 1, -1))
        end = rest(range(turn_out + 1, beyond))
        cut_start, cut_end = start is None, end is None
        if cut_start:
            start = leaves(range(turn_in, before - 1, -1), before)
        if cut_end:
            end = leaves(range(turn_out, beyond), beyond - 1)
        reps.append(Rep(start, turn_in, turn, turn_out, end, 0, cut_start, cut_end))
    if move.overhead:  # getting the weight up or down is half a movement, not a rep
        reps = [rep for rep in reps if not rep.partial] or reps
    for i, rep in enumerate(reps):
        if i + 1 < len(reps):
            rep.after = max(rep.end, reps[i + 1].start)
        elif lowers_first:
            rep.after = next((k for k in range(rep.end, b - 1) if not slow[k]), b - 1)
        else:
            rep.after = min(b - 1, rep.end + int(0.6 * fps))
        sec = lambda frames: round(frames / fps, 2)
        first_half = None if rep.cut_start else sec(rep.turn_in - rep.start)
        second_half = None if rep.cut_end else sec(rep.end - rep.turn_out)
        pause = sec(rep.turn_out - rep.turn_in)
        if lowers_first:
            rep.phases = {"lift": second_half, "squeeze": None if rep.cut_end else sec(rep.after - rep.end),
                          "lowering": first_half, "bottom": pause}
        else:
            rep.phases = {"lift": first_half, "squeeze": pause, "lowering": second_half}
    return reps, height, speed, a, b
