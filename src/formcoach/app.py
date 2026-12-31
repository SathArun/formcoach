"""The window: a menu at the side, one page at a time, and what is running at the bottom."""

import json
import os
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk
from PIL import Image, ImageDraw
from tkinterdnd2 import DND_FILES, TkinterDnD

from . import FormCoachError, history, settings, workout
from .job import Job, Outcome
from .looks import BACK, CHOSEN, INK, LINE, SIDE, SOFT, button, enable, font, menu, plain, show, text, tick
from .pages import CardPage, ProgressPage, ScorePage, WorkoutPage

TRIES = 6  # on Windows, Tk now and then fails to read one of its own files, and the next try works
NEW = "Add someone..."
BESIDE, ELSEWHERE = "Next to the video", "Choose a folder..."


class Root(ctk.CTk, TkinterDnD.DnDWrapper):
    """An empty window that takes dropped files where the computer supports it."""

    def __init__(self):
        super().__init__(fg_color=BACK)
        try:
            TkinterDnD._require(self)
            self.takes_drops = True
        except RuntimeError:
            self.takes_drops = False


def _root():
    for left in range(TRIES - 1, -1, -1):
        try:
            return Root()
        except tk.TclError as e:
            if not left or "display" in str(e):  # no screen: trying again will not help
                raise
            time.sleep(0.1)


def _title(person):
    return "Me" if person == "me" else person


def _start_look(videos):
    return Job([], program=(sys.executable, "-m", "formcoach.guess"), given=videos)


def _start_check(pairs):
    return Job([], program=(sys.executable, "-m", "formcoach.precheck"), given=pairs)


class Window:
    def __init__(self, start_job=Job, start_look=_start_look, start_check=_start_check):
        self.start_check = start_check
        self.start_look, self.looker, self.seen = start_look, None, {}  # seen: what each video looks like, or None
        self.start_job, self.job, self.outcome, self.began = start_job, None, None, 0
        self.scratch = tempfile.TemporaryDirectory(prefix="formcoach_window_", ignore_cleanup_errors=True)
        self.numbers = Path(self.scratch.name) / "numbers.json"
        self.root = root = _root()
        root.title("formcoach")
        root.geometry("1080x740")
        root.minsize(960, 640)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)
        self._icon()
        if root.takes_drops:
            root.drop_target_register(DND_FILES)
            root.dnd_bind("<<Drop>>", lambda event: self.dropped(root.tk.splitlist(event.data)))

        self.person, self.added = "me", []
        self.height, self.bench = tk.StringVar(root), tk.StringVar(root)
        self.coached = tk.BooleanVar(root, value=True)
        self.best_worst = tk.BooleanVar(root, value=False)
        self.saving, self.out = tk.BooleanVar(root, value=True), None

        side = ctk.CTkFrame(root, fg_color=SIDE, corner_radius=0, width=200)
        side.grid(row=0, column=0, rowspan=2, sticky="ns")
        side.rowconfigure(5, weight=1)
        text(side, "formcoach", 22, bold=True).grid(row=0, padx=22, pady=(24, 22), sticky="w")
        self.links = {}
        for n, (name, title) in enumerate((("score", "Score a set"), ("workout", "Whole workout"),
                                           ("progress", "Progress"), ("card", "Gym card")), 1):
            self.links[name] = button(side, title, lambda name=name: self.show(name), width=176, height=40,
                                      anchor="w", fg_color="transparent")
            self.links[name].grid(row=n, padx=12, pady=2)
        text(side, "Who is training?", 12, color=SOFT).grid(row=6, padx=22, sticky="w")
        self.who = menu(side, [], self._who, width=176)
        self.who.grid(row=7, padx=12)
        self.keep = tick(side, "Save to progress", self.saving)
        self.keep.grid(row=8, padx=22, pady=(10, 16), sticky="w")
        text(side, "Save videos in", 12, color=SOFT).grid(row=9, padx=22, sticky="w")
        self.where = menu(side, [BESIDE, ELSEWHERE], self.place, width=176)
        self.where.grid(row=10, padx=12, pady=(0, 20))

        foot = plain(root)
        foot.grid(row=1, column=1, sticky="ew", padx=24, pady=(0, 14))
        foot.columnconfigure(0, weight=1)
        self.bar = ctk.CTkProgressBar(foot, mode="indeterminate", height=4, fg_color=LINE)
        self.bar.grid(row=0, sticky="ew", pady=(0, 4))
        self.status = text(foot, "", 13, wraplength=800)
        self.status.grid(row=1, sticky="w")

        self.score, self.workout, self.progress = ScorePage(self), WorkoutPage(self), ProgressPage(self)
        self.card = CardPage(self)
        self.pages = {"score": self.score, "workout": self.workout, "progress": self.progress, "card": self.card}
        self.page = None
        self.pick_person("me")
        self.show("score")
        self.busy(False)

    def _icon(self):
        """A small bar chart in the colors of the scores, instead of the toolkit's own icon."""
        if os.name != "nt":
            return
        mark = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        pen = ImageDraw.Draw(mark)
        pen.rounded_rectangle((8, 8, 248, 248), 56, fill=(27, 30, 36))
        for x, top, color in ((56, 140, (255, 75, 165)), (108, 104, (255, 160, 40)), (160, 60, (70, 220, 110))):
            pen.rounded_rectangle((x, top, x + 36, 196), 12, fill=color)
        target = Path(self.scratch.name) / "icon.ico"
        mark.save(target, sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
        self.root.iconbitmap(str(target))

    # Pages and people

    def show(self, name):
        for key, page in self.pages.items():
            if key == name:
                page.body.grid(row=0, column=1, sticky="nsew", padx=24, pady=(22, 10))
            else:
                page.body.grid_remove()
            self.links[key].configure(fg_color=CHOSEN if key == name else "transparent",
                                      font=font(14, key == name), text_color=INK)
        self.page = self.pages[name]
        if not self.job:
            self.say("")
        self.page.refresh()

    def people(self):
        """Everyone formcoach knows, "me" first."""
        known = {*self.added, *settings.people(), *(s["person"] for s in history.load())} - {"me"}
        return ["me", *sorted(known, key=str.lower)]

    def _who(self, title):
        if title == NEW:
            asked = ctk.CTkInputDialog(title="Add someone", text="Name of the person who is training:")
            self.add_person(asked.get_input())
        else:
            self.pick_person(next(p for p in self.people() if _title(p) == title))

    def add_person(self, name):
        name = (name or "").strip()
        if name.lower() == "me":
            name = "me"
        if name and name not in ("me", NEW):
            self.added.append(name)
        self.pick_person(name if name and name != NEW else self.person)

    def pick_person(self, person):
        self.person, everyone, saved = person, ["me"], {}
        try:
            everyone, saved = self.people(), settings.load(person)
        except FormCoachError as e:
            self.say(str(e))
        self.who.configure(values=[*map(_title, everyone), NEW])
        self.who.set(_title(person))
        self.height.set(f"{saved['height']:g}" if "height" in saved else "")
        self.bench.set(f"{saved['bench']:g}" if "bench" in saved else "")
        for page in self.pages.values():
            page.new_person()
        if self.page:
            self.page.refresh()

    # Files

    def place(self, choice):
        """Where the videos that are made go."""
        if choice == ELSEWHERE:
            path = filedialog.askdirectory(parent=self.root, title="Where to save the videos")
            self.out = Path(path) if path else self.out
        elif choice == BESIDE:
            self.out = None
        here = [self.out.name or str(self.out)] if self.out else []
        self.where.configure(values=[BESIDE, *here, ELSEWHERE])
        self.where.set(here[0] if here else BESIDE)

    def dropped(self, paths):
        if self.job:
            return
        paths = [Path(p) for p in paths]
        videos = [p for p in paths if p.is_file() and p.suffix.lower() in workout.VIDEOS]
        if len(paths) == 1 and paths[0].is_dir():
            self.show("workout")
            self.workout.open(paths[0])
        elif len(videos) > 1 or (videos and self.page is self.workout):
            self.show("workout")
            self.workout.load(videos)
        elif videos:
            self.show("score")
            self.score.pick(videos[0])
        else:
            self.say("That is not a video I can read. Drop a video, several videos or a folder.")

    # Suggestions

    def look(self, videos):
        """See in the background which exercise these videos show. The page in view hears it through looked()."""
        self.stop_look()
        videos = [str(v) for v in videos if v not in self.seen]
        if videos and not self.job:
            self.looker = self.start_look(videos)
            self.root.after(200, self.hear_look)

    def hear_look(self):
        while self.looker and not self.looker.events.empty():
            kind, what = self.looker.events.get()
            if kind == "report":
                video, exercise = json.loads(what)
                self.seen[Path(video)] = exercise
            elif kind == "end":
                self.looker = None
            for page in (self.score, self.workout):
                page.looked()
        if self.looker:
            self.root.after(200, self.hear_look)

    def looking(self, video):
        return self.looker is not None and video not in self.seen

    def stop_look(self):
        if self.looker:
            looker, self.looker = self.looker, None
            looker.stop()

    # Running

    def choices(self):
        """What counts for every video, as options for command()."""
        return {"coached": self.coached.get(), "best_worst": self.best_worst.get(), "person": self.person,
                "numbers": self.numbers, "save": self.saving.get(), "out": self.out}

    def run(self, options, news, end, start=None, outcome=None):
        """Run one command. `news(outcome)` is called when it says something, `end(outcome, code)` when it is over."""
        self.stop_look()  # scoring needs the whole computer
        self.outcome, self.news, self.end, self.began = outcome or Outcome(), news, end, time.monotonic()
        self.job = (start or self.start_job)(options)
        self.busy(True)
        self.root.after(150, self.listen)

    def listen(self):
        job, outcome = self.job, self.outcome
        if not job:
            return
        heard = False
        while not job.events.empty():
            kind, what = job.events.get()
            if kind == "end":
                self.job = None
                self.busy(False)
                self.end(outcome, what, job.stopped)
                return
            outcome.hear(kind, what)
            heard = True
        if heard:
            self.news(outcome)
        gone = int(time.monotonic() - self.began)
        self.say(f"{self.page_note()}{outcome.stage}  ({gone // 60}:{gone % 60:02d})")
        self.root.after(150, self.listen)

    def page_note(self):
        return self.workout.note if self.workout.queue is not None else ""

    def stop(self):
        if self.job:
            self.say("Stopping...")
            self.root.update_idletasks()
            self.job.stop()

    def busy(self, yes):
        """Only what makes sense right now can be used."""
        show(self.bar, yes)
        self.bar.start() if yes else self.bar.stop()
        for part in (self.who, self.keep, self.where):
            enable(part, not yes)
        for page in self.pages.values():
            page.busy(yes)

    def say(self, what):
        self.status.configure(text=what)

    def close(self):
        self.stop_look()
        self.stop()
        self.root.destroy()
        self.scratch.cleanup()
