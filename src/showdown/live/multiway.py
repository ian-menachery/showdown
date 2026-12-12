"""Approximate postflop advice with 2 or more opponents (DECISIONS 67), and the tracker's advice
in a 3 to 6 handed hand (DECISIONS 77).

The heads-up equity heuristic extended to k opponents: no solver, no claim to be good strategy.
"""

from __future__ import annotations

import functools
import time
from collections.abc import Sequence

from showdown import sixmax as S
from showdown.equity.cards import Combo
from showdown.equity.multiway_range import multiway_equity
from showdown.live.advisor import BET_FRACTION, CALL_MARGIN, Suggestion, top_range
from showdown.live.hand import Decision
from showdown.live.spot import SpotError

BET_MARGIN = 0.10
"""Bet when equity beats the fair share, 1 / (k + 1), by this much (0.60 heads-up)."""
STREETS = {3: "flop", 4: "turn", 5: "river"}
SIXMAX_SAMPLES = 10_000
"""As the `/live` six-max section asks the engine."""
TOP = 50.0
"""Each opponent's range postflop: the `/live` default."""
DEPTH = (60.0, 150.0)
OPEN_RANGE = (2.0, 3.5)
"""Gate W's rules (DECISIONS 58, 63), as `sixmax_review.classify` applies them."""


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


@functools.cache
def _types() -> dict:
    return S.load_types()


def sixmax_spot(d: Decision, starting_bb: dict[str, float], blinds_ok: bool):
    """Ian's first preflop decision as a six-max engine spot, or a SpotError with the cause."""
    before = [m for m in d.history if m.street == "preflop"]
    if any(m.seat == d.seat for m in before):
        raise SpotError("only the first preflop decision is in the six-max engine")
    if not blinds_ok:
        raise SpotError("blinds: the six-max engine needs blinds of 1:2")
    others = [v for s, v in starting_bb.items() if s != d.seat]
    effective = min(starting_bb[d.seat], max(others))
    if not DEPTH[0] - 1e-9 <= effective <= DEPTH[1] + 1e-9:
        raise SpotError("stack depth: the six-max engine needs 60 to 150 bb")
    seat = d.seat.upper()
    raises = [i for i, m in enumerate(before) if m.kind == "raise"]
    if raises:
        first = raises[0]
        if len(raises) > 1 or any(m.kind == "call" for m in before[:first]):
            raise SpotError("raised before you")
        if any(m.kind == "call" for m in before[first + 1 :]):
            raise SpotError("open called before you")
        size = before[first].to_bb
        if not OPEN_RANGE[0] - 1e-9 <= size <= OPEN_RANGE[1] + 1e-9:
            raise SpotError("open size: the six-max engine takes opens of 2 to 3.5 bb")
        opener = S.opener(before[first].seat.upper(), "standard", types=_types())
        bucket = 3.0 if size >= 2.75 - 1e-9 else 2.5
        return S.OpenSpot(seat, opener, bucket, 0.0), S.compose(
            "standard", "standard", types=_types()
        )
    if seat == "BB" and any(m.seat == "sb" and m.kind == "call" for m in before):
        raise SpotError("the SB completed")
    calls = [m for m in before if m.kind == "call" and m.seat not in ("sb", "bb")]
    if any(m.added_bb < 1 - 1e-9 for m in calls):
        raise SpotError("short all-in before you")
    if len(calls) > S.MAX_LIMPERS[seat]:
        raise SpotError("too many limpers")
    profile = S.compose("standard", "standard", types=_types()).for_seat(seat)
    return S.Spot(seat, len(calls), 0.0), profile


def tracked(
    d: Decision,
    *,
    players: int,
    opponents: int,
    starting_bb: dict[str, float],
    blinds_ok: bool,
    matrix,
) -> Suggestion:
    """Advice at Ian's turn in a 3 to 6 handed hand (DECISIONS 77), or a SpotError saying why
    there is none."""
    started = time.perf_counter()
    if d.street == "preflop":
        spot, profile = sixmax_spot(d, starting_bb, blinds_ok)
        answer = S.answer(spot, profile, d.hole, samples=SIXMAX_SAMPLES, seed=0)
        return Suggestion(
            street="preflop",
            action=answer.best,
            evs={a: round(float(e), 2) for a, e in zip(answer.actions, answer.ev, strict=True)},
            notes=(f"{answer.tier}: against standard types; seats counted from the button",),
            source=f"six-max engine, approximate; {players} players",
            elapsed_ms=(time.perf_counter() - started) * 1000,
        )
    if opponents < 2:
        raise SpotError("one opponent left: heads-up after a 3+ handed deal is not modelled")
    return advise_multiway(
        d.hole,
        d.board,
        [top_range(TOP, matrix)] * opponents,
        pot_bb=d.pot_bb,
        to_call_bb=d.to_call_bb,
        label=f"{opponents} opponents, each top {TOP:g}%",
    )
