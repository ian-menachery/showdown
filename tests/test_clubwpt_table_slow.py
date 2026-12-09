"""DECISIONS 72 (Gate CW3) bars 3 and 5, with the table-level defence: DECISIONS 70 bar (d)'s
sweeps (AA raises in every spot, the share opened rises UTG to BTN) and the plausible widths.
Spots, the default table and sample counts are Gate CW's (tests/test_clubwpt_format_slow.py)."""

from __future__ import annotations

import numpy as np
import pytest

from showdown import clubwpt as C
from showdown import sixmax as S
from showdown.equity.cards import class_index

pytestmark = pytest.mark.slow
F = S.CLUBWPT8
ANTE = 0.2
AA_SAMPLES = 2_000
CHART_SAMPLES = 4_000
OPENERS = ("UTG", "LJ", "HJ", "CO", "BTN")


@pytest.fixture(scope="module")
def pool() -> C.Pool:
    return C.load_pool()


@pytest.fixture(scope="module")
def shares(pool: C.Pool) -> dict[float, list[float]]:
    """Stack -> the share of hands opened unopened, UTG to BTN (reported in GATES.md)."""
    out = {}
    for stack in (50.0, 100.0):
        row = []
        for seat in OPENERS:
            spot = S.Spot(seat, 0, ANTE, fmt=F, stack=stack)
            chart = S.chart(spot, pool.default_profile(), samples=CHART_SAMPLES)
            opened = np.array([S.kind(a.best) == "raise" for a in chart])
            row.append(float((opened * S.CLASS_SIZES).sum() / 1326))
        out[stack] = row
        print(f"Gate CW3, reported: {stack:g} str, UTG to BTN opens {[round(x, 3) for x in row]}")
    return out


@pytest.mark.xfail(
    strict=True,
    reason="Gate CW3 bar 3 FAIL (GATES.md, 2026-12-09): AA calls an open in 4 of 81 spots at 50 (LJ "
    "vs UTG, CO vs LJ and HJ) and 15 at 100. Calling invites a squeeze it stacks off against. The "
    "bar is unchanged; strict, so a pass shows up.",
)
@pytest.mark.parametrize("stack", [50.0, 100.0])
def test_bar3_aa_raises_from_every_seat_in_every_spot(pool: C.Pool, stack: float) -> None:
    aa = class_index("AA")
    spots: list = [S.Spot(seat, k, ANTE, fmt=F, stack=stack) for seat, k in F.shapes()]
    spots += [
        S.OpenSpot(hero, pool.opener(seat), size, ANTE, fmt=F, stack=stack)
        for hero, seat in F.open_pairs()
        for size in F.open_sizes
    ]
    assert len(spots) == 81
    wrong = []
    for spot in spots:
        a = S.answer(spot, pool.default_profile(), aa, samples=AA_SAMPLES)
        if S.kind(a.best) != "raise":
            opener = spot.opener.seat if isinstance(spot, S.OpenSpot) else None
            wrong.append((spot.seat, opener or spot.limpers, getattr(spot, "size", None), a.best))
    assert not wrong, f"{len(wrong)} of 81: {wrong}"


@pytest.mark.xfail(
    strict=True,
    reason="Gate CW3 bar 3 FAIL (GATES.md, 2026-12-09): opened shares UTG to BTN are 0.110, 0.216, "
    "0.350, 0.481, 0.454 at 50 (UTG 0.106 at 100): the BTN opens a little less than the CO. The "
    "bar is unchanged; strict, so a pass shows up.",
)
@pytest.mark.parametrize("stack", [50.0, 100.0])
def test_bar3_the_open_share_rises_from_utg_to_btn(shares: dict, stack: float) -> None:
    row = shares[stack]
    assert all(b > a for a, b in zip(row, row[1:], strict=False)), row


@pytest.mark.parametrize("stack", [50.0, 100.0])
def test_bar5_utg_opens_8_to_30_percent_and_the_btn_25_to_75(shares: dict, stack: float) -> None:
    utg, btn = shares[stack][0], shares[stack][-1]
    assert 0.08 <= utg <= 0.30 and 0.25 <= btn <= 0.75, shares[stack]
