"""Measure every check for every rep and turn it into points."""

import tomllib
from dataclasses import dataclass, replace
from importlib.resources import files
from pathlib import Path

import numpy as np
from scipy.signal import savgol_filter

from . import FormCoachError
from .pose import ANKLE, EAR, ELBOW, HEEL, HIP, SHOULDER, TOE, WRIST, incline

POINTS = {0: 0, 1: 4, 2: 8, None: 0}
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


def score_reps(body, exercise, reps, cm_per_px, limits, bench=None):
    measure = {"curl": _curl, "row": _row, "pushup": _pushup, "rdl": _rdl, "triceps": _triceps,
               "curl-front": _curl_front, "press": lambda *a: _press(*a, bench)}[exercise]
    for rep in reps:
        measure(_Rec(rep, body, cm_per_px), rep, body, cm_per_px)
        rep.grades = {key: grade(rep.values.get(key), limit) for key, limit in limits.items()}
        rep.score = 100 - sum(POINTS[g] for g in rep.grades.values())


class _Rec:
    """Writes measurements into a rep, with the frame at which each becomes known."""

    def __init__(self, rep, body, cm):
        self.rep, self.body = rep, body
        self.during = slice(rep.start, rep.end + 1)

    def at(self, key, value, frame):
        """A value decided at one moment."""
        self.rep.values[key] = None if value is None or np.isnan(value) else float(value)
        self.rep.ready[key] = int(frame)

    def worst(self, key, series, biggest=True):
        """A value that can only get worse during the rep."""
        series = np.asarray(series, float)
        if len(series) >= 5 and not np.isnan(series).any():
            series = savgol_filter(series, 5, 1)
        run = (np.fmax if biggest else np.fmin).accumulate(series)
        run = np.maximum(0, run)  # smoothing can dip just below zero
        self.rep.live[key] = run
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


def _pushup(rec, rep, body, cm):
    a, p = body.angles, body.points[rec.during]
    rec.at("depth", np.nanmin(a["elbow"][rec.during]), rep.turn_out)
    rec.straightest("lockout", a["elbow"])
    rec.worst("body", a["body"][rec.during], biggest=False)
    line, hip = p[:, ANKLE] - p[:, SHOULDER], p[:, HIP] - p[:, SHOULDER]
    off = np.abs(line[:, 0] * hip[:, 1] - line[:, 1] * hip[:, 0]) / np.linalg.norm(line, axis=1)
    rec.worst("hips", off * cm)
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


def _triceps(rec, rep, body, cm):
    a = body.angles
    rec.at("stretch", np.nanmin(a["elbow"][rec.during]), rep.turn_out)
    rec.straightest("lockout", a["elbow"])
    # Measured as a direction: the angle at the shoulder folds back at 180 when the arm is overhead.
    rec.moved("upper_arm", incline(body.points[:, SHOULDER], body.points[:, ELBOW]) - a["torso"])
    rec.moved("torso", a["torso"])
    rec.at("squeeze", rep.phases["squeeze"], min(rep.after, rep.end + int(0.3 * body.fps)))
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
