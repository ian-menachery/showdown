"""Approximate postflop advice with 2 or more opponents (DECISIONS 67).

The heads-up equity heuristic extended to k opponents: no solver, no claim to be good strategy.
"""

from __future__ import annotations

import time
from collections.abc import Sequence

from showdown.equity.cards import Combo
from showdown.equity.multiway_range import multiway_equity
from showdown.live.advisor import BET_FRACTION, CALL_MARGIN, Suggestion

BET_MARGIN = 0.10
"""Bet when equity beats the fair share, 1 / (k + 1), by this much (0.60 heads-up)."""
STREETS = {3: "flop", 4: "turn", 5: "river"}


def bet_threshold(opponents: int) -> float:
    return 1 / (opponents + 1) + BET_MARGIN


def advise_multiway(
    hero: Combo,
    board: Sequence[int],
    ranges: Sequence[Sequence[Combo]],
    *,
    pot_bb: float,
    to_call_bb: float,
    samples: int = 5_000,
    seed: int = 0,
    label: str = "",
) -> Suggestion:
    k = len(ranges)
    if k < 2:
        raise ValueError("multiway advice needs at least 2 opponents")
    if len(board) not in STREETS:
        raise ValueError("multiway advice is postflop: the board needs 3, 4 or 5 cards")
    started = time.perf_counter()
    estimate = multiway_equity(hero, ranges, board, samples=samples, seed=seed)
    street = STREETS[len(board)]
    size = None
    if to_call_bb > 0:
        threshold = to_call_bb / (pot_bb + to_call_bb) + CALL_MARGIN
        action = "call" if estimate.equity >= threshold else "fold"
    else:
        threshold = bet_threshold(k)
        if estimate.equity >= threshold:
            action, size = "bet", round(pot_bb * BET_FRACTION[street], 2)
        else:
            action = "check"
    return Suggestion(
        street=street,
        action=action,
        size_bb=size,
        equity=estimate.equity,
        se=estimate.se,
        threshold=threshold,
        notes=(f"approximate: equity against {k} opponents, no solve",),
        source=f"equity heuristic, approximate, not GTO; {k + 1} players",
        villain_range=label,
        elapsed_ms=(time.perf_counter() - started) * 1000,
    )
