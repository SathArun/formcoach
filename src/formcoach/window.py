"""A simple window: drop in a video, pick the exercise, press Start."""

import os
import subprocess
import sys
import time
from pathlib import Path

from . import FormCoachError, settings
from .analysis import check_height
from .exercises import EXERCISES
from .job import Job, command
from .workout import VIDEOS, suggest

TRIES = 6  # on Windows, Tk now and then fails to read one of its own files, and the next try works
SAVED = "Video saved: "  # how the command announces the finished video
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


def show_file(path):
    """Open a file or folder with whatever the computer uses for it."""
    if os.name == "nt":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


class Window:
    def __init__(self, start_job=Job):
        import tkinter as tk
        from tkinter import ttk

        self.start_job, self.job, self.video, self.made, self.began = start_job, None, None, None, 0
        self.stage = ""
        self.root = root = _root()
        root.title("formcoach")
        root.minsize(620, 560)
        root.protocol("WM_DELETE_WINDOW", self.close)
        page = ttk.Frame(root, padding=16)
        page.pack(fill="both", expand=True)
        page.columnconfigure(1, weight=1)

        self.drop = ttk.Button(page, command=self.choose, text=self._invitation())
        self.drop.grid(row=0, columnspan=3, sticky="ew", ipady=22)
        self.hint = ttk.Label(page)
        self.hint.grid(row=1, columnspan=3, sticky="w", pady=(4, 10))

        self.label, self.height, self.bench = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.coached = tk.BooleanVar(value=True)
        ttk.Label(page, text="Exercise").grid(row=2, sticky="w", padx=(0, 12))
        self.exercise = ttk.Combobox(page, textvariable=self.label, values=list(LABELS), state="readonly")
        self.exercise.grid(row=2, column=1, columnspan=2, sticky="ew", pady=3)
        self.exercise.bind("<<ComboboxSelected>>", lambda _: self.show_bench())
        ttk.Label(page, text="Your height").grid(row=3, sticky="w", padx=(0, 12))
        self.height_box = ttk.Entry(page, textvariable=self.height, width=8)
        self.height_box.grid(row=3, column=1, sticky="w", pady=3)
        ttk.Label(page, text="cm").grid(row=3, column=1, sticky="w", padx=(80, 0))
        self.bench_row = [ttk.Label(page, text="Bench angle"), ttk.Entry(page, textvariable=self.bench, width=8),
                          ttk.Label(page, text="degrees back from upright (empty = not known)")]
        self.bench_row[0].grid(row=4, sticky="w", padx=(0, 12))
        self.bench_row[1].grid(row=4, column=1, sticky="w", pady=3)
        self.bench_row[2].grid(row=4, column=1, sticky="w", padx=(80, 0))
        self.tick = ttk.Checkbutton(page, variable=self.coached, text="Make the coached video (takes longer)")
        self.tick.grid(row=5, column=1, columnspan=2, sticky="w", pady=1)

        buttons = ttk.Frame(page)
        buttons.grid(row=7, columnspan=3, sticky="ew", pady=(12, 6))
        self.go = ttk.Button(buttons, text="Start", command=self.start)
        self.halt = ttk.Button(buttons, text="Stop", command=self.stop)
        self.play = ttk.Button(buttons, text="Open video", command=lambda: self.show(self.made))
        self.folder = ttk.Button(buttons, text="Open folder", command=lambda: self.show(self.made.parent))
        for button in (self.go, self.halt, self.play, self.folder):
            button.pack(side="left", padx=(0, 8))
        self.bar = ttk.Progressbar(page, mode="indeterminate")
        self.bar.grid(row=8, columnspan=3, sticky="ew")
        self.status = ttk.Label(page, wraplength=580)
        self.status.grid(row=9, columnspan=3, sticky="w", pady=6)
        self.report = tk.Text(page, height=16, wrap="word", state="disabled", font="TkFixedFont", relief="flat",
                              padx=10, pady=8)
        self.report.grid(row=10, columnspan=3, sticky="nsew")
        scroll = ttk.Scrollbar(page, command=self.report.yview)
        scroll.grid(row=10, column=3, sticky="ns")
        self.report["yscrollcommand"] = scroll.set
        page.rowconfigure(10, weight=1)

        self.fill_in()
        self.show_bench()
        self.buttons()

    def _invitation(self):
        if not hasattr(self.root, "drop_target_register"):
            return "Choose a video..."
        from tkinterdnd2 import DND_FILES

        self.root.drop_target_register(DND_FILES)
        self.root.dnd_bind("<<Drop>>", lambda event: self.dropped(self.root.tk.splitlist(event.data)))
        return "Drop a video here, or click to choose one"

    def fill_in(self):
        """The remembered height and bench angle."""
        try:
            saved = settings.load("me")
        except FormCoachError as e:
            self.say(str(e))
            return
        self.height.set(f"{saved['height']:g}" if "height" in saved else "")
        self.bench.set(f"{saved['bench']:g}" if "bench" in saved else "")

    def show_bench(self):
        for part in self.bench_row:
            if LABELS.get(self.label.get()) == "press":
                part.grid()
            else:
                part.grid_remove()

    def choose(self):
        from tkinter import filedialog

        kinds = [("Videos", " ".join(f"*{end} *{end.upper()}" for end in sorted(VIDEOS))), ("All files", "*")]
        path = filedialog.askopenfilename(parent=self.root, title="Choose a video", filetypes=kinds)
        if path:
            self.pick(path)

    def dropped(self, paths):
        if self.job:
            return
        if len(paths) != 1 or not Path(paths[0]).is_file():
            self.say("Drop one video at a time. For a whole folder, use the command: formcoach workout FOLDER")
            return
        self.pick(paths[0])

    def pick(self, path):
        self.video, self.made = Path(path), None
        self.drop["text"] = self.video.name
        self.label.set("")  # a new video may show another exercise, so it is always asked
        guess = suggest(self.video.name)
        title = next((label for label, name in LABELS.items() if name == guess), None)
        self.hint["text"] = f"The file name suggests: {title}. Is that right? Pick the exercise below." if title else ""
        self.show_bench()
        self.write("")
        self.say("")
        self.buttons()

    def start(self):
        try:
            video, exercise, height, bench = read_form(self.video, self.label.get(), self.height.get(),
                                                       self.bench.get())
        except FormCoachError as e:
            self.say(str(e))
            return
        self.made = None
        self.write("")
        self.stage, self.began = "Starting...", time.monotonic()
        self.job = self.start_job(command(video, exercise, height, bench, self.coached.get()))
        self.bar.start(15)
        self.buttons()
        self.listen()

    def stop(self):
        if self.job:
            self.say("Stopping...")
            self.root.update_idletasks()
            self.job.stop()

    def listen(self):
        """Pass on what the command says, until it ends."""
        while not self.job.events.empty():
            kind, what = self.job.events.get()
            if kind == "end":
                self.finish(what)
                return
            if kind == "report":
                self.write(what + "\n", add=True)
            elif what.startswith(SAVED):
                self.made = Path(what[len(SAVED):])
            elif what.startswith("Note: "):
                self.write(what + "\n", add=True)
            elif what.strip():
                self.stage = what
        gone = int(time.monotonic() - self.began)
        self.say(f"{self.stage}  ({gone // 60}:{gone % 60:02d})")
        self.root.after(150, self.listen)

    def finish(self, code):
        stopped, self.job = self.job.stopped, None
        self.bar.stop()
        if stopped:
            self.made = None
            self.say("Stopped.")
        elif code:
            self.say(self.stage if self.stage.startswith("Error: ") else
                     f"Something went wrong. The last thing I heard was: {self.stage}")
        else:
            self.say(self.stage)
        self.buttons()

    def buttons(self):
        """Only what makes sense right now can be used."""
        def usable(part, yes):
            part.state(["!disabled" if yes else "disabled"])

        busy = self.job is not None
        for part in (self.go, self.drop, self.exercise, self.height_box, self.bench_row[1], self.tick):
            usable(part, not busy)
        usable(self.halt, busy)
        self.bar.grid() if busy else self.bar.grid_remove()
        for part in (self.play, self.folder):
            usable(part, not busy and self.made)

    def show(self, path):
        try:
            show_file(path)
        except OSError as e:
            self.say(f"I could not open {path}: {e}")

    def say(self, text):
        self.status["text"] = text

    def write(self, text, add=False):
        self.report["state"] = "normal"
        if not add:
            self.report.delete("1.0", "end")
        self.report.insert("end", text)
        self.report["state"] = "disabled"

    def close(self):
        self.stop()
        self.root.destroy()


def _root():
    """The empty window, able to take dropped files where the computer supports it."""
    import tkinter as tk

    if os.name == "nt":  # without this, text is blurry on screens with scaling
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except OSError:
            pass
    for left in range(TRIES - 1, -1, -1):
        try:
            try:
                from tkinterdnd2 import TkinterDnD

                return TkinterDnD.Tk()
            except (ImportError, RuntimeError):
                return tk.Tk()
        except tk.TclError as e:
            if not left or "display" in str(e):  # no screen: trying again will not help
                raise
            time.sleep(0.1)


def open_window():
    try:
        import tkinter as tk
    except ImportError:
        raise FormCoachError("This Python has no window support (tkinter). Install it, or use the command: "
                             "formcoach VIDEO --exercise NAME --height CM") from None
    try:
        window = Window()
    except tk.TclError as e:
        raise FormCoachError(f"I could not open a window here ({e}).") from None
    window.root.mainloop()
