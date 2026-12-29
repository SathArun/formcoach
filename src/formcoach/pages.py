"""The pages of the window."""

import tkinter as tk
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from . import FormCoachError, chart, history, window, workout
from . import card as gym
from .exercises import EXERCISES
from .job import Checked, command
from .looks import (
    ACCENT,
    BAD,
    CARD,
    FIELD,
    INK,
    LINE,
    SOFT,
    button,
    card,
    enable,
    entry,
    fixed,
    font,
    menu,
    plain,
    show,
    text,
    tick,
    tone,
)
from .video import free_name
from .window import LABELS, read_day, read_form, read_span
from .workout import VIDEOS, suggest

PICK = "Pick the exercise"
ALL = "All exercises"
MANY, FIRST = 20, 3  # saved sets listed at a time, and the row where that list starts
TITLES = {name: move.title.capitalize() for name, move in EXERCISES.items()}
KINDS = [("Videos", " ".join(f"*{end} *{end.upper()}" for end in sorted(VIDEOS))), ("All files", "*")]
TIPS = ("Film from the side, with the working arm nearest the camera. Pull-ups: from the front or back.",
        "Keep your whole body in the frame, head to feet.",
        "Put the phone on something still, around hip height.",
        "One set and one person in each video.")


def label_of(exercise):
    return next((label for label, name in LABELS.items() if name == exercise), None)


class Page:
    def __init__(self, win, title):
        self.win = win
        self.body = plain(win.root)
        self.body.columnconfigure(0, weight=1)
        self.body.rowconfigure(1, weight=1)
        self.head = plain(self.body)
        self.head.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        self.head.columnconfigure(0, weight=1)
        text(self.head, title, 24, bold=True).grid(row=0, column=0, sticky="w")

    def refresh(self):
        """The page comes into view."""

    def new_person(self):
        """Someone else is training now."""

    def busy(self, yes):
        """A command started or ended."""

    def open_file(self, path):
        try:
            window.show_file(path)
        except OSError as e:
            self.win.say(f"I could not open {path}: {e}")


def field(master, row, column, title, variable, width=100):
    """An input with its name above it."""
    box = plain(master)
    box.grid(row=row, column=column, sticky="w", padx=(0, 14))
    text(box, title, 12, color=SOFT).grid(row=0, sticky="w")
    entry(box, variable, width).grid(row=1, sticky="w")
    return box


class ScorePage(Page):
    def __init__(self, win):
        super().__init__(win, "Score a set")
        self.video = self.made = self.clip = self.guess = None
        self.label, self.weight = tk.StringVar(win.root, PICK), tk.StringVar(win.root)
        self.first, self.last, self.date = (tk.StringVar(win.root) for _ in range(3))
        page = plain(self.body)
        page.grid(row=1, column=0, sticky="nsew")
        page.columnconfigure(1, weight=1)
        page.rowconfigure(0, weight=1)

        form = card(page)
        form.grid(row=0, column=0, sticky="ns", padx=(0, 16))
        inside = plain(form)
        inside.pack(padx=18, pady=18)
        self.invitation = ("Drop a video here\nor click to choose one" if win.root.takes_drops else "Choose a video")
        self.drop = button(inside, self.invitation, self.choose, width=300, height=84, border_width=2,
                           border_color=LINE)
        self.drop.grid(row=0, columnspan=2)
        self.hint = button(inside, "", self.accept, width=300, height=30, text_color=ACCENT, fg_color="transparent")
        self.hint.configure(font=font(12))
        self.hint.grid(row=1, columnspan=2, pady=(6, 0))
        text(inside, "Exercise", 12, color=SOFT).grid(row=2, sticky="w", pady=(10, 0))
        self.exercise = menu(inside, list(LABELS), self.choose_exercise, width=300)
        self.exercise.configure(variable=self.label)
        self.exercise.grid(row=3, columnspan=2)
        numbers = plain(inside)
        numbers.grid(row=4, columnspan=2, sticky="w", pady=(10, 0))
        for n, (title, value) in enumerate((("Height, cm", win.height), ("Weight, kg", self.weight),
                                            ("Start", self.first), ("End", self.last))):
            field(numbers, 0, n, title, value, width=64).grid(padx=(0, 14 if n < 3 else 0))
        text(numbers, "Only height is needed. For dumbbells, type the weight of one. Start and end, like 0:05, are for "
             "a video that shows more than the set.", 12, color=SOFT,
             wraplength=290).grid(row=1, columnspan=4, sticky="w", pady=(4, 0))
        more = plain(inside)
        more.grid(row=5, columnspan=2, sticky="w", pady=(8, 0))
        field(more, 0, 0, "Date of the set", self.date)
        self.bench_row = field(more, 0, 1, "Bench, degrees from upright", win.bench)
        self.tick = tick(inside, "Make the coached video (takes longer)", win.coached)
        self.tick.grid(row=6, columnspan=2, sticky="w", pady=(14, 6))
        self.clip_tick = tick(inside, "Make a clip of your best and worst rep", win.best_worst)
        self.clip_tick.grid(row=7, columnspan=2, sticky="w", pady=(0, 14))
        self.go = button(inside, "Start", self.start, main=True, width=300, height=42)
        self.halt = button(inside, "Stop", win.stop, width=300, height=42)
        for part in (self.go, self.halt):
            part.grid(row=8, columnspan=2)

        self.empty = card(page)
        self.empty.grid(row=0, column=1, sticky="nsew")
        tips = plain(self.empty)
        tips.place(relx=0.5, rely=0.5, anchor="center")
        text(tips, "Your scores will show here", 18, bold=True).pack(anchor="w", pady=(0, 10))
        for tip in TIPS:
            text(tips, tip, 13, color=SOFT, wraplength=360).pack(anchor="w", pady=5)

        self.result = plain(page)
        self.result.grid(row=0, column=1, sticky="nsew")
        self.result.columnconfigure(0, weight=1)
        self.result.rowconfigure(1, weight=1)
        self.top = card(self.result)
        self.top.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.top.columnconfigure(1, weight=1)
        self.points = text(self.top, "", 60, bold=True)
        self.points.grid(row=0, column=0, rowspan=2, padx=(22, 16), pady=(14, 4))
        self.title = text(self.top, "", 16, bold=True)
        self.title.grid(row=0, column=1, sticky="sw", pady=(16, 0))
        self.fix = text(self.top, "", 14, wraplength=360)
        self.fix.grid(row=1, column=1, sticky="nw", padx=(0, 16))
        self.reps = plain(self.top)
        self.reps.grid(row=2, column=0, columnspan=2, sticky="w", padx=18, pady=(4, 10))
        self.chips = []
        files = self.buttons = plain(self.top)
        files.grid(row=3, column=0, columnspan=2, sticky="w", padx=20)
        self.play = button(files, "Open video", lambda: self.open_file(self.made), main=True, width=92)
        self.folder = button(files, "Open folder", lambda: self.open_file((self.made or self.clip).parent), width=92)
        self.watch = button(files, "Best and worst", lambda: self.open_file(self.clip), width=114)
        for n, part in enumerate((self.play, self.watch, self.folder)):
            part.grid(row=0, column=n, padx=(0, 6), pady=(0, 16))
        self.report = ctk.CTkTextbox(self.result, fg_color=CARD, text_color=INK, corner_radius=14, wrap="word",
                                     font=fixed(13), state="disabled")
        self.report.grid(row=1, column=0, sticky="nsew")
        self.clear()
        show(self.hint, False)
        show(self.bench_row, False)

    # Filling in

    def choose(self):
        path = filedialog.askopenfilename(parent=self.win.root, title="Choose a video", filetypes=KINDS)
        if path:
            self.pick(path)

    def pick(self, path):
        self.video = Path(path)
        self.drop.configure(text=self.video.name)
        for value in (self.weight, self.first, self.last):
            value.set("")
        try:
            self.filmed = f"{history.recorded(self.video):%Y-%m-%d}"
        except OSError:  # scoring it will explain what is wrong
            self.filmed = ""
        self.date.set(self.filmed)
        self.choose_exercise(PICK)  # a new video may show another exercise, so it is always asked
        self.clear()
        self.win.say("")
        self.win.look([self.video])
        self.looked()

    def looked(self):
        """Show what the video looks like, else what its name says, until an exercise is picked."""
        if not self.video or self.label.get() in LABELS:
            return
        seen = label_of(self.win.seen.get(self.video))
        self.guess = seen or label_of(suggest(self.video.name))
        self.hint.configure(text=f"{'It looks like this' if seen else 'Is it this?'}: {self.guess}".replace("?:", "?")
                            if self.guess else "Looking at the video..." if self.win.looking(self.video) else
                            "Not sure what this is. Is it in the list?")
        show(self.hint, bool(self.guess) or self.win.looking(self.video) or self.video in self.win.seen)

    def accept(self):
        if self.guess:
            self.choose_exercise(self.guess)

    def choose_exercise(self, label):
        self.label.set(label)
        show(self.bench_row, LABELS.get(label) == "press")
        if label in LABELS:
            show(self.hint, False)

    def new_person(self):
        self.clear()

    # Running

    def start(self):
        win = self.win
        try:
            video, exercise, height, bench = read_form(self.video, self.label.get(), win.height.get(), win.bench.get())
            weight = history.kilos(self.weight.get())
            start, end = read_span(self.first.get(), self.last.get())
            # Left alone, the command reads it from the video, with the time of day.
            date = None if self.date.get().strip() == self.filmed else read_day(self.date.get())
        except FormCoachError as e:
            win.say(str(e))
            return
        self.clear()
        win.run(command(video, exercise, height, bench, weight=weight, start=start, end=end, date=date,
                        **win.choices()), self.news, self.end)

    def news(self, outcome):
        if outcome.numbers and not self.chips:
            self.show_score(outcome.numbers)
        said = "\n".join(outcome.report)
        if said and said != self.said:
            self.said = said
            self.write(said)

    def end(self, outcome, code, stopped):
        self.news(outcome)
        if stopped:
            self.win.say("Stopped.")
        elif code:
            self.win.say(outcome.problem)
        else:
            self.made, self.clip = outcome.video, outcome.clip
            self.win.say(outcome.stage)
        self.files()

    def show_score(self, numbers):
        average, reps, fixes = numbers["average"], numbers["reps"], numbers["fixes"]
        self.points.configure(text=f"{average:.0f}", text_color=tone(average))
        self.title.configure(text=f"{TITLES[numbers['exercise']]}, {len(reps)} rep{'s' if len(reps) > 1 else ''}")
        self.fix.configure(text=f"Fix this first: {fixes[0]}" if fixes else "Every check was good. Nothing to fix.")
        for n, rep in enumerate(reps):
            row, column = divmod(n, 10)
            chip = ctk.CTkLabel(self.reps, text=f"{rep['score']}", width=38, height=30, corner_radius=8, fg_color=FIELD,
                                text_color=tone(rep["score"]), font=font(14, True))
            chip.grid(row=2 * row, column=column, padx=3)
            text(self.reps, f"{n + 1}", 11, color=SOFT, height=16).grid(row=2 * row + 1, column=column)
            self.chips.append(chip)
        self.empty.grid_remove()
        self.result.grid()

    def clear(self):
        self.made, self.clip, self.said, self.chips = None, None, "", []
        for part in self.reps.winfo_children():
            part.destroy()
        self.write("")
        self.result.grid_remove()
        self.empty.grid()
        self.files()

    def files(self):
        for part, there in ((self.play, self.made), (self.watch, self.clip), (self.folder, self.made or self.clip)):
            show(part, bool(there))
        show(self.buttons, bool(self.made or self.clip))  # an empty frame would keep its height

    def write(self, what):
        self.report.configure(state="normal")
        self.report.delete("1.0", "end")
        self.report.insert("end", what)
        self.report.configure(state="disabled")

    def busy(self, yes):
        for part in (self.drop, self.hint, self.exercise, self.tick, self.clip_tick):
            enable(part, not yes)
        show(self.go, not yes)
        show(self.halt, yes)


class Row:
    """One video of a workout."""

    def __init__(self, page, n, video, done):
        self.page, self.video, self.outcome = page, video, None
        self.options, self.wrong = None, False  # wrong: may be corrected while the others are scored
        box = self.box = card(page.list)
        box.grid(row=n, column=0, sticky="ew", pady=(0, 8), padx=(0, 6))
        box.columnconfigure(0, weight=1)
        name = text(box, f"\u25b6\u00a0\u00a0{video.name}", 14, bold=True, wraplength=290, cursor="hand2")
        name.grid(row=0, column=0, sticky="w", padx=16, pady=(10, 0))
        name.bind("<Button-1>", lambda _: self.view())
        name.bind("<Enter>", lambda _: name.configure(text_color=ACCENT))
        name.bind("<Leave>", lambda _: name.configure(text_color=INK))
        below = plain(box)
        below.grid(row=1, column=0, columnspan=5, sticky="w", padx=16, pady=(0, 8))
        self.said = text(below, f"Already scored as {TITLES[done].lower()}. Pick an exercise to score it again."
                         if done else "", 12, color=SOFT, wraplength=530)
        self.said.grid(row=0, column=0, sticky="w")
        below.columnconfigure(3, weight=1)  # so an open report does not push the line above it around
        self.done, self.guess = done, None
        self.hint = button(below, "", lambda: self.choose(self.guess),
                           width=40, height=24, text_color=ACCENT, fg_color="transparent")
        self.hint.grid(row=0, column=1, padx=4)
        self.more = button(below, "Show details", self.unfold, width=40, height=24, text_color=ACCENT,
                           fg_color="transparent")
        self.more.grid(row=0, column=2, padx=4)
        self.details = text(below, "", 12, wraplength=640)
        self.details.configure(font=fixed(12))
        self.details.grid(row=1, column=0, columnspan=4, sticky="w", pady=(6, 4))
        self.report("")
        self.label, self.weight = tk.StringVar(box, PICK), tk.StringVar(box)
        self.menu = menu(box, [*LABELS, "Leave out"], self.choose, width=325)
        self.menu.configure(variable=self.label)
        self.menu.grid(row=0, column=2, padx=4, pady=(10, 0))
        kilos = plain(box)
        kilos.grid(row=0, column=3, padx=4, pady=(10, 0))
        self.kilos = entry(kilos, self.weight, width=64)
        self.kilos.grid(row=0, column=0)
        text(kilos, "kg", 13, color=SOFT).grid(row=0, column=1, padx=(6, 0))
        self.drop = button(box, "\u2715", lambda: page.remove(self), width=32, height=32, text_color=SOFT,
                           fg_color="transparent")
        self.drop.grid(row=0, column=4, padx=(2, 10), pady=(10, 0))
        self.looked()

    def looked(self):
        """Show what the video looks like, else what its name says."""
        if self.done:
            show(self.hint, False)
            return
        win = self.page.win
        seen = win.seen.get(self.video)
        self.guess = label_of(seen or suggest(self.video.name))
        self.hint.configure(text=f"{TITLES[LABELS[self.guess]]}?" if self.guess else "")
        show(self.hint, bool(self.guess) and not self.exercise())
        if not self.exercise() and not self.outcome:
            named = " The name says:" if self.guess and not seen else ""
            self.say(f"Looking at the video...{named}" if win.looking(self.video) else
                     named.strip() if self.video not in win.seen else
                     "The video looks like this:" if seen else f"I am not sure which exercise this is.{named}")

    def report(self, what):
        """Keep the full report of this set, folded away."""
        self.details.configure(text=what)
        show(self.more, bool(what))
        self.unfold(False)

    def unfold(self, yes=None):
        """Show or hide the report. None: the other way round."""
        yes = not self.details.winfo_manager() if yes is None else yes
        show(self.details, yes)
        self.more.configure(text="Hide details" if yes else "Show details")

    def view(self):
        """Play the video, to see which exercise it is."""
        self.page.open_file(self.video)

    def exercise(self):
        return LABELS.get(self.label.get())

    def choose(self, label):
        self.label.set(label if label in LABELS else PICK)
        self.outcome = None
        self.report("")
        self.say("")
        self.looked()
        self.page.count()
        self.page.again(self)

    def say(self, what, color=SOFT):
        self.said.configure(text=what, text_color=color)

    def refuse(self, why):
        """Say why it is not scored. Another exercise or weight can be tried at once."""
        self.say(f"Not scored. {why}", BAD)
        self.options, self.wrong = None, True
        self.enable(True)

    def enable(self, yes):
        for part in (self.hint, self.menu, self.kilos, self.drop):
            enable(part, yes)


class WorkoutPage(Page):
    def __init__(self, win):
        super().__init__(win, "Whole workout")
        self.rows, self.queue, self.note, self.last = [], None, "", []
        self.folder = button(self.head, "Choose a folder", self.choose)
        self.folder.grid(row=0, column=1, sticky="e")
        self.body.rowconfigure(1, weight=0)
        self.body.rowconfigure(2, weight=1)
        self.bar = card(self.body)
        self.bar.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        self.bar.columnconfigure(3, weight=1)
        field(self.bar, 0, 0, "Height in cm", win.height).grid(padx=(18, 14), pady=(10, 14))
        self.bench = field(self.bar, 0, 1, "Bench angle in degrees", win.bench)
        self.bench.grid(pady=(10, 14))
        ticks = plain(self.bar)
        ticks.grid(row=0, column=2, sticky="s", padx=8, pady=(10, 14))
        self.tick = tick(ticks, "Make coached videos", win.coached)
        self.tick.grid(row=0, sticky="w", pady=(0, 6))
        self.clip_tick = tick(ticks, "Make best and worst rep clips", win.best_worst)
        self.clip_tick.grid(row=1, sticky="w")
        self.go = button(self.bar, "Start", self.start, main=True, width=150, height=42)
        self.halt = button(self.bar, "Stop", win.stop, width=150, height=42)
        for part in (self.go, self.halt):
            part.grid(row=0, column=4, sticky="se", padx=18, pady=(10, 14))
        self.list = ctk.CTkScrollableFrame(self.body, fg_color="transparent", corner_radius=0)
        self.list.grid(row=2, column=0, sticky="nsew")
        self.list.columnconfigure(0, weight=1)
        self.empty = text(self.list, "Choose a folder, or drop a folder or several videos here. Say which exercise "
                          "each video shows, press Start, and walk away: they are scored one after the other.", 14,
                          color=SOFT, wraplength=560)
        self.empty.grid(row=0, column=0, pady=60)
        self.count()

    def choose(self):
        path = filedialog.askdirectory(parent=self.win.root, title="Choose a folder with videos")
        if path:
            self.open(Path(path))

    def open(self, folder):
        try:
            self.load(workout.videos(folder))
        except FormCoachError as e:
            self.win.say(str(e))

    def load(self, videos):
        for row in self.rows:
            row.box.destroy()
        self.rows = []
        try:
            done = [history.scored_as(video, self.win.person) for video in videos]
        except (FormCoachError, OSError) as e:
            self.win.say(str(e))
            return
        self.rows = [Row(self, n, *pair) for n, pair in enumerate(zip(videos, done))]
        show(self.empty, not self.rows)
        self.win.say("")
        self.count()
        self.look()

    def look(self):
        self.win.look([row.video for row in self.rows if not row.done and not row.exercise()])
        self.looked()

    def looked(self):
        for row in self.rows:
            row.looked()

    def remove(self, row):
        """Take a video off the list. The file itself stays where it is."""
        self.rows.remove(row)
        for some in (self.queue or [], self.last):
            if row in some:
                some.remove(row)
        row.box.destroy()
        show(self.empty, not self.rows)
        self.count()

    def new_person(self):
        if self.rows:
            self.load([row.video for row in self.rows])  # what is already scored depends on the person

    def left(self):
        return [row for row in self.rows if row.exercise() and not row.outcome]

    def count(self):
        n = len(self.left())
        self.go.configure(text=f"Score {n} set{'s' if n > 1 else ''}" if n else "Start")
        show(self.bench, any(row.exercise() == "press" for row in self.rows))

    def start(self):
        win, rows = self.win, self.left()
        if not self.rows:
            win.say("Choose a folder first.")
            return
        if not rows:
            win.say("Pick the exercise of at least one video first.")
            return
        for row in rows:
            try:
                row.options = self.options(row)
            except FormCoachError as e:
                win.say(f"{row.video.name}: {e}")
                return
        self.queue, self.begun, self.last, self.row, self.note = rows, 0, list(rows), None, ""
        if len(rows) == 1:  # scoring it starts with the same check
            self.next()
        else:
            for row in rows:
                row.say("Checking the camera angle...")
            win.run([part for row in rows for part in (row.exercise(), str(row.video))], self.checked, self.all_checked,
                    win.start_check, Checked())
        self.looked()

    def options(self, row):
        win = self.win
        video, exercise, height, bench = read_form(row.video, row.label.get(), win.height.get(), win.bench.get())
        return command(video, exercise, height, bench, weight=history.kilos(row.weight.get()), **win.choices())

    def checked(self, outcome):
        """Show what is wrong while the person is still here to correct it."""
        for row in list(self.queue):
            problem, notes = outcome.found.pop(row.video, (None, None))
            if problem:
                self.queue.remove(row)
                row.refuse(problem + " You can pick another exercise now.")
            elif notes is not None:
                row.say(" ".join(["Waiting.", *notes]))

    def all_checked(self, outcome, code, stopped):
        self.checked(outcome)
        if stopped:
            self.stopped()
        else:
            self.next()

    def again(self, row):
        """Another exercise was picked for a refused video: score it after the others."""
        if self.queue is None:
            return
        if row in self.queue:
            self.queue.remove(row)
        if row.exercise():
            self.queue.append(row)
            row.say("Waiting")

    def next(self):
        """Score the next set, or finish if there is none left."""
        while self.queue:
            row = self.row = self.queue.pop(0)
            try:
                options = row.options or self.options(row)
            except FormCoachError as e:
                row.refuse(e)
                continue
            row.wrong = False
            self.begun += 1
            self.note = f"{self.begun} of {self.begun + len(self.queue)}, {row.video.name}: "
            row.say("Scoring...", ACCENT)
            self.win.run(options, self.news, self.end)
            return
        self.queue = None
        self.finish()

    def stopped(self):
        for row in (self.row, *self.queue):
            if row:
                row.say("")
        self.queue = None
        self.finish("Stopped. ")

    def news(self, outcome):
        if outcome.numbers:
            numbers, fixes, fall = outcome.numbers, outcome.numbers["fixes"], outcome.numbers.get("drop")
            dropped = f"Form drops from rep {fall['from_rep']}. " if fall else ""
            self.row.say(f"{numbers['average']:.0f} points, {len(numbers['reps'])} reps. "
                         f"{dropped}"
                         f"{fixes[0] if fixes else 'Nothing to fix.'}", tone(numbers["average"]))

    def end(self, outcome, code, stopped):
        self.news(outcome)
        if stopped:
            self.stopped()
            return
        if code:
            self.row.refuse(outcome.problem)
        else:
            self.row.outcome = outcome
            self.row.report("\n".join(outcome.report))
        self.next()

    def finish(self, start=""):
        """One line about the whole workout."""
        for row in self.rows:
            row.options, row.wrong = None, False
        self.busy(False)
        self.count()
        self.look()
        scored = [row.outcome.numbers for row in self.last if row.outcome and row.outcome.numbers]
        said = f"{start}{len(scored)} set{'' if len(scored) == 1 else 's'} scored"
        if scored:
            said += f", {sum(n['average'] for n in scored) / len(scored):.0f} points on average"
        missed = len(self.last) - len(scored)
        said += f", {missed} not scored." if missed else "."
        shared = workout.shared_fix([_lost(n) for n in scored])
        if shared:
            said += (f" Across the workout, work on this first: {shared[0]}. It cost points in {shared[1]} of "
                     f"{len(scored)} sets.")
        self.win.say(said)

    def busy(self, yes):
        yes = yes or self.queue is not None  # also between two sets
        for part in (self.folder, self.tick, self.clip_tick):
            enable(part, not yes)
        for row in self.rows:
            row.enable(not yes or row.wrong)
        show(self.go, not yes)
        show(self.halt, yes)


def _lost(numbers):
    """Points lost per rep for each check."""
    out = {}
    for rep in numbers["reps"]:
        for check in rep["checks"].values():
            out[check["name"]] = out.get(check["name"], 0) + check["points_lost"] / len(numbers["reps"])
    return out


class SavedSet:
    """One set in the list for correcting and deleting."""

    def __init__(self, page, n, saved):
        self.page, self.id, self.asked = page, saved["id"], False
        box = self.box = plain(page.list)
        box.grid(row=n, column=0, sticky="ew", padx=16, pady=(12 if n == FIRST else 2, 2))
        box.columnconfigure(0, weight=1)
        text(box, f"{TITLES[saved['exercise']]}, {saved['score']:.0f} points, {saved['reps']} reps", 14, bold=True
             ).grid(row=0, column=0, sticky="w")
        text(box, saved["video"], 12, color=SOFT, wraplength=250).grid(row=1, column=0, sticky="w")
        kg = saved.get("weight")
        self.date = tk.StringVar(box, saved["when"][:10])
        self.weight = tk.StringVar(box, "" if kg is None else f"{kg:g}")
        for column, (variable, width) in enumerate(((self.date, 104), (self.weight, 60)), 1):
            entry(box, variable, width).grid(row=0, column=column, rowspan=2, padx=4)
        text(box, "kg", 13, color=SOFT).grid(row=0, column=3, rowspan=2, padx=(0, 8))
        self.keep = button(box, "Save", self.save, width=64)
        self.keep.grid(row=0, column=4, rowspan=2, padx=4)
        self.drop = button(box, "Delete", self.delete, width=84, text_color=BAD)
        self.drop.grid(row=0, column=5, rowspan=2, padx=(4, 0))

    def save(self):
        def change():
            day = read_day(self.date.get())
            if day is None:
                raise FormCoachError("Please type the date of the set, like 2026-12-28.")
            history.correct(self.id, day, history.kilos(self.weight.get()))
        self.page.change(change, "Saved.")

    def delete(self):
        if not self.asked:
            self.asked = True
            self.drop.configure(text="I'm sure")
            self.page.win.say("This takes the set out of your progress. Click again to delete it. The video stays.")
            return
        self.page.change(lambda: history.delete(self.id), "Deleted. To get it back, score the video again.")


class ProgressPage(Page):
    def __init__(self, win):
        super().__init__(win, "Progress")
        self.which = None
        self.exercise = menu(self.head, [ALL], self.choose_exercise, width=220)
        self.exercise.grid(row=0, column=1, padx=10)
        self.keep = button(self.head, "Save picture", self.save)
        self.keep.grid(row=0, column=2)
        self.edit = button(self.head, "", self.switch, width=110)
        self.edit.grid(row=0, column=3, padx=(10, 0))
        self.editing, self.sets, self.most = False, [], MANY
        self.list = ctk.CTkScrollableFrame(self.body, fg_color=CARD, corner_radius=14)
        self.list.grid(row=1, column=0, sticky="nsew")
        self.list.columnconfigure(0, weight=1)
        self.picture = ctk.CTkLabel(self.list, text="")
        self.picture.grid(row=0, column=0, sticky="w")
        self.words = text(self.list, "", 13, wraplength=740)
        self.words.grid(row=1, column=0, sticky="w", padx=36, pady=(0, 20))
        self.help = text(self.list, "Correct the date or the weight and press Save. Wrong exercise or person? Delete "
                         "the set and score the video again.", 13, color=SOFT, wraplength=640)
        self.help.grid(row=2, column=0, sticky="w", padx=16, pady=(14, 0))
        self.older = button(self.list, "Show older sets", self.more)

    def new_person(self):
        self.which, self.editing, self.most = None, False, MANY

    def switch(self):
        """Between looking at the progress and correcting it."""
        self.editing, self.most = not self.editing, MANY
        self.win.say("")
        self.refresh()

    def more(self):
        self.most += MANY
        self.refresh()

    def change(self, work, done):
        """Change the saved sets and show the result."""
        try:
            work()
        except (FormCoachError, OSError) as e:
            self.win.say(str(e))
            return
        self.refresh()
        self.win.say(done)

    def show_sets(self, entries):
        """The list for correcting, newest first. Without entries it goes away."""
        for row in self.sets:
            row.box.destroy()
        newest = entries[::-1][: self.most]
        self.sets = [SavedSet(self, n, entry) for n, entry in enumerate(newest, FIRST)]
        self.older.grid(row=FIRST + len(newest), column=0, pady=16)
        show(self.older, len(entries) > len(newest))
        for part in (self.picture, self.words):
            show(part, not entries)
        show(self.help, bool(entries))

    def choose_exercise(self, title):
        self.which = next((name for name, t in TITLES.items() if t == title), None)
        self.refresh()

    def refresh(self):
        person, sets, mine = self.win.person, [], []
        self.picture.configure(image=None)
        try:
            words = history.report(person, self.which)
            sets = chart.comparable(person, self.which)
            mine = [s for s in history.load() if s["person"] == person]
            names = dict.fromkeys(s["exercise"] for s in mine)
            self.exercise.configure(values=[ALL, *(TITLES[name] for name in names)])
        except FormCoachError as e:
            words = str(e)
            self.exercise.configure(values=[ALL])
        self.exercise.set(TITLES.get(self.which, ALL))
        if sets:
            light, dark = (chart.picture(person, self.which, dark=dark) for dark in (False, True))
            self.shown = ctk.CTkImage(light, dark, size=(light.width * 0.7, light.height * 0.7))
            self.picture.configure(image=self.shown)
        self.words.configure(text=words, font=fixed(13) if sets else font(13))
        mine = [s for s in mine if self.which in (None, s["exercise"])]
        self.editing = self.editing and bool(mine)
        self.edit.configure(text="Done" if self.editing else "Correct sets")
        self.show_sets(mine if self.editing else [])
        enable(self.edit, bool(mine))
        enable(self.keep, bool(sets))

    def save(self):
        path = filedialog.asksaveasfilename(parent=self.win.root, title="Save the picture", defaultextension=".png",
                                            initialfile="progress.png", filetypes=[("Picture", "*.png")])
        if path:
            self.save_to(Path(path))

    def save_to(self, path):
        try:
            target = free_name(path)
            chart.picture(self.win.person, self.which).save(target)
        except (FormCoachError, OSError, ValueError) as e:
            self.win.say(f"I could not save the picture. {e}")
            return
        self.win.say(f"Picture saved: {target}")


class CardPage(Page):
    """What to fix in the exercises of today, to take along on a phone."""

    def __init__(self, win):
        super().__init__(win, "Gym card")
        self.ticks, self.left_out = {}, set()  # left_out: exercises whose tick was taken away
        self.copy = button(self.head, "Copy as text", self.copy_text)
        self.copy.grid(row=0, column=1, padx=10)
        self.keep = button(self.head, "Save picture", self.save, main=True)
        self.keep.grid(row=0, column=2)
        page = plain(self.body)
        page.grid(row=1, column=0, sticky="nsew")
        page.columnconfigure(1, weight=1)
        page.rowconfigure(0, weight=1)
        side = card(page)
        side.grid(row=0, column=0, sticky="ns", padx=(0, 16))
        text(side, "What are you training?", 14, bold=True).grid(row=0, padx=18, pady=(16, 4), sticky="w")
        text(side, "The card shows what to fix from your latest set of each.", 12, color=SOFT,
             wraplength=200).grid(row=1, padx=18, sticky="w")
        self.list = plain(side)
        self.list.grid(row=2, padx=18, pady=(8, 0), sticky="w")
        self.every = button(side, "", self.all_or_none, height=30)
        self.every.grid(row=3, padx=18, pady=16, sticky="w")
        self.view = ctk.CTkScrollableFrame(page, fg_color=CARD, corner_radius=14)
        self.view.grid(row=0, column=1, sticky="nsew")
        self.view.columnconfigure(0, weight=1)
        self.picture = ctk.CTkLabel(self.view, text="")
        self.picture.grid(row=0, column=0)
        self.words = text(self.view, "", 14, color=SOFT, wraplength=380)
        self.words.grid(row=1, column=0, pady=60)

    def new_person(self):
        self.left_out = set()

    def refresh(self):
        self.problem = ""
        try:
            names = [one.exercise for one in gym.cards(self.win.person)]
        except FormCoachError as e:
            names, self.problem = [], str(e)
        for part in self.list.winfo_children():
            part.destroy()
        self.ticks = {}
        for n, name in enumerate(sorted(names, key=TITLES.get)):
            self.ticks[name] = tk.BooleanVar(self.list, name not in self.left_out)
            box = tick(self.list, TITLES[name], self.ticks[name])
            box.configure(command=self.draw)
            box.grid(row=n, sticky="w", pady=5)
        self.draw()

    def chosen(self):
        return [name for name, on in self.ticks.items() if on.get()]

    def all_or_none(self):
        yes = not self.chosen()
        for on in self.ticks.values():
            on.set(yes)
        self.draw()

    def draw(self):
        """Show the card for the ticks as they are now."""
        chosen = self.chosen()
        self.left_out = set(self.ticks) - set(chosen)
        self.made = gym.cards(self.win.person, chosen) if chosen else []
        self.picture.configure(image=None)
        if self.made:
            light, dark = (gym.picture(self.made, self.win.person, dark=dark) for dark in (False, True))
            self.shown = ctk.CTkImage(light, dark, size=(light.width * 0.5, light.height * 0.5))
            self.picture.configure(image=self.shown)
        self.words.configure(text=self.problem or ("Tick the exercises you are going to train." if self.ticks else
                                                   "No sets saved yet. Score a video first."))
        self.every.configure(text="Tick none" if chosen else "Tick all")
        show(self.picture, bool(self.made))
        show(self.words, not self.made)
        show(self.every, bool(self.ticks))
        for part in (self.copy, self.keep):
            enable(part, bool(self.made))

    def copy_text(self):
        root = self.win.root
        root.clipboard_clear()
        root.clipboard_append(gym.as_text(self.made, self.win.person))
        self.win.say("Copied. Paste it into a message to yourself or a note.")

    def save(self):
        path = filedialog.asksaveasfilename(parent=self.win.root, title="Save the gym card", defaultextension=".png",
                                            initialfile="gym_card.png", filetypes=[("Picture", "*.png")])
        if path:
            self.save_to(Path(path))

    def save_to(self, path):
        try:
            target = free_name(path)
            gym.picture(self.made, self.win.person).save(target)
        except (FormCoachError, OSError, ValueError) as e:
            self.win.say(f"I could not save the picture. {e}")
            return
        self.win.say(f"Picture saved: {target}. Send it to your phone.")
