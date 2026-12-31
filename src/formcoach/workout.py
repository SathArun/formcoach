"""Score every video in a folder and sum up the workout."""

import re
from collections import defaultdict

from . import FormCoachError, history
from .exercises import EXERCISES
from .fade import drop
from .precheck import WrongView
from .report import fixes

VIDEOS = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}
MADE_HERE = re.compile(r"_(coached|best_worst)(_v\d+)?$")
# Only ever a suggestion: the person confirms the exercise of every video.
HINTS = {"pressangle": "press-angle", "anglepress": "press-angle", "angledpress": "press-angle",
         "standingpress": "press-standing", "overheadpress": "press-standing", "ohp": "press-standing",
         "militarypress": "press-standing", "pullup": "pullup", "chinup": "pullup",
         "curlfront": "curl-front", "frontcurl": "curl-front", "curl": "curl", "pushup": "pushup", "pressup": "pushup",
         "tricep": "triceps", "rdl": "rdl", "romanian": "rdl", "press": "press", "row": "row"}
SURE = [(("goblet",), "squat-goblet"), (("incline", "row"), "row-incline"),
        (("chest", "support", "row"), "row-incline"), (("incline", "press"), "press-incline"),
        (("incline", "bench"), "press-incline")]  # names with all these words, looked at before OTHER
OTHER = ("bench", "leg", "chest")  # exercises formcoach does not know, with a familiar word in the name


def videos(folder):
    if not folder.is_dir():
        raise FormCoachError(f"This is not a folder: {folder}")
    found = sorted((f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in VIDEOS
                    and not MADE_HERE.search(f.stem)), key=lambda f: f.name.lower())
    if not found:
        raise FormCoachError(f"No videos found in {folder}.")
    return found


def suggest(name):
    """The exercise a file name seems to say, or None."""
    letters = re.sub("[^a-z]", "", name.rsplit(".", 1)[0].lower())
    for words, exercise in SURE:
        if all(word in letters for word in words):
            return exercise
    if any(word in letters for word in OTHER):
        return None
    return next((exercise for word, exercise in HINTS.items() if word in letters), None)


def ask(found, person, say):
    """Ask for the exercise of every video before the slow part starts. Returns [(video, exercise, weight)]."""
    names = list(EXERCISES)
    say(f"{len(found)} video{'s' if len(found) > 1 else ''} found. Which exercise is each one? Type a name or number, "
        "or s to skip. Then give the weight in kg: for dumbbells, the weight of one.")
    say("  " + "  ".join(f"{n} {name}" for n, name in enumerate(names, 1)))
    out = []
    for video in found:
        done, hint = history.scored_as(video, person), suggest(video.name)
        note = (f" (already scored as {done}; Enter = skip)" if done else f" (Enter = {hint})" if hint else "")
        exercise = _answer(f"{video.name}{note}: ", None if done else hint, bool(done), say)
        if exercise:
            out.append((video, exercise, _weight("  Weight in kg (Enter = leave out): ", say)))
    return out


def _weight(question, say):
    while True:
        try:
            return history.kilos(input(question))
        except EOFError:
            return None
        except FormCoachError as e:
            say(str(e))


def _answer(question, default, may_skip, say):
    """The exercise typed, or None to skip. Enter means `default`, or skip if there is none and `may_skip`."""
    names = list(EXERCISES)
    while True:
        try:
            answer = input(question).strip().lower()
        except EOFError:
            raise FormCoachError("I need to ask which exercise each video is. Run this in a terminal where you can "
                                 "type.") from None
        if not answer:
            answer = default or ("s" if may_skip else "")
        elif answer.isdecimal() and 1 <= int(answer) <= len(names):
            answer = names[int(answer) - 1]
        if answer == "s":
            return None
        if answer in EXERCISES:
            return answer
        say(f"Please type one of: {', '.join(names)}, or s to skip.")


def check(jobs, view, say):
    """Look at every camera angle while the person is still here to correct an answer."""
    say("\nChecking the camera angles...")
    good, problems = [], []
    for video, exercise, weight in jobs:
        while exercise:
            try:
                for note in view(video, exercise):
                    say(f"{video.name}: {note}")
                good.append((video, exercise, weight))
                break
            except WrongView as e:
                say(f"{video.name}: {e}")
                exercise, problem = _answer("Another exercise, or Enter to leave this video out: ", None, True, say), e
            except Exception as e:  # also what nobody expected, or all answers would be lost
                exercise, problem = None, e
        else:
            problems.append((video.name, problem))
    return good, problems


def score_all(jobs, score, say):
    """Score each (video, exercise, weight). A problem with one video does not stop the others."""
    results, problems = [], []
    for n, (video, exercise, weight) in enumerate(jobs, 1):
        say(f"\n[{n}/{len(jobs)}] {video.name} ({exercise})")
        try:
            results.append((video.name, score(video, exercise, weight)))
        except Exception as e:  # also what nobody expected, like a worker that ran out of memory
            say(f"Not scored: {e}")
            problems.append((video.name, e))
    return results, problems


def shared_fix(sets):
    """The check to work on across sets, as (name, in how many sets), or None if no check was off twice.

    `sets` has {check name: points lost per rep} for each set. Per rep, so a long set does not count more.
    """
    total, seen = defaultdict(float), defaultdict(int)
    for lost in sets:
        for name, points in lost.items():
            if points:
                total[name] += points
                seen[name] += 1
    shared = [name for name in total if seen[name] > 1]
    if not shared:
        return None
    worst = max(shared, key=total.get)
    return worst, seen[worst]


def summary(results, problems):
    lines = ["", "WORKOUT SUMMARY", ""]
    if results:
        wide = max(len(name) for name, _ in results) + 2
        lines.append(f"{'Video':<{wide}}{'Exercise':<12}{'Reps':<6}{'Score':<7}{'Form drops':<13}Fix first")
    sets = []
    for name, result in results:
        todo, fall = fixes(result, most=len(result.limits)), drop(result)
        lines.append(f"{name:<{wide}}{result.exercise:<12}{len(result.reps):<6}{result.average:<7.0f}"
                     f"{f'from rep {fall.rep}' if fall else '-':<13}"
                     f"{todo[0].advice if todo else 'Nothing'}")
        sets.append({fix.name: fix.lost / len(result.reps) for fix in todo})
    shared = shared_fix(sets)
    if shared:
        lines += ["", f"Across the workout, work on this first: {shared[0]}. "
                      f"It cost points in {shared[1]} of {len(results)} sets."]
    if problems:
        lines += ["", *(f"Not scored: {name}. {why}" for name, why in problems)]
    return "\n".join(lines)
