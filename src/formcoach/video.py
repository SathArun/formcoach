"""Reading, checking and writing video files."""

import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np

from . import FormCoachError

FASTEST = 480  # frames per second; a browser may write 1000, which only means that times are in milliseconds
FULL = "Writing the video failed. Is the disk full?"


@dataclass(frozen=True)
class Info:
    frames: int
    fps: float
    width: int
    height: int


def open_video(path):
    path = Path(path)
    if not path.is_file():
        raise FormCoachError(f"Video not found: {path}")
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
    cap.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)  # phones store upright clips sideways plus a rotation mark
    if not cap.isOpened():
        raise FormCoachError(f"I could not open {path.name} as a video.")
    return cap


def probe(path):
    """Size as seen when upright, real frame rate and frame count."""
    cap = open_video(path)
    ok, picture = cap.read()
    fps, frames = cap.get(cv2.CAP_PROP_FPS), int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()
    if ok and not (frames > 0 and 0 < fps <= FASTEST):
        frames, fps = _count(path, Path(path).stat().st_mtime_ns)
    if not ok or not fps > 0:
        raise FormCoachError(f"I could not open {Path(path).name} as a video.")
    return Info(frames, fps, picture.shape[1], picture.shape[0])


@lru_cache(maxsize=16)
def _count(path, _changed):
    """Frames and frame rate of a video that does not say them itself, like one recorded by a browser."""
    cap, times = open_video(path), []
    while cap.grab():
        times.append(cap.get(cv2.CAP_PROP_POS_MSEC) / 1000)
    cap.release()
    took = times[-1] - times[0] if times else 0
    return len(times), (len(times) - 1) / took if took > 0 else 0


def read_frames(path, first, last):
    """Yield (index, picture). Frames are counted from the start, because seeking is not exact."""
    cap = open_video(path)
    try:
        for _ in range(first):
            if not cap.grab():
                return
        for i in range(first, last):
            ok, picture = cap.read()
            if not ok:
                return
            yield i, picture
    finally:
        cap.release()


def chunks(frames, workers, least=150):
    size = max(least, -(-frames // max(1, workers)))
    return [(a, min(frames, a + size)) for a in range(0, frames, size)]


def shaking(path, first=0, last=None, person=None, samples=12):
    """How far the background moved during the set, as a share of the picture width.

    `person` is the box (left, top, right, bottom) to ignore, in pixels.
    """
    info = probe(path)
    last = min(last or info.frames, info.frames)
    wanted = set(np.linspace(first, last - 1, samples).astype(int).tolist())
    cap = open_video(path)
    base = points = None
    most = 0.0
    for i in range(last):
        if i not in wanted:
            if not cap.grab():
                break
            continue
        ok, picture = cap.read()
        if not ok:
            break
        gray = cv2.cvtColor(cv2.resize(picture, (480, round(480 * info.height / info.width))), cv2.COLOR_BGR2GRAY)
        if base is None:
            mask = np.full(gray.shape, 255, np.uint8)
            if person is not None:
                left, top, right, bottom = (int(v * 480 / info.width) for v in person)
                near = 16  # the point tracker looks this far around each point
                mask[max(0, top - near) : max(0, bottom + near), max(0, left - near) : max(0, right + near)] = 0
            base, points = gray, cv2.goodFeaturesToTrack(gray, 300, 0.01, 8, mask=mask)
            if points is None:
                break
            continue
        moved, found, _ = cv2.calcOpticalFlowPyrLK(base, gray, points, None, winSize=(31, 31), maxLevel=4)
        found = found.ravel() == 1
        if found.sum() >= 20:
            shift = np.median((moved - points).reshape(-1, 2)[found], axis=0)
            most = max(most, float(np.linalg.norm(shift)) / 480)
    cap.release()
    return most


def free_name(path):
    """The path itself, or path_v2, _v3... so nothing is ever overwritten."""
    path, k = Path(path), 2
    out = path
    while out.exists():
        out = path.with_name(f"{path.stem}_v{k}{path.suffix}")
        k += 1
    return out


def _ffmpeg(args):
    done = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", *map(str, args)],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace")
    return done.returncode == 0, done.stderr.strip()


@contextmanager
def writer(target, fps):
    """Gives a function that adds one picture to a silent video. The first picture sets the size."""
    pipe = None

    def write(picture):
        nonlocal pipe
        if pipe is None:
            h, w = picture.shape[:2]
            pipe = subprocess.Popen(
                [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
                 "-s", f"{w}x{h}", "-r", f"{fps}", "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                 "-threads", "2", "-pix_fmt", "yuv420p", "-video_track_timescale", "90000", str(target)],
                stdin=subprocess.PIPE)
        try:
            pipe.stdin.write(np.ascontiguousarray(picture))
        except OSError:  # it gave up
            raise FormCoachError(FULL) from None

    try:
        yield write
    finally:
        if pipe:
            with suppress(OSError):  # what could not be written shows in how it ends
                pipe.stdin.close()
            failed = pipe.wait()
    if pipe and failed:
        raise FormCoachError(FULL)


def _render_chunk(job):
    source, result, first, last, fps, target = job
    from .overlay import Overlay

    overlay = Overlay(result)
    with writer(target, fps) as write:
        for i, picture in read_frames(source, first, last):
            write(overlay.draw(picture, i))


def render(source, result, target, workers=4):
    """Draw the overlay on every frame and add the original sound."""
    info, target = probe(source), free_name(target)
    frames = len(result.height)
    with tempfile.TemporaryDirectory(prefix="formcoach_") as tmp:
        parts = [Path(tmp) / f"part_{a:07d}.mp4" for a, _ in chunks(frames, workers)]
        jobs = [(source, result, a, b, info.fps, p) for (a, b), p in zip(chunks(frames, workers), parts)]
        run_jobs(_render_chunk, jobs, workers)
        listing = Path(tmp) / "parts.txt"
        listing.write_text("".join(f"file '{p.name}'\n" for p in parts if p.exists()), encoding="utf-8")
        final = Path(tmp) / "final.mp4"
        head = ["-f", "concat", "-safe", "0", "-i", listing, "-i", source,
                "-map", "0:v:0", "-map", "1:a:0?", "-c:v", "copy"]
        tail = ["-map_metadata", "-1", "-movflags", "+faststart", final]  # no location or phone details in the copy
        ok, _ = _ffmpeg([*head, "-c:a", "copy", *tail])
        if not ok:  # sound format that MP4 cannot hold
            ok, why = _ffmpeg([*head, "-c:a", "aac", "-b:a", "192k", *tail])
            if not ok:
                raise FormCoachError(f"Joining the video failed: {why[-300:]}")
        try:
            shutil.copyfile(final, target)
        except OSError as e:
            target.unlink(missing_ok=True)  # half a video helps nobody
            raise FormCoachError(f"{FULL} ({e})") from e
    return target


def run_jobs(work, jobs, workers):
    if workers <= 1 or len(jobs) == 1:
        return [work(j) for j in jobs]
    with ProcessPoolExecutor(min(workers, len(jobs))) as pool:
        return list(pool.map(work, jobs))


def safe_stem(path):
    return re.sub(r"[^\w\- ]+", "_", Path(path).stem)
