"""Measure every check for every rep and turn it into points."""

import tomllib
from dataclasses import dataclass, replace
from importlib.resources import files
from pathlib import Path

import numpy as np
from scipy.signal import savgol_filter

from . import FormCoachError
from .pose import ANKLE, HIP, SHOULDER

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


def score_reps(body, exercise, reps, cm_per_px, limits):
    measure = {"curl": _curl, "row": _row, "pushup": _pushup}[exercise]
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
        self.rep.live[key] = run
        self.at(key, run[-1], self.rep.end)

    def drift(self, key, series):
        """Change since the start of the rep. Unknown if the start is not in the video."""
        if self.rep.cut_start:
            self.at(key, None, self.rep.end)
        else:
            self.worst(key, series[self.during] - series[self.rep.start])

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
    start = rep.start
    for key, name in (("pinned", "upper_arm"), ("swing", "torso")):
        if rep.cut_start:
            rec.at(key, None, rep.end)
        else:
            rec.worst(key, np.abs(a[name][rec.during] - a[name][start]))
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
