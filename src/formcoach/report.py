"""Plain-language results."""

from dataclasses import dataclass

import numpy as np

from .exercises import EXERCISES
from .fade import drop
from .scoring import GRADES, points


@dataclass
class Fix:
    key: str
    name: str
    lost: float  # points over the whole set
    reps_off: int
    average: float
    advice: str


def fixes(result, most=3):
    """The checks that cost the most points, worst first."""
    out = []
    for key, limit in result.limits.items():
        lost = sum(points(r.values[key], limit) for r in result.reps)
        if not lost:
            continue
        # Average only the reps that were off, so the advice never quotes a good number.
        off = [r.values[key] for r in result.reps if r.grades[key]]
        out.append(Fix(key, limit.name, lost, len(off), float(np.mean(off)), limit.advice(np.mean(off))))
    return sorted(out, key=lambda f: -f.lost)[:most]


def as_text(result):
    sec = lambda v: "-" if v is None else f"{v:.2f} s"
    pause = "Top hold" if EXERCISES[result.exercise].lowers_first else "Squeeze"
    lines = [f"{EXERCISES[result.exercise].title}: {len(result.reps)} reps, average {result.average:.0f}/100", "",
             f"{'Rep':<5}{'Score':<8}{'Lift':<10}{pause:<10}{'Lowering':<10}"]
    for i, r in enumerate(result.reps, 1):
        t = r.phases
        lines.append(f"{i:<5}{str(r.score) + ('*' if r.partial else ''):<8}"
                     f"{sec(t['lift']):<10}{sec(t['squeeze']):<10}{sec(t['lowering']):<10}")
    if any(r.partial for r in result.reps):
        lines.append("* Part of this rep is not in the set, so it was not scored.")
    todo = fixes(result)
    lines.append("")
    if todo:
        count = lambda f: f"({f.reps_off} of {len(result.reps)} reps)"
        lines.append(f"Fix this first: {todo[0].advice} {count(todo[0])}")
        lines += [f"Then: {f.advice} {count(f)}" for f in todo[1:]]
    else:
        lines.append("Every check was good. Nothing to fix in this set.")
    fall = drop(result)
    if fall:
        limit = result.limits[fall.key]
        lines.append(f"From rep {fall.rep} your form drops: {fall.points:.0f} points lower on average than before. "
                     f"Mostly {limit.name}: {limit.show(fall.before)} before, {limit.show(fall.after)} after.")
    lines += ["", f"Scale: {result.cm_per_px:.3f} cm per pixel, from {result.scale_source}. "
                  "Centimeters and m/s are approximate; angles and times do not depend on it much."]
    lines += [f"Note: {w}" for w in result.warnings]
    lines.append("This is not medical advice. If something hurts, stop and see a professional.")
    return "\n".join(lines)


def as_dict(result):
    fall = drop(result)
    fps = result.body.fps
    reps = []
    for r in result.reps:
        checks = {}
        for key, limit in result.limits.items():
            value = r.values[key]
            checks[key] = {"value": None if value is None else limit.rounded(value), "unit": limit.unit,
                           "good": limit.good, "bad": limit.bad, "grade": GRADES[r.grades[key]],
                           "points_lost": round(points(value, limit), 1)}
        reps.append({"score": r.score, "partial": r.partial, "start_s": round(r.start / fps, 2),
                     "end_s": round(r.end / fps, 2), "seconds": r.phases, "checks": checks})
    return {"exercise": result.exercise, "average": round(result.average, 1), "reps": reps,
            "fixes": [f.advice for f in fixes(result)], "warnings": result.warnings,
            "drop": fall and {"from_rep": fall.rep, "points": round(fall.points, 1), "check": fall.key,
                              "before": round(fall.before, 2), "after": round(fall.after, 2)},
            "cm_per_px": round(float(result.cm_per_px), 4), "scale_source": result.scale_source,
            "near_side": result.body.near}
