"""The gym card: what to fix in the chosen exercises, as a picture or text to take along on a phone."""

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass

from PIL import Image, ImageDraw

from . import FormCoachError, history
from .chart import DARK, EDGE, LIGHT, SHARP, WIDTH
from .exercises import EXERCISES
from .overlay import font
from .scoring import load_limits, points

MOST = 2  # fixes for one exercise: more cannot be kept in mind during a set
BIG, SMALL = 38, 28
STEP = 64  # room at the left for the number of a fix
ROOM = WIDTH - 2 * EDGE - STEP
ALL_GOOD = "Nothing to fix. Keep it like this."
CARE = "Not medical advice. If something hurts, stop."


@dataclass
class ToDo:
    do: str  # "Lower slower"
    numbers: str  # "0.82 s down, aim for 1.5 s+"
    lost: float = 0  # points per rep


@dataclass
class Card:
    exercise: str
    day: dt.date
    score: float | None  # None if it was scored with the old method
    weight: float | None
    fixes: list

    @property
    def title(self):
        return EXERCISES[self.exercise].title

    @property
    def last(self):
        """The set this comes from, in a few words."""
        said = [_date(self.day)]
        if self.weight is not None:
            said.append(f"{self.weight:g} kg" if self.weight else "body weight")
        if self.score is not None:
            said.append(f"{self.score:.0f} points")
        return ", ".join(said)


def _date(day):
    return f"{day.day} {day:%b %Y}"


def split(advice, lost=0):
    do, _, numbers = advice.partition(", ")
    return ToDo(do, numbers, lost)


def _fixes(entry, limits):
    if "fixes" in entry:
        found = [split(f["advice"], f["lost"]) for f in entry["fixes"]]
    else:  # saved before 0.11: only the averages are known
        found = [split(limit.advice(entry["values"][key]), points(entry["values"][key], limit))
                 for key, limit in limits.items() if points(entry["values"].get(key), limit)]
    return sorted(found, key=lambda f: -f.lost)[:MOST]


def cards(person, exercises=None):
    """One card for the latest set of each exercise, the one done last first. `exercises` None means all."""
    latest, limits = {}, load_limits()
    for entry in history.load():  # oldest first, so later sets replace earlier ones
        if entry["person"] == person and (exercises is None or entry["exercise"] in exercises):
            latest[entry["exercise"]] = entry
    return [Card(e["exercise"], dt.date.fromisoformat(e["when"][:10]), None if history.is_older(e) else e["score"],
                 e.get("weight"), _fixes(e, limits[e["exercise"]]))
            for e in sorted(latest.values(), key=lambda e: e["when"], reverse=True)]


def shared(some):
    """The fix that the most of these cards have, as (what to do, on how many), or None if no two have the same."""
    seen, lost = defaultdict(int), defaultdict(float)
    for one in some:
        for fix in one.fixes:
            seen[fix.do] += 1
            lost[fix.do] += fix.lost
    best = max(seen, key=lambda do: (seen[do], lost[do]), default=None)
    return (best, seen[best]) if best and seen[best] > 1 else None


def _heading(person):
    return "Gym card" + ("" if person == "me" else f": {person}")


def _shared_line(some):
    both = shared(some)
    return f"In {both[1]} of {len(some)} exercises: {both[0]}" if both else ""


def as_text(some, person, today=None):
    """To paste into a message or a note."""
    out = [f"{_heading(person)}, {_date(today or dt.date.today())}"]
    if _shared_line(some):
        out += ["", _shared_line(some)]
    for one in some:
        out += ["", f"{one.title} (last: {one.last})"]
        out += [f"{n}. {f.do}, {f.numbers}" for n, f in enumerate(one.fixes, 1)] or [ALL_GOOD]
    return "\n".join([*out, "", CARE])


def picture(some, person, dark=False, today=None):
    """As wide as a phone screen, with text that can be read between two sets."""
    if not some:
        raise FormCoachError("Tick at least one exercise first.")
    ink, soft, grid, paper = DARK if dark else LIGHT
    accent = (74, 144, 234) if dark else (31, 111, 208)
    both = _shared_line(some)
    tall = [150 + 108 * max(1, len(one.fixes)) for one in some]
    page = Image.new("RGB", (WIDTH * SHARP, (150 + (110 if both else 0) + sum(tall) + 70) * SHARP), paper)
    pen = ImageDraw.Draw(page)

    def text(x, y, what, size, color=ink, bold=False, at="la"):
        pen.text((x * SHARP, y * SHARP), what, font=font(size * SHARP, bold), fill=color, anchor=at)

    text(EDGE, 44, _heading(person), 50, bold=True)
    text(WIDTH - EDGE, 60, _date(today or dt.date.today()), SMALL, soft, at="ra")
    y = 140
    if both:
        pen.rounded_rectangle([v * SHARP for v in (EDGE - 20, y, WIDTH - EDGE + 20, y + 84)], 18 * SHARP, fill=accent)
        text(WIDTH / 2, y + 42, both, 34, (255, 255, 255), bold=True, at="mm")
        y += 110
    for one, height in zip(some, tall):
        pen.line([EDGE * SHARP, y * SHARP, (WIDTH - EDGE) * SHARP, y * SHARP], fill=grid, width=2 * SHARP)
        text(EDGE, y + 24, one.title, 32, accent, bold=True)
        text(EDGE, y + 68, f"Last: {one.last}", 24, soft)
        for n, fix in enumerate(one.fixes):
            text(EDGE, y + 122 + 108 * n, f"{n + 1}", BIG, soft, bold=True)
            text(EDGE + STEP, y + 122 + 108 * n, fix.do, BIG, bold=True)
            text(EDGE + STEP, y + 170 + 108 * n, fix.numbers, SMALL)
        if not one.fixes:
            text(EDGE, y + 130, ALL_GOOD, SMALL)
        y += height
    text(EDGE, y + 20, f"{CARE} Made with formcoach.", 20, soft)
    return page.resize((page.width // SHARP, page.height // SHARP), Image.LANCZOS)
