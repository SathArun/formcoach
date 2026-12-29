"""Measure every check for every rep and turn it into points."""

import tomllib
from dataclasses import dataclass, replace
from importlib.resources import files
from pathlib import Path

import numpy as np
from scipy.signal import savgol_filter

from . import FormCoachError
from .exercises import both_elbows, over_hands
from .pose import ANKLE, EAR, ELBOW, HEEL, HIP, KNEE, SHOULDER, TOE, WRIST, angle, incline

MOST = 8  # points a check can cost
SCORING = 2  # raise this when scores stop being comparable with older ones
GRADES = {0: "good", 1: "slightly off", 2: "bad", None: "not scored"}


@dataclass(frozen=True)
class Limit:
    name: str
    unit: str
    good: float
    bad: float
    cue: str

    @property
    def bigger_is_better(self):
        return self.good > self.bad

    def show(self, value):
        value = round(float(value), {"deg": 0, "s": 2}.get(self.unit, 1)) + 0.0  # never "-0"
        return {"deg": f"{value:.0f}°", "s": f"{value:.2f} s"}.get(self.unit, f"{value:.1f} {self.unit}")

    @property
    def aim(self):
        unit = "°" if self.unit == "deg" else f" {self.unit}"
        return f"{'≥' if self.bigger_is_better else '≤'} {self.good:g}{unit}"

    def advice(self, value):
        unit = "°" if self.unit == "deg" else f" {self.unit}"
        return self.cue.format(v=self.show(value), good=f"{self.good:g}{unit}")

    def rounded(self, value):
        """Grade the number people see, so the picture and the score never disagree."""
        return round(float(value), 2 if self.unit == "s" else 1)


def load_limits(path=None):
    """The built-in limits, with any values from the user's own file on top."""
    base = tomllib.loads(files("formcoach").joinpath("limits.toml").read_text(encoding="utf-8"))
    limits = {ex: {key: Limit(**v) for key, v in checks.items()} for ex, checks in base.items()}
    if path is None:
        return limits
    try:
        own = tomllib.loads(Path(path).read_text(encoding="utf-8-sig"))
    except OSError as e:
        raise FormCoachError(f"Limits file could not be read: {path}") from e
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        raise FormCoachError(f"Limits file {path} is not valid TOML: {e}") from e
    for ex, checks in own.items():
        if ex not in limits or not isinstance(checks, dict):
            raise FormCoachError(f"Limits file: unknown exercise [{ex}]. Use one of: {', '.join(limits)}.")
        for key, values in checks.items():
            if key not in limits[ex] or not isinstance(values, dict):
                raise FormCoachError(f"Limits file: [{ex}] has no check '{key}'. Use: {', '.join(limits[ex])}.")
            unknown = set(values) - {"name", "unit", "good", "bad", "cue"}
            if unknown:
                raise FormCoachError(f"Limits file: [{ex}] {key} has unknown setting {', '.join(sorted(unknown))}.")
            new = replace(limits[ex][key], **values)
            if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (new.good, new.bad)):
                raise FormCoachError(f"Limits file: [{ex}] {key} needs numbers for good and bad.")
            if new.good == new.bad:
                raise FormCoachError(f"Limits file: [{ex}] {key} needs different values for good and bad.")
            if new.bigger_is_better != limits[ex][key].bigger_is_better:
                raise FormCoachError(f"Limits file: [{ex}] {key} has good and bad the wrong way round.")
            limits[ex][key] = new
    return limits


def grade(value, limit):
    """0 = good, 1 = slightly off, 2 = bad, None = not measured."""
    if value is None or np.isnan(value):
        return None
    value, sign = limit.rounded(value), 1 if limit.bigger_is_better else -1
    if (value - limit.good) * sign >= 0:
        return 0
    return 2 if (value - limit.bad) * sign < 0 else 1


def points(value, limit):
    """What a check costs: nothing up to the good limit, then evenly more, up to MOST at the bad limit."""
    if value is None or np.isnan(value):
        return 0.0
    return MOST * float(np.clip((limit.good - limit.rounded(value)) / (limit.good - limit.bad), 0, 1))


def score(values, limits):
    """The score out of 100 for these measurements, as a whole number."""
    return round(100 - sum(points(value, limits[key]) for key, value in values.items()))


def score_reps(body, exercise, reps, cm_per_px, limits, bench=None):
    measure = {"curl": _curl, "row": _row, "rdl": _rdl, "triceps": _triceps, "curl-front": _curl_front,
               "pushup": lambda rec, rep, *a: _pushup(rec, rep, *a, rep is reps[0]),
               "press-angle": _press_angle, "press": lambda *a: _press(*a, bench),
               "press-standing": _press_standing, "pullup": lambda *a: _pullup(*a, reps[0]),
               "squat-goblet": _squat_goblet, "row-incline": _row_incline, "press-incline": _press_incline}[exercise]
    for rep in reps:
        measure(_Rec(rep, body, cm_per_px), rep, body, cm_per_px)
        rep.grades = {key: grade(rep.values.get(key), limit) for key, limit in limits.items()}
        rep.score = score({key: rep.values.get(key) for key in limits}, limits)


class _Rec:
    """Writes measurements into a rep, with the frame at which each becomes known."""

    def __init__(self, rep, body, cm):
        self.rep, self.body = rep, body
        self.during = slice(rep.start, rep.end + 1)

    def at(self, key, value, frame):
        """A value decided at one moment."""
        self.rep.values[key] = None if value is None or np.isnan(value) else float(value)
        self.rep.ready[key] = int(frame)

    def worst(self, key, series, biggest=True, skip=0):
        """A value that can only get worse during the rep. It is unknown for the first `skip` frames."""
        series = np.asarray(series, float)[skip:]
        if len(series) >= 5 and not np.isnan(series).any():
            series = savgol_filter(series, 5, 1)
        run = (np.fmax if biggest else np.fmin).accumulate(series)
        run = np.maximum(0, run)  # smoothing can dip just below zero
        self.rep.live[key] = np.r_[np.full(skip, np.nan), run]
        self.at(key, run[-1], self.rep.end)

    def drift(self, key, series):
        """Rise since the start of the rep, 0 if it only drops. Unknown if the start is not in the video."""
        if self.rep.cut_start:
            self.at(key, None, self.rep.end)
        else:
            self.worst(key, np.maximum(0, series[self.during] - series[self.rep.start]))

    def moved(self, key, *angles):
        """Largest change of any of these angles since the start of the rep."""
        if self.rep.cut_start:
            self.at(key, None, self.rep.end)
            return
        change = [np.abs((a[self.during] - a[self.rep.start] + 180) % 360 - 180) for a in angles]
        self.worst(key, np.max(change, axis=0))

    def straightest(self, key, series):
        """Largest elbow angle in the rest after the rep."""
        rep = self.rep
        rest = series[rep.end : rep.after + 1]
        if rep.cut_end or np.isnan(rest).all():
            self.at(key, None, rep.end)
        else:
            self.at(key, np.nanmax(rest), rep.end + int(np.nanargmax(rest)))


def _curl(rec, rep, body, cm):
    a = body.angles
    rec.straightest("bottom", a["elbow"])
    rec.at("top", np.nanmin(a["elbow"][rec.during]), rep.turn_out)
    rec.moved("pinned", a["upper_arm"])
    rec.moved("swing", a["torso"])
    rec.drift("shoulder", -body.points[:, SHOULDER, 1] * cm)
    rec.at("squeeze", rep.phases["squeeze"], rep.turn_out)
    rec.at("lowering", rep.phases["lowering"], rep.end)


def _row(rec, rep, body, cm):
    a, p = body.angles, body.points
    rec.straightest("bottom", a["elbow"])
    rec.at("top", np.nanmin(a["elbow"][rec.during]), rep.turn_out)
    pause = slice(rep.turn_in, rep.turn_out + 1)
    rec.at("hip", max(0, np.nanmin((body.hand[:, 1] - p[:, HIP, 1])[pause]) * cm), rep.turn_out)
    if rep.cut_start:
        rec.at("torso", None, rep.end)
        rec.at("hips", None, rep.end)
    else:
        rec.worst("torso", np.maximum(0, a["torso_mid"][rec.during] - a["torso_mid"][rep.start]))
        rec.worst("hips", np.linalg.norm(p[rec.during, HIP] - p[rep.start, HIP], axis=1) * cm)
    rec.at("squeeze", rep.phases["squeeze"], rep.turn_out)
    rec.at("lowering", rep.phases["lowering"], rep.end)


def _settling(rep, body):
    """Frames at the start of the first push-up before the hips come into line.

    Only the first half of the lowering can count as settling, and later reps never do.
    """
    straight = body.angles["body"][rep.start : (rep.start + rep.turn_in) // 2 + 1]
    return 0 if np.isnan(straight).all() else int(np.nanargmax(straight))


def _pushup(rec, rep, body, cm, first):
    a, p = body.angles, body.points[rec.during]
    rec.at("depth", np.nanmin(a["elbow"][rec.during]), rep.turn_out)
    rec.straightest("lockout", a["elbow"])
    skip = _settling(rep, body) if first else 0
    rec.worst("body", a["body"][rec.during], biggest=False, skip=skip)
    line, hip = p[:, ANKLE] - p[:, SHOULDER], p[:, HIP] - p[:, SHOULDER]
    off = np.abs(line[:, 0] * hip[:, 1] - line[:, 1] * hip[:, 0]) / np.linalg.norm(line, axis=1)
    rec.worst("hips", off * cm, skip=skip)
    rec.worst("head", a["head"][rec.during], biggest=False)
    rec.at("lowering", rep.phases["lowering"], rep.turn_in)


def _rdl(rec, rep, body, cm):
    a, p = body.angles, body.points
    rec.at("hinge", np.nanmax(-a["torso"][rec.during]), rep.turn_out)
    rec.worst("knee", a["knee"][rec.during], biggest=False)
    foot = np.nanmedian((p[rec.during, HEEL, 0] + p[rec.during, TOE, 0]) / 2)
    rec.worst("midfoot", np.abs(body.hand[rec.during, 0] - foot) * cm)
    rec.worst("head", a["head"][rec.during], biggest=False)
    rec.straightest("lockout", a["hip"])
    rec.at("lean", None if rep.cut_end else max(0, np.nanmax(a["torso"][rep.end : rep.after + 1])), rep.after)
    rec.at("lowering", rep.phases["lowering"], rep.turn_in)


def _press(rec, rep, body, cm, bench):
    a, p = body.angles, body.points
    top = slice(rep.end, rep.after + 1)
    rec.straightest("lockout", a["elbow"])
    rec.at("depth", max(0, np.nanmin((p[:, EAR, 1] - p[:, WRIST, 1])[rec.during]) * cm), rep.turn_out)
    stack = np.abs(np.nanmedian((p[:, WRIST, 0] - p[:, SHOULDER, 0])[top])) * cm
    rec.at("stack", None if rep.cut_end else stack, min(rep.end + 1, rep.after))
    if bench is None:
        rec.at("pad", None, rep.end)
    else:
        rec.worst("pad", np.maximum(0, a["torso"][rec.during] - bench))
    rec.at("lowering", rep.phases["lowering"], rep.turn_in)


def _press_angle(rec, rep, body, cm):
    p = body.points
    far = angle(p[:, SHOULDER + 1], p[:, ELBOW + 1], p[:, WRIST + 1])
    rec.straightest("lockout", (body.angles["elbow"] + far) / 2)
    above = ((p[:, EAR, 1] - p[:, WRIST, 1]) + (p[:, EAR + 1, 1] - p[:, WRIST + 1, 1])) / 2 * cm
    rec.at("depth", max(0, np.nanmin(above[rec.during])), rep.turn_out)
    tilt = np.maximum(np.abs(incline(p[:, ELBOW], p[:, WRIST])), np.abs(incline(p[:, ELBOW + 1], p[:, WRIST + 1])))
    rec.at("forearm", np.nanmedian(tilt[rep.turn_in : rep.turn_out + 1]), rep.turn_out)
    rec.moved("torso", body.angles["torso_mid"])
    rec.at("lowering", rep.phases["lowering"], rep.turn_in)


def _press_standing(rec, rep, body, cm):
    p, top = body.points, slice(rep.turn_in, rep.turn_out + 1)
    rec.at("lockout", np.nanmax(body.angles["elbow"][rec.during]), rep.turn_out)
    foot = np.nanmedian((p[rec.during, HEEL, 0] + p[rec.during, TOE, 0]) / 2)
    rec.at("midfoot", np.abs(np.nanmedian(body.hand[top, 0]) - foot) * cm, rep.turn_out)
    rec.at("stack", np.abs(np.nanmedian((p[:, WRIST, 0] - p[:, SHOULDER, 0])[top])) * cm, rep.turn_out)
    rec.worst("lean", np.maximum(0, body.angles["torso"][rec.during]))
    rec.at("lowering", rep.phases["lowering"], rep.end)


def _pullup(rec, rep, body, cm, first):
    p, elbows = body.points, both_elbows(body)
    top = lambda r: np.nanmedian(over_hands(body)[r.turn_in : r.turn_out + 1]) * cm
    middle = lambda j: (p[rec.during, j, 0] + p[rec.during, j + 1, 0]) / 2
    rec.straightest("hang", elbows)
    rec.at("top", np.nanmin(elbows[rec.during]), rep.turn_out)
    rec.at("height", max(0, top(first) - top(rep)), rep.turn_out)
    if rep.cut_start:
        rec.at("swing", None, rep.end)
    else:
        aside = middle(HIP) - middle(WRIST)  # relative to the bar, so a moving phone does not matter
        rec.worst("swing", np.abs(aside - aside[0]) * cm)
    rec.at("squeeze", rep.phases["squeeze"], rep.turn_out)
    rec.at("lowering", rep.phases["lowering"], rep.end)


def _triceps(rec, rep, body, cm):
    a = body.angles
    rec.at("stretch", np.nanmin(a["elbow"][rec.during]), rep.turn_out)
    rec.straightest("lockout", a["elbow"])
    # Measured as a direction: the angle at the shoulder folds back at 180 when the arm is overhead.
    rec.moved("upper_arm", incline(body.points[:, SHOULDER], body.points[:, ELBOW]) - a["torso"])
    rec.moved("torso", a["torso"])
    rec.at("squeeze", rep.phases["squeeze"], min(rep.after, rep.end + int(0.3 * body.fps)))
    rec.at("lowering", rep.phases["lowering"], rep.turn_in)


def _squat_goblet(rec, rep, body, cm):
    a, p = body.angles, body.points
    thigh = 90 - np.abs(incline(p[:, KNEE], p[:, HIP]))  # above level; negative when the hip is below the knee
    thigh = np.where(p[:, HIP, 1] > p[:, KNEE, 1], -np.abs(thigh), thigh)
    rec.at("depth", max(0, np.nanmin(thigh[rec.during])), rep.turn_out)
    rec.worst("chest", np.maximum(0, -a["torso"][rec.during]))
    # Lifted heels are up at the bottom. A single picture can be 2 cm off, so compare middle values.
    heel, few = -p[:, HEEL, 1] * cm, max(1, round(0.15 * body.fps))
    low = np.nanmedian(heel[max(0, rep.turn_in - few) : rep.turn_out + few + 1])
    rec.at("heels", max(0, low - np.nanmedian(heel[max(0, rep.start - few) : rep.start + few + 1])), rep.turn_out)
    foot = np.nanmedian((p[rec.during, HEEL, 0] + p[rec.during, TOE, 0]) / 2)
    rec.worst("midfoot", np.abs(body.hand[rec.during, 0] - foot) * cm)
    rec.straightest("lockout", a["knee"])
    rec.at("lowering", rep.phases["lowering"], rep.turn_in)


def _row_incline(rec, rep, body, cm):
    a, p = body.angles, body.points
    rec.straightest("bottom", a["elbow"])
    rec.at("top", np.nanmin(a["elbow"][rec.during]), rep.turn_out)
    # How far the elbow comes up past the line from shoulder to hip, at right angles to it.
    back, arm = p[:, HIP] - p[:, SHOULDER], p[:, ELBOW] - p[:, SHOULDER]
    past = (back[:, 1] * arm[:, 0] - back[:, 0] * arm[:, 1]) / np.linalg.norm(back, axis=1)
    rec.at("elbow", max(0, np.nanmax(past[rec.during]) * cm), rep.turn_out)
    if rep.cut_end:  # the weights were dropped and the person got up
        rec.at("chest", None, rep.end)
    else:
        rec.moved("chest", a["torso_mid"])
    rec.at("squeeze", rep.phases["squeeze"], rep.turn_out)
    rec.at("lowering", rep.phases["lowering"], rep.end)


def _press_incline(rec, rep, body, cm):
    a, p = body.angles, body.points
    turn = slice(rep.turn_in, rep.turn_out + 1)
    rec.straightest("lockout", a["elbow"])
    # A weight in front of the wrist makes the forearm look far too short. Then the hand's place is a guess.
    fore = np.linalg.norm(p[:, WRIST] - p[:, ELBOW], axis=1)
    hidden = np.nanmedian(fore[turn]) < 0.6 * np.nanmedian(fore[rec.during])
    low = max(0, np.nanmin((p[:, SHOULDER, 1] - p[:, WRIST, 1])[rec.during]) * cm)
    rec.at("depth", None if hidden else low, rep.turn_out)
    stack = np.abs(np.nanmedian((p[:, WRIST, 0] - p[:, SHOULDER, 0])[rep.end : rep.after + 1])) * cm
    rec.at("stack", None if rep.cut_end else stack, min(rep.end + 1, rep.after))
    tilt = np.nanmedian(np.abs(incline(p[:, ELBOW], p[:, WRIST]))[turn])
    rec.at("forearm", None if hidden else tilt, rep.turn_out)
    rec.drift("hips", -p[:, HIP, 1] * cm)
    rec.moved("pad", a["torso_mid"])
    rec.at("lowering", rep.phases["lowering"], rep.turn_in)


def _curl_front(rec, rep, body, cm):
    p = body.points
    short = ((p[:, WRIST, 1] - p[:, SHOULDER, 1]) + (p[:, WRIST + 1, 1] - p[:, SHOULDER + 1, 1])) / 2 * cm
    rec.at("reach", max(0, np.nanmin(short[rec.during])), rep.turn_out)
    rec.moved("flare", incline(p[:, SHOULDER], p[:, ELBOW]), incline(p[:, SHOULDER + 1], p[:, ELBOW + 1]))
    rec.worst("level", np.abs(p[rec.during, WRIST, 1] - p[rec.during, WRIST + 1, 1]) * cm)
    rec.moved("lean", body.angles["torso_mid"])
    rec.drift("shoulder", -(p[:, SHOULDER, 1] + p[:, SHOULDER + 1, 1]) / 2 * cm)
    rec.at("squeeze", rep.phases["squeeze"], rep.turn_out)
    rec.at("lowering", rep.phases["lowering"], rep.end)
