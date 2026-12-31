"""Find the rep from which form drops and stays lower."""

from dataclasses import dataclass

import numpy as np

from .scoring import points

FEWEST = 8  # with fewer full reps, luck and a real drop look the same
EACH_SIDE = 2  # one bad rep is not a drop
LEAST = 4  # points
CHANCE = 0.05  # how often a set without a real drop may look like one
SHUFFLES = 2000


@dataclass
class Drop:
    rep: int  # counted from 1
    points: float  # how much lower the average score is from this rep on
    key: str  # the check behind most of it
    before: float  # its average value before and after
    after: float


def _compare(sets):
    """For each row of scores and each place to split it: how clear the drop is, and how big."""
    n = sets.shape[1]
    k = np.arange(EACH_SIDE, n - EACH_SIDE + 1)
    sums, squares = np.cumsum(sets, 1), np.cumsum(sets**2, 1)
    before, after = sums[:, k - 1] / k, (sums[:, -1:] - sums[:, k - 1]) / (n - k)
    spread = np.maximum(0, squares[:, -1:] - k * before**2 - (n - k) * after**2) / (n - 2)
    # The 0.25 keeps tiny differences between nearly identical reps from looking clear.
    return (before - after) / np.sqrt((spread + 0.25) * (1 / k + 1 / (n - k))), before - after


def turning_point(scores):
    """Index of the first rep of a lasting drop, or None.

    The scores are shuffled many times: a drop counts only if a random order rarely shows one as clear.
    """
    scores = np.asarray(scores, float)
    if len(scores) < FEWEST:
        return None
    clear, size = (x[0] for x in _compare(scores[None]))
    best = int(clear.argmax())
    if size[best] < LEAST:
        return None
    # A fixed seed, so the same set always gets the same answer.
    shuffled = np.random.default_rng(0).permuted(np.tile(scores, (SHUFFLES, 1)), axis=1)
    as_clear = (_compare(shuffled)[0].max(1) >= clear[best] - 1e-9).sum()
    return best + EACH_SIDE if (1 + as_clear) / (SHUFFLES + 1) <= CHANCE else None


def _lost(values, limit):
    """Points each rep loses on one check. One that could not be measured counts as average: hidden is not good."""
    known = [points(v, limit) for v in values if v is not None] or [0]  # never measured: says nothing about a drop
    return np.array([np.mean(known) if v is None else points(v, limit) for v in values], float)


def drop(result):
    """Where form drops in this set and which check is behind it, or None. Cut-off reps are left out."""
    full = [(number, rep) for number, rep in enumerate(result.reps, 1) if not rep.partial]
    lost = {key: _lost([rep.values[key] for _, rep in full], limit) for key, limit in result.limits.items()}
    total = sum(lost.values())
    at = turning_point(100 - total)
    if at is None:
        return None
    more = {key: x[at:].mean() - x[:at].mean() for key, x in lost.items()}
    key = max(more, key=more.get)
    average = lambda reps: float(np.mean([r.values[key] for _, r in reps if r.values[key] is not None]))
    return Drop(full[at][0], float(total[at:].mean() - total[:at].mean()), key, average(full[:at]), average(full[at:]))
