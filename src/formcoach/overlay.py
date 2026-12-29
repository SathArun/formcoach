"""Draw the skeleton, good-form outline, side panel and coaching line on a frame."""

from functools import lru_cache
from importlib.resources import files

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .exercises import EXERCISES
from .pose import ANKLE, EAR, ELBOW, HEEL, HIP, INDEX, KNEE, NOSE, SHOULDER, TOE, WRIST
from .scoring import grade, score

LONG_SIDE = 1280  # frames are resized to this, so text has the same size on every phone
PANEL = 560
TITLE_ROOM = 290  # the rest of the line is for the rep counter
COLORS = {0: (70, 220, 110), 1: (255, 160, 40), 2: (255, 75, 165), None: (150, 155, 165)}  # RGB
MARKS = {0: "✓", 1: "~", 2: "✗", None: "·"}
WHITE, GRAY, DARK = (240, 242, 245), (170, 175, 185), (110, 115, 125)
# Which limbs show the color of each check.
LIMBS = {
    "curl": {"bottom": "arm", "top": "arm", "pinned": "upper", "swing": "torso", "shoulder": "torso",
             "squeeze": "fore", "lowering": "fore"},
    "row": {"bottom": "arm", "top": "arm", "hip": "fore", "torso": "torso", "hips": "leg", "squeeze": "upper",
            "lowering": "fore"},
    "pushup": {"depth": "arm", "lockout": "arm", "body": "body", "hips": "torso", "head": "neck", "lowering": "fore"},
    "rdl": {"hinge": "torso", "knee": "leg", "midfoot": "fore", "head": "neck", "lockout": "torso", "lean": "torso",
            "lowering": "fore"},
    "press": {"lockout": "arm", "depth": "fore", "stack": "upper", "pad": "torso", "lowering": "fore"},
    "press-angle": {"lockout": "arm", "depth": "fore", "forearm": "fore", "torso": "torso", "lowering": "fore"},
    "press-standing": {"lockout": "arm", "midfoot": "fore", "stack": "upper", "lean": "torso", "lowering": "fore"},
    "pullup": {"hang": "arm", "top": "arm", "height": "upper", "swing": "torso", "squeeze": "fore", "lowering": "fore"},
    "triceps": {"stretch": "arm", "lockout": "arm", "upper_arm": "upper", "torso": "torso", "squeeze": "fore",
                "lowering": "fore"},
    "squat-goblet": {"depth": "leg", "chest": "torso", "heels": "leg", "midfoot": "fore", "lockout": "leg",
                     "lowering": "leg"},
    "row-incline": {"bottom": "arm", "top": "arm", "elbow": "upper", "chest": "torso", "squeeze": "upper",
                    "lowering": "fore"},
    "press-incline": {"lockout": "arm", "depth": "fore", "stack": "upper", "forearm": "fore", "hips": "torso",
                      "pad": "torso",
                      "lowering": "fore"},
    "curl-front": {"reach": "fore", "flare": "upper", "level": "fore", "lean": "torso", "shoulder": "torso",
                   "squeeze": "fore", "lowering": "fore"},
}
BONES = [(EAR, SHOULDER, ("neck",)), (SHOULDER, HIP, ("torso", "body")), (HIP, KNEE, ("leg", "body")),
         (KNEE, ANKLE, ("leg", "body")), (ANKLE, HEEL, ("leg", "body")), (HEEL, TOE, ("leg", "body")),
         (ANKLE, TOE, ("leg", "body")), (SHOULDER, ELBOW, ("arm", "upper")), (ELBOW, WRIST, ("arm", "fore")),
         (WRIST, INDEX, ("arm", "fore")), (NOSE, EAR, ())]
FAR_BONES = [(12, 14), (14, 16), (12, 24), (24, 26), (26, 28), (28, 30), (30, 32), (28, 32), (11, 12), (23, 24)]
JOINTS = (SHOULDER, ELBOW, WRIST, HIP, KNEE, ANKLE, HEEL, TOE, EAR)
# What to coach first in each phase.
ORDER = {
    "curl": {"lift": ["swing", "pinned", "shoulder", "top"], "turn": ["squeeze", "top"],
             "lowering": ["lowering", "swing", "bottom"]},
    "row": {"lift": ["torso", "hips", "squeeze"], "turn": ["squeeze", "top", "hip"],
            "lowering": ["lowering", "bottom", "squeeze"]},
    "pushup": {"lowering": ["lowering", "hips", "body", "head"], "turn": ["depth", "hips", "head", "lowering"],
               "lift": ["lockout", "hips", "body", "head"]},
    "rdl": {"lowering": ["lowering", "knee", "midfoot", "head"], "turn": ["knee", "hinge", "head"],
            "lift": ["knee", "lowering", "midfoot", "head", "lockout", "lean"]},
    "press": {"lowering": ["lowering", "pad", "stack"], "turn": ["pad", "depth", "lowering"],
              "lift": ["pad", "lockout", "stack"]},
    "press-angle": {"lowering": ["lowering", "torso", "forearm"], "turn": ["depth", "forearm", "lowering"],
                    "lift": ["lockout", "torso", "forearm"]},
    "press-standing": {"lift": ["lean", "lockout", "stack"], "turn": ["lockout", "stack", "midfoot", "lean"],
                       "lowering": ["lowering", "lean", "lockout"]},
    "pullup": {"lift": ["swing", "hang", "top"], "turn": ["top", "height", "squeeze"],
               "lowering": ["lowering", "swing", "hang"]},
    "triceps": {"lowering": ["lowering", "upper_arm", "stretch"], "turn": ["stretch", "upper_arm", "lowering"],
                "lift": ["lockout", "upper_arm", "torso", "squeeze", "lowering"]},
    "squat-goblet": {"lowering": ["lowering", "chest", "heels", "midfoot"], "turn": ["depth", "chest", "heels"],
                     "lift": ["chest", "heels", "midfoot", "lockout", "depth"]},
    "row-incline": {"lift": ["chest", "squeeze", "elbow"], "turn": ["squeeze", "elbow", "top"],
                    "lowering": ["lowering", "bottom", "squeeze"]},
    "press-incline": {"lowering": ["lowering", "pad", "forearm"],
                      "turn": ["depth", "forearm", "hips", "pad", "lowering"],
                      "lift": ["hips", "pad", "lockout", "stack"]},
    "curl-front": {"lift": ["flare", "level", "lean", "shoulder", "squeeze"], "turn": ["squeeze", "reach", "level"],
                   "lowering": ["lowering", "flare", "squeeze", "level"]},
}


@lru_cache(None)
def font(size, bold=True):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    with files("formcoach").joinpath("fonts", name).open("rb") as f:
        return ImageFont.truetype(f, size)


@lru_cache(4096)
def text_width(text, size, bold=True):
    return font(size, bold).getlength(text)


class Pen:
    """Writes down what to draw on one part of the frame, and only draws it when it differs from the frame before.

    Most of the panel stays the same from one frame to the next, and drawing it is the slow part.
    """

    def __init__(self, left, top, right, bottom):
        self.box, self.todo, self.done, self.image = (left, top, right, bottom), [], None, None

    def add(self, shape, where, *args, **kw):
        """`shape` is a method of ImageDraw, `where` is in pixels of the whole frame."""
        self.todo.append((shape, where, args, tuple(kw.items())))

    def _paint(self, picture):
        left, top = self.box[:2]
        page = Image.fromarray(cv2.cvtColor(picture, cv2.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(page)
        for shape, where, args, kw in self.todo:
            moved = tuple(v - (top if n % 2 else left) for n, v in enumerate(where))
            getattr(draw, shape)(moved, *args, **dict(kw))
        return cv2.cvtColor(np.asarray(page), cv2.COLOR_RGB2BGR)

    def put(self, canvas, blank=None):
        """Draw on the canvas: over `blank` if that never changes, else over what is there now."""
        left, top, right, bottom = self.box
        here = np.s_[top:bottom, left:right]
        if blank is None:
            if self.todo:
                canvas[here] = self._paint(canvas[here])
        elif self.todo != self.done:
            self.image = canvas[here] = self._paint(blank[here])
            self.done = self.todo
        self.todo = []


def color_of(score):
    return COLORS[0 if score >= 90 else 1 if score >= 75 else 2]


def up(deg):
    return np.array([np.sin(np.radians(deg)), -np.cos(np.radians(deg))])


class Overlay:
    def __init__(self, result):
        self.r, body = result, result.body
        self.k = LONG_SIDE / max(body.width, body.height)
        self.w, self.h = (int(round(x * self.k / 2)) * 2 for x in (body.width, body.height))
        self.tall = self.h > 1.15 * self.w
        self.band = 110 if self.tall else 84
        self.H = max(self.h + self.band, 1390 if self.tall else 804)
        self.H += self.H % 2
        self.blank = np.full((self.H, self.w + PANEL, 3), (26, 20, 18), np.uint8)
        self.canvas = self.blank.copy()  # used again for every frame
        x, y = self.w + 24, self.band
        self.right = right = self.w + PANEL - 24
        self.chart = left, top, wide, tall = (x, y + (430 if self.tall else 236), right - x, 170 if self.tall else 108)
        end = self.w + PANEL
        chips = y + (228 if self.tall else 180)
        self.parts = {"banner": Pen(0, 0, end, y + 1), "header": Pen(self.w, y + 1, end, chips),
                      "chips": Pen(self.w, chips, end, top),
                      "checks": Pen(self.w, top + tall + 6, end, self.H)}
        self.over_chart = Pen(left, top, left + wide, top + 34)
        self.over_picture = Pen(0, y + self.h - 50, self.w, y + self.h)
        self.points = body.points * self.k
        self.move = EXERCISES[result.exercise]
        self.lowers_first = self.move.lowers_first
        used = slice(result.first, result.last)
        gap = lambda i, j, q=50: np.nanpercentile(np.linalg.norm(
            self.points[used, i] - self.points[used, j], axis=1), q)
        self.size = dict(shin=gap(KNEE, ANKLE), thigh=gap(HIP, KNEE), torso=gap(SHOULDER, HIP),
                         upper=gap(SHOULDER, ELBOW, 85), fore=gap(ELBOW, WRIST, 85), neck=gap(EAR, SHOULDER))
        self.top = max(1.0, np.nanpercentile(result.height[used], 99.5))
        self.finish = result.reps[-1].after

    # What is known at a moment -------------------------------------------------

    def rep_at(self, i):
        started = [k for k, rep in enumerate(self.r.reps) if i >= rep.start]
        return started[-1] if started else None

    def phase(self, rep, i):
        before, after = ("lowering", "lift") if self.lowers_first else ("lift", "lowering")
        if i < rep.turn_in:
            return before
        if i <= rep.turn_out:
            return "turn"
        return after if i <= rep.end else "rest"

    def known(self, rep, i):
        """Checks whose value can already be told, without looking ahead."""
        out = {}
        for key, limit in self.r.limits.items():
            if rep.values[key] is None:
                continue
            if i >= rep.ready[key]:
                out[key] = (rep.values[key], rep.grades[key])
            elif key in rep.live:
                value = float(rep.live[key][i - rep.start])
                if not np.isnan(value):
                    out[key] = (value, grade(value, limit))
        return out

    def live_score(self, now):
        return score({key: value for key, (value, _) in now.items()}, self.r.limits)

    def cue(self, k, i):
        if k is None:
            return "Get set", None
        rep = self.r.reps[k]
        phase = self.phase(rep, i)
        now = self.known(rep, i)
        last = self.r.reps[k - 1] if k else None
        for wanted in (2, 1):
            for key in ORDER[self.r.exercise]["lift" if phase == "rest" else phase]:
                if key not in self.r.limits:
                    continue
                value, g = now.get(key) or ((last.values[key], last.grades[key]) if last else (None, None))
                if g == wanted:
                    return self.r.limits[key].advice(value), g
        return "Good, keep it like that", 0

    # Drawing on the person --------------------------------------------------------

    def _spot(self, xy):
        xy = np.asarray(xy, float)
        x = self.w - xy[0] if self.r.body.flipped else xy[0]
        return int(round(x)), int(round(xy[1]))

    def _good_form(self, rep, i):
        """Good form at this moment of the rep, built from the person's own limb lengths.

        Returns (lines, head), where a line is (from, to, width as a share of the torso length).
        """
        p, s, start, angles = self.points[i], self.size, self.points[rep.start], self.r.body.angles
        e, ex = angles["elbow"][i], self.r.exercise
        if np.isnan(p[SHOULDER]).any() or np.isnan(start[SHOULDER]).any() or np.isnan(e):
            return None
        if self.move.both_arms:
            return self._good_pullup(start, p) if ex == "pullup" else self._good_from_front(start, i)
        hip, shoulder, knee, ankle, head = (start[j] for j in (HIP, SHOULDER, KNEE, ANKLE, EAR))
        if ex == "curl":
            knee = ankle + (start[KNEE] - ankle) / np.linalg.norm(start[KNEE] - ankle) * s["shin"]
            hip = knee + up(0) * s["thigh"]
            shoulder = hip + up(0) * s["torso"]
            t = np.clip((158 - e) / (158 - 50), 0, 1)
            elbow = shoulder + up(180) * s["upper"]
            wrist = elbow + up(190 + 125 * t) * s["fore"]
            head = shoulder + up(-12) * s["neck"]
        elif ex == "row":
            t = np.clip((162 - e) / (162 - 75), 0, 1)
            elbow = shoulder + up(180 - 100 * t) * s["upper"]
            wrist = elbow + up(180 - 5 * t) * s["fore"]
        elif ex == "row-incline":
            t = np.clip((162 - e) / (162 - 75), 0, 1)
            elbow = shoulder + up(180 - 80 * t) * s["upper"]
            wrist = elbow + up(180) * s["fore"]
        elif ex == "squat-goblet":
            t = np.clip((172 - angles["knee"][i]) / (172 - 75), 0, 1)
            knee = ankle + up(-28 * t) * s["shin"]
            hip = knee + up(90 * t) * s["thigh"]
            shoulder = hip + up(-28 * t) * s["torso"]
            elbow = shoulder + up(195 - 28 * t) * s["upper"]
            wrist = elbow + up(-25 - 10 * t) * s["fore"]
            head = shoulder + up(-12 * t - 5) * s["neck"]
        elif ex == "press-incline":
            t = np.clip(1 - self.r.height[i] / self.top, 0, 1)
            out = up(-110 * t) * s["upper"]
            elbow = shoulder + [out[0] * 0.35, out[1]]  # from the side the elbow points at the camera
            wrist = elbow + up(0) * s["fore"]
        elif ex == "rdl":
            t = np.clip(-angles["torso"][i] / 60, 0, 1)
            knee = ankle + (start[KNEE] - ankle) / np.linalg.norm(start[KNEE] - ankle) * s["shin"]
            hip = knee + up(34 * t) * s["thigh"]
            shoulder = hip + up(-63 * t) * s["torso"]
            arm = s["upper"] + s["fore"]
            foot = (start[HEEL, 0] + start[TOE, 0]) / 2
            hang = 180 - np.degrees(np.arcsin(np.clip((foot - shoulder[0]) / arm, -0.6, 0.6)))
            elbow = shoulder + up(hang) * s["upper"]
            wrist = elbow + up(hang) * s["fore"]
            head = shoulder + up(-63 * t - 12) * s["neck"]
        elif ex == "press":
            lean = angles["torso"][rep.start] if self.r.bench is None else self.r.bench
            if self.r.bench is not None:  # hips slide back until the whole back is on the pad
                arch = max(0, angles["torso"][rep.start] - lean)
                hip = hip + [np.sin(np.radians(arch)) * s["torso"] * 0.6, 0]
            shoulder = hip + up(lean) * s["torso"]
            t = np.clip(1 - self.r.height[i] / self.top, 0, 1)
            out = up(-100 * t) * s["upper"]
            elbow = shoulder + [out[0] * 0.35, out[1]]  # from the side the elbow points at the camera
            wrist = elbow + up(0) * s["fore"]
            head = shoulder + up(lean - 8) * s["neck"]
        elif ex == "press-standing":
            hip = ankle + up(0) * (s["shin"] + s["thigh"])
            knee, shoulder = ankle + up(0) * s["shin"], hip + up(0) * s["torso"]
            high = np.clip(2 * self.r.height[i] / self.top - 1, -1, 1)  # -1: upper arm hangs down, 1: points up
            ahead = 0.5 * np.sqrt(1 - high**2)  # the elbows also point sideways, so they look closer
            elbow = shoulder - np.array([ahead, high]) * s["upper"]
            wrist = elbow + up(0) * s["fore"]
            head = shoulder + up(0) * s["neck"]
        elif ex == "triceps":
            t = np.clip((172 - e) / (172 - 75), 0, 1)
            elbow = shoulder + up(0) * s["upper"]
            wrist = elbow + up(105 * t) * s["fore"]
        else:
            ankle, shoulder, elbow, wrist = (p[j] for j in (ANKLE, SHOULDER, ELBOW, WRIST))
            line, whole = ankle - shoulder, s["torso"] + s["thigh"] + s["shin"]
            hip = shoulder + line * s["torso"] / whole
            knee = shoulder + line * (s["torso"] + s["thigh"]) / whole
            head = shoulder - line / np.linalg.norm(line) * s["neck"]
        return [(shoulder, hip, 0.42), (hip, knee, 0.3), (knee, ankle, 0.2), (shoulder, elbow, 0.2),
                (elbow, wrist, 0.15), (shoulder, head, 0.2)], head

    def _good_pullup(self, start, now):
        """The body as it hung at the start of the rep, straight below its hands, at the height it has now."""
        middle = lambda at, j: (at[j] + at[j + 1]) / 2
        body = start + [0, middle(now, SHOULDER)[1] - middle(start, SHOULDER)[1]]
        s, chest = self.size, middle(body, SHOULDER)
        lines = [(chest, middle(body, HIP), 0.42), (chest, middle(body, EAR), 0.2),
                 (body[SHOULDER], body[SHOULDER + 1], 0.2)]
        for k in (0, 1):
            shoulder, hip, knee, ankle, wrist = (*(body[j + k] for j in (SHOULDER, HIP, KNEE, ANKLE)), start[WRIST + k])
            line = wrist - shoulder
            reach = max(1.0, np.linalg.norm(line))
            fold = np.degrees(np.arccos(np.clip(
                (s["upper"]**2 + reach**2 - s["fore"]**2) / (2 * s["upper"] * reach), -1, 1)))
            outward = np.sign(shoulder[0] - chest[0])
            elbow = shoulder + up(np.degrees(np.arctan2(line[0], -line[1])) + outward * fold) * s["upper"]
            lines += [(shoulder, hip, 0.2), (hip, knee, 0.24), (knee, ankle, 0.17), (shoulder, elbow, 0.2),
                      (elbow, wrist, 0.15)]
        return lines, middle(body, EAR)

    def _good_from_front(self, start, i):
        middle = lambda j: (start[j] + start[j + 1]) / 2
        t, s = np.clip(self.r.height[i] / self.top, 0, 1), self.size
        wide = min(1, abs(start[SHOULDER, 0] - start[SHOULDER + 1, 0]) / (0.65 * s["torso"]))
        lines = [(middle(SHOULDER), middle(HIP), 0.42), (middle(SHOULDER), middle(EAR), 0.2),
                 (start[SHOULDER], start[SHOULDER + 1], 0.2)]
        for k in (0, 1):
            joints = (SHOULDER, ELBOW, WRIST, HIP, KNEE, ANKLE)
            shoulder, elbow, wrist, hip, knee, ankle = (start[j + k] for j in joints)
            if self.r.exercise == "press-angle":
                out = up(110 * (1 - t)) * s["upper"]  # sideways the arm looks shorter, as the shoulders do
                side = np.sign(shoulder[0] - middle(SHOULDER)[0]) * wide
                elbow = shoulder + [out[0] * side, out[1]]
                lines += [(shoulder, hip, 0.2), (hip, knee, 0.24), (knee, ankle, 0.17), (shoulder, elbow, 0.2),
                          (elbow, elbow + up(0) * s["fore"], 0.15)]
                continue
            hand = elbow + [wrist[0] - elbow[0], np.cos(np.pi * t) * np.linalg.norm(wrist - elbow)]
            lines += [(shoulder, hip, 0.2), (hip, knee, 0.24), (knee, ankle, 0.17), (shoulder, elbow, 0.2),
                      (elbow, hand, 0.15)]
        return lines, middle(EAR)

    def outline_mask(self, shape, rep, i):
        """White where a body in good form would be."""
        mask = np.zeros(shape, np.uint8)
        form = self._good_form(rep, i)
        if form is None:
            return mask
        lines, head = form
        wide = lambda f: max(3, int(f * self.size["torso"]))
        for a, b, f in lines:
            if not (np.isnan(a).any() or np.isnan(b).any()):
                cv2.line(mask, self._spot(a), self._spot(b), 255, wide(f))
        if not np.isnan(head).any():
            cv2.circle(mask, self._spot(head), wide(0.2), 255, -1)
        return mask

    def _outline(self, picture, rep, i):
        edges, _ = cv2.findContours(self.outline_mask(picture.shape[:2], rep, i), cv2.RETR_EXTERNAL,
                                    cv2.CHAIN_APPROX_NONE)
        if not edges:
            return
        x, y, w, h = cv2.boundingRect(np.concatenate(edges))
        left, top = max(0, x - 4), max(0, y - 4)  # only this part changes; the line is 3 wide
        part = picture[top : y + h + 4, left : x + w + 4]
        drawn = part.copy()
        cv2.drawContours(drawn, edges, -1, (255, 255, 255), 3, cv2.LINE_AA, offset=(-left, -top))
        cv2.addWeighted(drawn, 0.5, part, 0.5, 0, part)

    def _skeleton(self, picture, i, now):
        p = self.points[i]
        if np.isnan(p[NOSE, 0]) or self.r.body.seen[i] < 0.3:
            return False
        limb = {}
        for key, (_, g) in now.items():
            name = LIMBS[self.r.exercise][key]
            limb[name] = max(g or 0, limb.get(name, 0))
        for a, b in FAR_BONES:
            cv2.line(picture, self._spot(p[a]), self._spot(p[b]), (170, 170, 170), 1, cv2.LINE_AA)
        bones, joints = BONES, JOINTS
        if self.move.both_arms:  # both sides are equally close to the camera
            both = [x for x in BONES if EAR not in x[:2]]
            bones = both + [(a + 1, b + 1, names) for a, b, names in both]
            joints = [j + k for j in JOINTS if j != EAR for k in (0, 1)]
        for a, b, names in bones:
            g = max((limb[n] for n in names if n in limb), default=None)
            color = (235, 235, 235) if g is None else COLORS[g][::-1]
            cv2.line(picture, self._spot(p[a]), self._spot(p[b]), (0, 0, 0), 8, cv2.LINE_AA)
            cv2.line(picture, self._spot(p[a]), self._spot(p[b]), color, 5, cv2.LINE_AA)
        for j in range(33):
            if j in joints:
                cv2.circle(picture, self._spot(p[j]), 7, (0, 0, 0), -1, cv2.LINE_AA)
                cv2.circle(picture, self._spot(p[j]), 5, (255, 255, 255), -1, cv2.LINE_AA)
            else:
                cv2.circle(picture, self._spot(p[j]), 2, (200, 200, 200), -1)
        return True

    # The whole frame ----------------------------------------------------------------

    def _fit(self, picture):
        shrink = cv2.INTER_AREA if self.k < 1 else cv2.INTER_LINEAR
        return cv2.resize(picture, (self.w, self.h), interpolation=shrink)

    def person(self, picture, i, k):
        """Only the picture with the outline and skeleton, as part of rep number k."""
        picture, i, rep = self._fit(picture), min(i, len(self.points) - 1), self.r.reps[k]
        inside = rep.start <= i <= rep.end
        if inside:
            self._outline(picture, rep, i)
        self._skeleton(picture, i, self.known(rep, min(i, rep.end)) if i >= rep.start else {})
        return picture

    def draw(self, picture, i):
        r, reps = self.r, self.r.reps
        i = min(i, len(self.points) - 1)
        picture = self._fit(picture)
        k, done = self.rep_at(i), i > self.finish
        active = k is not None and not done
        rep = reps[k] if active else None
        now = self.known(rep, i) if active else {}
        if active:
            self._outline(picture, rep, i)
        tracked = self._skeleton(picture, i, now)

        canvas = self.canvas
        canvas[self.band + 1 : self.band + self.h, : self.w] = picture[1:]  # the banner covers the first row
        x, y, right, chart = self.w + 24, self.band, self.right, self.chart
        strip = np.s_[chart[1] : chart[1] + chart[3] + 6, self.w :]  # the line can stick out of its box a little
        canvas[strip] = self.blank[strip]
        self._chart(canvas, chart, i, done)

        if done:
            line, g = f"Set done. Average score {r.average:.0f}/100", None
        elif active:
            line, g = self.cue(k, i)
        else:
            line, g = "Get set", None
        self.pen = self.parts["banner"]
        self._banner(line, g)
        self.pen = self.parts["header"]
        self._header(x, right, y, i, k, rep, now, done)
        self.pen = self.parts["chips"]
        self._chips(x, right, y, i, k, active)
        self.pen = self.over_chart
        self._text(chart[0] + 8, chart[1] + 3, f"{self.move.follows} height", 19, GRAY, False)
        if active and not np.isnan(r.height[i]):
            self._text(right - 8, chart[1] + 3, f"{r.height[i]:.0f} cm", 20, at="ra")
        self.pen = self.parts["checks"]
        self._checks(x, right, chart[1] + chart[3] + 14, now, reps[k - 1] if active and k else None, done)
        self.pen = self.over_picture
        if not tracked and not done:
            self._text(20, self.band + self.h - 46, "Not tracked: not fully visible", 24)
        for part in self.parts.values():
            part.put(canvas, self.blank)
        self.over_chart.put(canvas)
        self.over_picture.put(canvas)
        return canvas.copy()

    def _text(self, x, y, text, size, color=WHITE, bold=True, at="la", fit=None):
        while fit and size > 12 and text_width(text, size, bold) > fit:
            size -= 1
        self.pen.add("text", (x, y), text, font=font(size, bold), fill=color, anchor=at)

    def _banner(self, line, g):
        width = self.w + PANEL
        self.pen.add("rectangle", (0, 0, width, self.band), fill=(30, 33, 40))
        self.pen.add("rectangle", (0, 0, 14, self.band), fill=COLORS[g])
        self._text(36, self.band / 2, line, 48, WHITE if g is None else COLORS[g], at="lm", fit=width - 60)

    def _header(self, x, right, y, i, k, rep, now, done):
        reps = self.r.reps
        self._text(x, y + 14, self.move.short or self.move.title, 32, fit=TITLE_ROOM)
        if rep:
            self._text(right, y + 14, f"REP {k + 1}/{len(reps)}", 32, at="ra")
            total = self.live_score(now)
            hold = self.move.hold.upper()
            turn, rest = ("BOTTOM", hold) if self.lowers_first else (hold, "BOTTOM")
            name = {"lift": "LIFT", "lowering": "LOWERING", "turn": turn, "rest": rest}[self.phase(rep, i)]
        else:
            total, name = (round(self.r.average), "SET DONE") if done else (None, "GET SET")
        big = 108 if self.tall else 74
        shown, color = ("--", COLORS[None]) if total is None else (str(total), color_of(total))
        self._text(x, y + 56, shown, big, color)
        self._text(x + 4, y + (190 if self.tall else 146), "AVERAGE" if done else "LIVE SCORE", 20, GRAY)
        self._text(right, y + 64, name, 30, (120, 200, 255), at="ra")
        speed = self.r.speed[i]
        self._text(right, y + 104, "-- m/s" if not rep or np.isnan(speed) else f"{abs(speed):.2f} m/s",
                   42 if self.tall else 36, at="ra")
        self._text(right, y + (164 if self.tall else 150), f"{self.move.follows.upper()} SPEED", 20, GRAY, at="ra")

    def _chips(self, x, right, y, i, k, active):
        """Every rep score. Long sets show the rows around the current rep."""
        reps = self.r.reps
        per, tall = (6 if self.tall else 8), (78 if self.tall else 50)
        rows = 2 if self.tall else 1
        row = (k or 0) // per
        first = max(0, min(row - rows + 1, (len(reps) - 1) // per - rows + 1)) * per
        wide, y = (right - x + 8) / per, y + (232 if self.tall else 182)
        for n, j in enumerate(range(first, min(len(reps), first + rows * per))):
            rep, known = reps[j], i >= reps[j].end
            left, top = x + n % per * wide, y + n // per * tall
            self.pen.add("rounded_rectangle", (left, top, left + wide - 8, top + tall - 10), 10, fill=(44, 48, 58),
                         outline=(255, 255, 255) if active and j == k else None, width=3)
            text = f"{rep.score}{'*' if rep.partial else ''}" if known else "-"
            color, middle = color_of(rep.score) if known else DARK, left + wide / 2 - 4
            if self.tall:
                self._text(middle, top + 4, f"rep {j + 1}", 17, GRAY, False, "ma")
                self._text(middle, top + 45, text, 28, color, at="mm", fit=wide - 14)
            else:
                self._text(middle, top + tall / 2 - 6, text, 24, color, at="mm", fit=wide - 14)

    def _chart(self, canvas, box, i, done):
        x, y, w, h = box
        cv2.rectangle(canvas, (x, y), (x + w, y + h), (44, 36, 32), -1)
        fps, heights = self.r.body.fps, self.r.height
        begin = max(0, i - int(8 * fps))
        across = lambda f: int(x + (f - begin) / (10 * fps) * w)
        level = lambda v: int(y + h - 10 - np.clip(v / self.top, -0.03, 1.05) * (h - 46))
        for rep in self.r.reps:
            if begin <= rep.turn <= i:
                cv2.line(canvas, (across(rep.turn), y + 4), (across(rep.turn), y + h - 4), (80, 70, 64), 1)
        shown = [f for f in range(max(begin, self.r.first), min(i, self.r.last - 1) + 1) if not np.isnan(heights[f])]
        if len(shown) > 1:
            line = np.array([(across(f), level(heights[f])) for f in shown], np.int32)
            cv2.polylines(canvas, [line], False, (240, 190, 90), 3, cv2.LINE_AA)
            if shown[-1] == i and not done:
                cv2.circle(canvas, tuple(int(v) for v in line[-1]), 7, (255, 255, 255), -1, cv2.LINE_AA)

    def _checks(self, x, right, y, now, last, done):
        limits, reps = self.r.limits, self.r.reps
        each = (self.H - y - 34) / len(limits)
        big = self.tall
        for key, limit in limits.items():
            middle, faded, shown = y + each / 2, False, now.get(key)
            if done:
                values = [rep.values[key] for rep in reps if rep.values[key] is not None]
                shown = (np.mean(values), grade(np.mean(values), limit)) if values else None
            elif shown is None and last and last.values[key] is not None:
                shown, faded = (last.values[key], last.grades[key]), True
            g = shown[1] if shown else None
            color = tuple(int(c * 0.5 + 14) for c in COLORS[g]) if faded else COLORS[g]
            value = limit.show(shown[0]) if shown else ""
            room = right - x - 48 - text_width(value, 36 if big else 30)
            self._text(x + 14, middle, MARKS[g], 30 if big else 25, color, at="mm")
            self._text(x + 38, middle - (13 if big else 10), limit.name, 26 if big else 22,
                       (140, 145, 155) if faded else WHITE, at="lm", fit=room)
            self._text(x + 38, middle + (17 if big else 14), f"aim {limit.aim}" + ("   (last rep)" if faded else ""),
                       19 if big else 16, COLORS[None], False, "lm")
            self._text(right, middle, value, 36 if big else 30, color, at="rm")
            y += each
        left = x
        for g, name in ((0, "good"), (1, "slightly off"), (2, "bad")):
            self.pen.add("ellipse", (left, self.H - 25, left + 12, self.H - 13), fill=COLORS[g])
            self._text(left + 18, self.H - 30, name, 16, GRAY, False)
            left += 34 + text_width(name, 16, False)
        self._text(left, self.H - 30, "white outline = good form", 16, GRAY, False, fit=right - left)
