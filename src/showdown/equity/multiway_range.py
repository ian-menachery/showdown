"""Seeded Monte Carlo equity for one hero against several opponents at once (DECISIONS 67).

Each sample draws one combo per opponent from that opponent's range, with no card used twice, then a
uniform runout. The hero scores their share of the pot: 1 for the best hand alone, 1/n when n hands tie
for best, 0 otherwise. Ranges are unweighted lists of combos.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence

from showdown.equity.cards import Combo
from showdown.equity.evaluator import EVAL7_CARDS, evaluate_eval7
from showdown.equity.montecarlo import Estimate

_TRIES = 200


def multiway_equity(
    hero: Combo,
    ranges: Sequence[Sequence[Combo]],
    board: Sequence[int] = (),
    *,
    samples: int = 5_000,
    seed: int = 0,
) -> Estimate:
    if samples < 2:
        raise ValueError("need at least 2 samples for a standard error")
    board = tuple(board)
    known = {*hero, *board}
    if len(known) != 2 + len(board) or len(board) > 5:
        raise ValueError("bad hero cards or board")
    live = [[c for c in r if not (set(c) & known)] for r in ranges]
    if not live or any(not r for r in live):
        raise ValueError("an opponent has no possible combo on this board")

    rng = random.Random(seed)
    E = EVAL7_CARDS
    ev = evaluate_eval7
    need = 5 - len(board)
    b = [E[c] for c in board]
    deck = [c for c in range(52) if c not in known]
    total = total_sq = 0.0
    done = attempts = 0
    while done < samples:
        attempts += 1
        if attempts > _TRIES * samples:
            raise ValueError("the opponents' ranges leave almost no valid deal")
        picks = [r[rng.randrange(len(r))] for r in live]
        dead = {c for pick in picks for c in pick}
        if len(dead) != 2 * len(picks) or dead & known:
            continue
        dead |= known
        run = [c for c in rng.sample(deck, need + 2 * len(picks)) if c not in dead][:need]
        full = b + [E[c] for c in run]
        mine = ev([E[hero[0]], E[hero[1]], *full])
        theirs = [ev([E[c[0]], E[c[1]], *full]) for c in picks]
        best = max(theirs)
        score = 0.0 if mine < best else 1.0 / (1 + theirs.count(mine)) if mine == best else 1.0
        total += score
        total_sq += score * score
        done += 1
    mean = total / samples
    variance = max(0.0, (total_sq - samples * mean * mean) / (samples - 1))
    return Estimate(mean, math.sqrt(variance / samples), samples)
