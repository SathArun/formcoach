"""A short clip with the best and the worst rep of a set side by side."""

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .overlay import COLORS, GRAY, WHITE, Overlay, color_of, font
from .scoring import points
from .video import free_name, probe, read_frames, writer

HEAD, ROW, FOOT = 104, 62, 44
WIDEST, TALLEST = 800, 960  # of each half


def pick(result):
    """Indexes of the best and the worst full rep, or None if no two differ."""
    full = [k for k, rep in enumerate(result.reps) if not rep.partial]
    if not full:
        return None
    best, worst = (choose(full, key=lambda k: result.reps[k].score) for choose in (max, min))
    return (best, worst) if result.reps[best].score > result.reps[worst].score else None


def differences(result, best, worst, most=3):
    """The checks that cost the worst rep the most compared with the best one."""
    lost = lambda k, key: points(result.reps[k].values[key], result.limits[key])
    more = {key: lost(worst, key) - lost(best, key) for key in result.limits}
    return [key for key in sorted(more, key=lambda key: -more[key]) if more[key] >= 1][:most]


def schedule(first, second, fps):
    """(frame of the best rep, frame of the worst rep, slow motion?) for every frame of the clip.

    Both start together. The shorter one waits on its last frame. Then all of it again at half speed.
    """
    length = max(b - a for a, b in (first, second))
    wait = int(0.7 * fps)
    pair = lambda n: tuple(min(a + n, b - 1) for a, b in (first, second))
    fast = [(*pair(n), False) for n in range(length + wait)]
    slow = [(*pair(n // 2), True) for n in range(2 * length + wait)]
    return fast + slow


def _spans(result, chosen):
    """A little before and after each rep."""
    room = int(0.3 * result.body.fps)
    return [(max(0, result.reps[k].start - room), min(len(result.height), result.reps[k].end + room + 1))
            for k in chosen]


def clip(result, picture, fps):
    """Yield every frame. `picture(i)` gives the original frame i."""
    chosen = pick(result)
    overlay, keys = Overlay(result), differences(result, *chosen)
    scale = min(WIDEST / overlay.w, TALLEST / overlay.h, 1)
    w, h = (int(x * scale / 2) * 2 for x in (overlay.w, overlay.h))
    base = _page(result, chosen, keys, w, h)
    done = {}
    for a, b, slow in schedule(*_spans(result, chosen), fps):
        frame = base[slow].copy()
        for side, i in enumerate((a, b)):
            if done.get(side, (None,))[0] != i:
                person = overlay.person(picture(i), i, chosen[side])
                done[side] = i, cv2.resize(person, (w, h), interpolation=cv2.INTER_AREA)
            frame[HEAD : HEAD + h, side * (w + 4) : side * (w + 4) + w] = done[side][1]
        yield frame


def _page(result, chosen, keys, w, h):
    """Everything that does not move, for normal and slow speed."""
    out = []
    height = HEAD + h + ROW * max(1, len(keys)) + FOOT
    for speed in ("Normal speed", "Half speed"):
        page = Image.new("RGB", (2 * w + 4, height + height % 2), (18, 20, 26))
        pen = ImageDraw.Draw(page)
        text = lambda x, y, what, size, color=WHITE, at="mm", pen=pen: pen.text(
            (x, y), what, font=font(size), fill=color, anchor=at)
        for side, (k, name) in enumerate(zip(chosen, ("BEST", "WORST"))):
            rep, left = result.reps[k], side * (w + 4)
            text(left + 24, HEAD / 2, f"{name}: REP {k + 1}", 34, at="lm")
            text(left + w - 24, HEAD / 2, str(rep.score), 60, color_of(rep.score), "rm")
        for n, key in enumerate(keys):
            limit, y = result.limits[key], HEAD + h + ROW * (n + 0.5) + 6
            text(w, y - 10, limit.name, 26)
            text(w, y + 17, f"aim {limit.aim}", 17, GRAY)
            for side, k in enumerate(chosen):
                rep = result.reps[k]
                shown = "-" if rep.values[key] is None else limit.show(rep.values[key])
                x, at = (24, "lm") if side == 0 else (2 * w - 20, "rm")
                text(x, y, shown, 34, COLORS[rep.grades[key]], at)
        text(w, page.height - FOOT / 2, speed, 20, GRAY)
        out.append(np.asarray(page)[:, :, ::-1])
    return out


def make(source, result, target):
    """Write the clip next to the coached video. Returns its path, or None if there is nothing to compare."""
    chosen = pick(result)
    if chosen is None:
        return None
    packed = {}  # as JPEG, because raw frames would fill the memory
    spans = _spans(result, chosen)
    for i, picture in read_frames(source, 0, max(b for _, b in spans)):
        if any(a <= i < b for a, b in spans):
            packed[i] = cv2.imencode(".jpg", picture, [cv2.IMWRITE_JPEG_QUALITY, 95])[1]
    if not packed:
        return None
    fps, target = probe(source).fps, free_name(target)
    # The last frames of a video can be unreadable: show the nearest one that is not.
    nearest = lambda i: min(packed, key=lambda j: abs(j - i))
    with writer(target, fps) as write:
        for frame in clip(result, lambda i: cv2.imdecode(packed[nearest(i)], cv2.IMREAD_COLOR), fps):
            write(frame)
    return target
