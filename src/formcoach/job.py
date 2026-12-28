"""Run the formcoach command in the background, so a window can show how it is going and stop it."""

import json
import os
import queue
import re
import signal
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from .window import LABELS

WINDOWS = os.name == "nt"
SAVED, COUNTED = "Video saved: ", "Numbers saved: "  # how the command announces its files
CLIP, NO_CLIP = "Best and worst rep saved: ", "No best and worst clip: "
# Advice about options, in the words of the window.
PLAIN = [(r"Details: formcoach progress --exercise \S+", "The Progress page shows more."),
         (r"Pass the scale with --cm-per-px\.", "Film your whole body, head to feet, for the whole set.")] + [
    (rf"--exercise {name}(?![\w-])", f'the exercise "{label}"') for label, name in LABELS.items()] + [
    ("--exercise", "the exercise"), ("Add --bench with", "Fill in"),
    (r"point to it with --start and --end \(seconds\)", 'fill in "Start" and "End" on the page Score a set'),
    ("--start and --end must", "Start and end must")]


def command(video, exercise, height, bench=None, coached=True, weight=None, person="me", numbers=None,
            best_worst=False, start=None, end=None):
    """The options for scoring one video. `bench` or `weight` None means it is not known.

    `start` and `end` in seconds, None for the whole video.
    """
    out = [str(video), "--exercise", exercise, "--height", f"{height:g}"]
    if exercise == "press":
        out += ["--bench", "off" if bench is None else f"{bench:g}"]
    if not coached:
        out.append("--no-video")
    if best_worst:
        out.append("--best-worst")
    if weight is not None:
        out.append(f"--weight={weight:g}")
    for option, seconds in (("--start", start), ("--end", end)):
        if seconds is not None:
            out.append(f"{option}={seconds}")
    if numbers:
        out.append(f"--json={numbers}")
    return [*out, f"--person={person}"]  # with "=", so a name may start with a dash


class Outcome:
    """What one command has said so far."""

    def __init__(self):
        self.report, self.stage = [], "Starting..."
        self.video = self.clip = self.numbers = None

    def hear(self, kind, line):
        if not line.startswith((SAVED, CLIP, COUNTED)):
            for option, words in PLAIN:
                line = re.sub(option, words, line)
        if kind == "report" or line.startswith(("Note: ", NO_CLIP)):
            self.report.append(line)
        elif line.startswith(SAVED):
            self.video = Path(line[len(SAVED):])
        elif line.startswith(CLIP):
            self.clip = Path(line[len(CLIP):])
        elif line.startswith(COUNTED):
            self.numbers = json.loads(Path(line[len(COUNTED):]).read_text(encoding="utf-8"))
        elif line.strip():
            self.stage = line

    @property
    def problem(self):
        """Why it failed, in the words of the command if it gave any."""
        start = "Error: "
        return (self.stage[len(start):] if self.stage.startswith(start) else
                f"Something went wrong. The last thing I heard was: {self.stage}")


class Job:
    """One running command. Read `events` for ("report", line), ("status", line) and at last ("end", exit code)."""

    def __init__(self, options, program=(sys.executable, "-m", "formcoach")):
        self.events = queue.Queue()
        self.stopped = False
        # Its own place for unfinished files, so stopping halfway leaves nothing behind.
        self._scratch = tempfile.TemporaryDirectory(prefix="formcoach_", ignore_cleanup_errors=True)
        places = dict.fromkeys(("TMP", "TEMP", "TMPDIR"), self._scratch.name)
        own_group = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {"start_new_session": True}
        self._process = subprocess.Popen([*program, *options], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, encoding="utf-8", errors="replace",
                                         env={**os.environ, **places, "PYTHONUNBUFFERED": "1"}, **own_group)
        readers = [threading.Thread(target=self._read, args=pair, daemon=True)
                   for pair in ((self._process.stdout, "report"), (self._process.stderr, "status"))]
        for reader in readers:
            reader.start()
        self._watcher = threading.Thread(target=self._finish, args=(readers,), daemon=True)
        self._watcher.start()

    def _read(self, stream, kind):
        for line in stream:
            self.events.put((kind, line.rstrip("\n")))

    def _finish(self, readers):
        for reader in readers:
            reader.join()
        code = self._process.wait()
        self._scratch.cleanup()
        self.events.put(("end", code))

    def stop(self):
        """End the command and every process it started, and wait until they are gone."""
        self.stopped = True
        if self._process.poll() is None:
            if WINDOWS:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(self._process.pid)], check=False,
                               capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                try:
                    os.killpg(self._process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        self._watcher.join(timeout=10)
