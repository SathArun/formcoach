"""Remember the numbers of every set on this computer and show how they change."""

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import imageio_ffmpeg
import numpy as np

from . import FormCoachError
from .exercises import EXERCISES
from .report import fixes
from .scoring import SCORING, grade, load_limits

# Differences smaller than this are within what the tracking can tell apart.
SAME = {"deg": 3, "cm": 1, "s": 0.1}
# The same for the average score of a set, in points. Measured on 12 real clips, each tracked again as a compressed copy
# and with its edges cut off: the average moved by 1.5 points at most.
SAME_SCORE = 2
WAIT = 10  # seconds for another formcoach to finish saving


def kilos(text):
    """A weight as typed, in kg. None if nothing was typed."""
    text = (text or "").lower().replace("kg", "").strip()
    if not text:
        return None
    try:
        weight = float(text.replace(",", "."))
    except ValueError:
        weight = -1
    if not 0 <= weight <= 500:
        raise FormCoachError("The weight must be a number of kilograms between 0 and 500, for example 12.5.")
    return weight


def home():
    return Path(os.environ.get("FORMCOACH_HOME") or Path.home() / ".formcoach")


def path():
    return home() / "history.json"


def write_json(target, data):
    """Replace the file in one step, so a crash cannot leave half of it."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fresh = target.with_suffix(".new")
    fresh.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    for left in range(20, -1, -1):
        try:
            fresh.replace(target)
            return
        except PermissionError:  # Windows, while another formcoach is reading it
            if not left:
                raise
            time.sleep(0.05)


@contextmanager
def alone(target):
    """Only one formcoach at a time may read a file, change it and write it back, or a set could get lost."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target.with_suffix(".lock"), "a+b") as key:  # the computer unlocks it if the program dies
        end = time.monotonic() + WAIT
        while not _lock(key):
            if time.monotonic() > end:
                raise FormCoachError(f"Another formcoach is using {target}. Try again in a moment.")
            time.sleep(0.05)
        yield


def _lock(key):
    try:
        if os.name == "nt":
            import msvcrt

            key.seek(0)
            msvcrt.locking(key.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(key, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def load():
    """Every saved set, oldest first."""
    if not path().exists():
        return []
    try:
        sets = json.loads(path().read_text(encoding="utf-8"))["sets"]
        return sorted(sets, key=lambda s: s["when"])
    except (ValueError, KeyError, TypeError) as e:
        raise FormCoachError(f"The progress file is damaged: {path()}. Rename it to start a new one.") from e


def recorded(video):
    """When the video was filmed: from the file itself if it says so, else its last change."""
    info = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", str(video)], check=False,
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace").stderr
    found = re.search(r"creation_time\s*:\s*(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)", info)
    if found and not found[1].startswith(("1904", "1970")):  # some apps write an empty date
        return dt.datetime.fromisoformat(found[1]).replace(tzinfo=dt.UTC).astimezone().replace(tzinfo=None)
    return dt.datetime.fromtimestamp(Path(video).stat().st_mtime).replace(microsecond=0)


def _fingerprints(video, person):
    """An id for each exercise. The same video always gives the same ones, even after renaming or moving it."""
    digest = hashlib.sha256()
    with open(video, "rb") as f:
        while block := f.read(1 << 20):
            digest.update(block)
    ids = {}
    for exercise in EXERCISES:
        one = digest.copy()
        one.update(f"{person}|{exercise}".encode())
        ids[exercise] = one.hexdigest()[:16]
    return ids


def scored_as(video, person):
    """The exercise this very video was last scored as for this person, or None."""
    known = {s["id"]: s["exercise"] for s in load() if s["person"] == person}
    if not known:
        return None
    ids = _fingerprints(video, person)
    return next((exercise for exercise, i in ids.items() if i in known), None)


def save(result, video, when, person, weight=None):
    """Remember this set. Without a weight, one saved earlier for the same video is kept."""
    values = {}
    for key in result.limits:
        known = [r.values[key] for r in result.reps if r.values[key] is not None]
        if known:
            values[key] = round(float(np.mean(known)), 3)
    this = _fingerprints(video, person)[result.exercise]
    with alone(path()):
        _put(this, values, result, video, when, person, weight)


def _put(this, values, result, video, when, person, weight):
    before = load()
    old = next((s for s in before if s["id"] == this), {})
    if weight is None:
        weight = old.get("weight")
    entry = {"id": this, "when": when.isoformat(timespec="seconds"),
             "person": person, "exercise": result.exercise, "video": Path(video).name, "reps": len(result.reps),
             "weight": weight, "score": round(result.average, 1), "scoring": SCORING,
             "values": values,
             "fixes": [{"advice": f.advice, "lost": round(f.lost / len(result.reps), 2)} for f in fixes(result)]}
    if old.get("dated") and old["when"] == entry["when"]:
        entry["dated"] = True
    sets = [s for s in before if s["id"] != this] + [entry]
    write_json(path(), {"version": 1, "sets": sets})


def _find(entry_id):
    sets = load()
    entry = next((s for s in sets if s["id"] == entry_id), None)
    if entry is None:
        raise FormCoachError("That set is no longer there.")
    return sets, entry


def delete(entry_id):
    """Forget one set. The video stays, so it can be scored again."""
    with alone(path()):
        sets, entry = _find(entry_id)
        sets.remove(entry)
        write_json(path(), {"version": 1, "sets": sets})


def correct(entry_id, day, weight):
    """Change the day and the weight of a set. The score belongs to the video, so it stays as it is."""
    with alone(path()):
        sets, entry = _find(entry_id)
        if entry["when"][:10] != day.isoformat():
            entry["when"] = day.isoformat() + entry["when"][10:]
            entry["dated"] = True  # given by hand: scoring the video again must not undo it
        entry["weight"] = weight
        write_json(path(), {"version": 1, "sets": sets})


def corrected(video, person, exercise):
    """When this set was done according to the person, if they ever corrected it."""
    mine = [s for s in load() if s.get("dated") and s["person"] == person and s["exercise"] == exercise]
    if not mine:
        return None
    this = _fingerprints(video, person)[exercise]
    return next((dt.datetime.fromisoformat(s["when"]) for s in mine if s["id"] == this), None)


def is_older(entry):
    """Scored with hard cutoffs, before version 0.3, so the score cannot be compared with newer ones."""
    return entry.get("scoring", 1) != SCORING


def score_word(before, now):
    gain = round(now) - round(before)
    return "about the same" if abs(gain) <= SAME_SCORE else "better" if gain > 0 else "worse"


def previous(person, exercise, when):
    """The last set of this exercise before `when` that was scored the same way, or None."""
    older = [s for s in load() if s["person"] == person and s["exercise"] == exercise
             and not is_older(s) and s["when"] < when.isoformat(timespec="seconds")]
    return older[-1] if older else None


def with_weight(weight):
    return "" if weight is None else f" with {weight:g} kg"


def heavier(first, last):
    """How the weight changed, or "" if it did not or is not known for both sets."""
    a, b = first.get("weight"), last.get("weight")
    return "" if a is None or b is None or a == b else f"{a:g} kg to {b:g} kg"


def report(person, exercise=None, limits=None):
    limits = limits or load_limits()
    sets = [s for s in load() if s["person"] == person and exercise in (None, s["exercise"])]
    if not sets:
        what = f" {EXERCISES[exercise].title.lower()}" if exercise else ""
        raise FormCoachError(f"No sets saved yet for '{person}'. Score a{what or ' workout'} video first.")
    blocks = []
    for name in dict.fromkeys(s["exercise"] for s in sets):
        mine = [s for s in sets if s["exercise"] == name]
        wide = 9 if any(s.get("weight") is not None for s in mine) else 0
        kg = lambda s: "-" if s.get("weight") is None else f"{s['weight']:g} kg"
        lines = [f"{EXERCISES[name].title}: {len(mine)} set{'s' if len(mine) > 1 else ''}", "",
                 f"{'Date':<12}{'Score':<8}{'Reps':<6}{'Weight'[:wide]:<{wide}}Video"]
        shown = lambda s: f"{s['score']:.0f}{'*' if is_older(s) else ''}"
        lines += [f"{s['when'][:10]:<12}{shown(s):<8}{s['reps']:<6}{kg(s)[:wide]:<{wide}}{s['video']}" for s in mine]
        if any(map(is_older, mine)):
            lines += ["* From an older scoring method: do not compare this score with the others. Score the video "
                      "again to update it."]
        fair = [s for s in mine if not is_older(s)]
        if len(fair) > 1:
            a, b = fair[0]["score"], fair[-1]["score"]
            lines += ["", f"Score from the first set to the latest: {a:.0f} to {b:.0f}, {score_word(a, b)}."]
        if heavier(mine[0], mine[-1]):
            lines += ["", f"Weight from the first set to the latest: {heavier(mine[0], mine[-1])}."]
        lines += ["", *(_changes(mine[0], mine[-1], limits[name]) if len(mine) > 1
                        else ["Score another set to see what changed."])]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def changes(first, last, limits):
    """(limit, first average, latest average, word) for every check that was off in either set."""
    out = []
    for key, limit in limits.items():
        a, b = first["values"].get(key), last["values"].get(key)
        if a is None or b is None or not (grade(a, limit) or grade(b, limit)):
            continue
        gain = (b - a) * (1 if limit.bigger_is_better else -1)
        word = "about the same" if abs(gain) < SAME[limit.unit] else "better" if gain > 0 else "worse"
        out.append((limit, a, b, word))
    return out


def _changes(first, last, limits):
    out = [f"  {limit.name:<26}{limit.show(a):>8} -> {limit.show(b):<9}{word} (aim {limit.aim})"
           for limit, a, b, word in changes(first, last, limits)]
    if not out:
        return ["Every check was good on average in both the first and the latest set."]
    return ["From the first set to the latest, on average:", *out]
