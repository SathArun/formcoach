"""Run the formcoach command in the background, so a window can show how it is going and stop it."""

import os
import queue
import signal
import subprocess
import sys
import tempfile
import threading

WINDOWS = os.name == "nt"


def command(video, exercise, height, bench=None, coached=True):
    """The options for scoring one video. `bench` None means the angle is not known."""
    out = [str(video), "--exercise", exercise, "--height", f"{height:g}"]
    if exercise == "press":
        out += ["--bench", "off" if bench is None else f"{bench:g}"]
    if not coached:
        out.append("--no-video")
    return out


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
