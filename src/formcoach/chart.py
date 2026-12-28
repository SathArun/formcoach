"""Progress as one picture to look at or share."""

import datetime as dt

from PIL import Image, ImageDraw

from . import FormCoachError, history
from .exercises import EXERCISES
from .overlay import font
from .scoring import load_limits, points

WIDTH = 1080  # as wide as a phone screen
SHARP = 2  # drawn larger and shrunk, for smooth lines
PANEL, TOP, BOTTOM, EDGE = 520, 130, 80, 56
BLUE = (37, 125, 224)
LIGHT = (25, 25, 25), (102, 102, 102), (228, 228, 228), (255, 255, 255)  # ink, soft ink, grid, paper
DARK = (240, 242, 245), (154, 163, 178), (50, 55, 65), (27, 30, 36)


def comparable(person, exercise=None):
    """Saved sets whose scores can be put on one line, oldest first."""
    return [s for s in history.load() if s["person"] == person and exercise in (None, s["exercise"])
            and not history.is_older(s)]


def _when(entry):
    return dt.datetime.fromisoformat(entry["when"])


def _day(entry):
    when = _when(entry)
    return f"{when.day} {when:%b %Y}"


def _floor(sets):
    """The score at the bottom of the chart: a round number with some room below the lowest score."""
    return max(0, min(60, int((min(s["score"] for s in sets) - 5) // 10 * 10)))


def spots(sets, box):
    """Where each set goes inside the box (left, top, right, bottom). Distances follow the calendar."""
    left, top, right, bottom = box
    begin, floor = _when(sets[0]), _floor(sets)
    whole = (_when(sets[-1]) - begin).total_seconds()
    along = lambda s: (_when(s) - begin).total_seconds() / whole if whole else 0.5
    return [(left + along(s) * (right - left), bottom - (s["score"] - floor) / (100 - floor) * (bottom - top))
            for s in sets]


def words(sets, exercise, limits=None):
    """The text of one panel."""
    mine = [s for s in sets if s["exercise"] == exercise]
    first, last = mine[0], mine[-1]
    out = {"title": EXERCISES[exercise].title, "score": f"{last['score']:.0f}", "delta": "", "note": ""}
    if len(mine) < 2:
        out["delta"], out["note"] = _day(last), "Score another set to see a trend."
        return out
    same = history.score_word(first["score"], last["score"]) == "about the same"
    gain = "About the same" if same else f"{round(last['score']) - round(first['score']):+d}"
    out["delta"] = f"{gain} since {_day(first)}"
    if history.heavier(first, last):
        out["delta"] += f", {history.heavier(first, last)}"
    changed = [c for c in history.changes(first, last, (limits or load_limits())[exercise]) if c[3] != "about the same"]
    changed.sort(key=lambda c: -abs(points(c[1], c[0]) - points(c[2], c[0])))  # what moved the score most comes first
    lines = [f"{limit.name}: {limit.show(a)} to {limit.show(b)}, {word}" for limit, a, b, word in changed[:2]]
    out["note"] = "\n".join(lines) or "Every check is about the same as in the first set."
    return out


def picture(person, exercise=None, limits=None, dark=False):
    ink, soft, grid, paper = DARK if dark else LIGHT
    sets = comparable(person, exercise)
    if not sets:
        raise FormCoachError(f"No sets to draw yet for '{person}'. Score a workout video first.")
    names = list(dict.fromkeys(s["exercise"] for s in sets))
    page = Image.new("RGB", (WIDTH * SHARP, (TOP + PANEL * len(names) + BOTTOM) * SHARP), paper)
    pen = ImageDraw.Draw(page)

    def text(x, y, what, size, color=ink, bold=False, at="la"):
        pen.text((x * SHARP, y * SHARP), what, font=font(size * SHARP, bold), fill=color, anchor=at, spacing=8 * SHARP)

    def line(points, color, width):
        pen.line([(x * SHARP, y * SHARP) for x, y in points], fill=color, width=round(width * SHARP), joint="curve")

    def dot(x, y, r, color):
        pen.ellipse([(v + s * r) * SHARP for s in (-1, 1) for v in (x, y)], fill=color)

    text(EDGE, 40, "Progress" + ("" if person == "me" else f": {person}"), 44, bold=True)
    for n, name in enumerate(names):
        mine, y = [s for s in sets if s["exercise"] == name], TOP + n * PANEL
        say = words(sets, name, limits)
        text(EDGE, y, say["title"], 28, bold=True)
        text(EDGE, y + 36, say["delta"], 24, soft)
        # Room is left at the right for the latest score, which is written next to its dot.
        left, top, right, bottom = EDGE + 50, y + 96, WIDTH - EDGE - 90, y + 336
        floor = _floor(mine)
        for score in range(floor, 101, 20 if floor < 60 else 10):
            level = bottom - (score - floor) / (100 - floor) * (bottom - top)
            line([(left, level), (right, level)], grid, 1)
            text(left - 14, level, str(score), 20, soft, at="rm")
        where = spots(mine, (left + 14, top, right - 14, bottom))
        if len(where) > 1:
            line(where, BLUE, 3)
        for x, level in where:
            dot(x, level, 9, paper)
            dot(x, level, 7, BLUE)
        text(where[-1][0] + 22, where[-1][1], say["score"], 34, bold=True, at="lm")
        if _day(mine[0]) == _day(mine[-1]):
            text((left + right) / 2, bottom + 14, _day(mine[0]), 20, soft, at="ma")
        else:
            text(left, bottom + 14, _day(mine[0]), 20, soft)
            text(right, bottom + 14, _day(mine[-1]), 20, soft, at="ra")
        text(EDGE, bottom + 58, say["note"], 24)
    text(EDGE, TOP + PANEL * len(names) + 14, "Average rep score of each set, out of 100. Made with formcoach.",
         20, soft)
    return page.resize((page.width // SHARP, page.height // SHARP), Image.LANCZOS)
