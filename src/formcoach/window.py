"""Opening the window, and checking what is typed in it. How it looks is in app, pages and looks."""

import datetime as dt
import os
import re
import subprocess
import sys
from pathlib import Path

from . import FormCoachError
from .analysis import check_height
from .exercises import EXERCISES

LABELS = {f"{move.title.split(' (')[0].capitalize()}, filmed from {move.film}": name
          for name, move in EXERCISES.items()}


def number(text, what):
    try:
        return float(text.strip().replace(",", "."))
    except ValueError:
        raise FormCoachError(f"Please type {what} as a number.") from None


def read_form(video, label, height, bench):
    """Check what was filled in. Returns (video, exercise, height, bench)."""
    if not video:
        raise FormCoachError("Choose a video first.")
    if label not in LABELS:
        raise FormCoachError("Pick the exercise first.")
    height, exercise = number(height, "your height in centimeters"), LABELS[label]
    check_height(height)
    angle = None
    if exercise == "press" and bench.strip():
        angle = number(bench, "the bench angle in degrees")
        if not 0 <= angle <= 60:
            raise FormCoachError("The bench angle must be between 0 (upright) and 60 degrees. Leave it empty if you do "
                                 "not know it.")
    return Path(video), exercise, height, angle


def _moment(text, what):
    """Seconds from "12.5" or "1:05". None if nothing was typed."""
    text = text.strip().replace(",", ".")
    if not text:
        return None
    found = re.fullmatch(r"(?:(\d+):(?=[0-5]?\d(?:\.|$)))?(\d+(?:\.\d*)?)", text)
    if not found:
        raise FormCoachError(f"Please type the {what} in seconds, like 12.5, or as minutes and seconds, like 1:05.")
    return int(found[1] or 0) * 60 + float(found[2])


def read_span(start, end):
    """Which part of the video to look at, in seconds. None means from the beginning or to the end."""
    first, last = _moment(start, "start"), _moment(end, "end")
    if last is not None and last <= (first or 0):
        raise FormCoachError("The end must be later than the start.")
    return first, last


def read_day(text):
    """The day a set was done, as typed. None if nothing was typed."""
    if not text.strip():
        return None
    try:
        day = dt.date.fromisoformat(text.strip())
    except ValueError:
        raise FormCoachError("Please type the date as year-month-day, like 2026-12-28.") from None
    if day > dt.date.today():
        raise FormCoachError("The date of the set is in the future.")
    return day


def show_file(path):
    """Open a file or folder with whatever the computer uses for it."""
    if os.name == "nt":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


def open_window():
    try:
        import tkinter as tk

        from . import app
    except ImportError:
        raise FormCoachError("This Python has no window support (tkinter). Install it, or use the command: "
                             "formcoach VIDEO --exercise NAME --height CM") from None
    try:
        window = app.Window()
    except tk.TclError as e:
        raise FormCoachError(f"I could not open a window here ({e}).") from None
    window.root.mainloop()
