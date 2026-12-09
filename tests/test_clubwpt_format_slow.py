"""DECISIONS 70 bar (d), the slow sweeps: AA raises in every CLUBWPT8 spot, and the share of hands
opened rises seat by seat from UTG to BTN, at 50 and 100 straddles against the default table."""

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


@pytest.fixture(scope="module")
def pool() -> C.Pool:
    return C.load_pool()


@pytest.fixture(autouse=True)
def gate_cw_model(monkeypatch) -> None:
    monkeypatch.setattr(S, "PRICE_DEFENCE", S.GATED_PRICE_DEFENCE)  # fixed shares (DECISIONS 71)


@pytest.mark.xfail(
    strict=True,
    reason="Gate CW bar (d) FAIL (GATES.md, 2026-12-09): AA calls LJ vs UTG's 3x open at 50; at "
    "100 it calls LJ vs UTG and CO vs HJ, 3x and 4x. Calling invites a squeeze it stacks off "
    "against. The bar is unchanged; strict, so a pass shows up.",
)
@pytest.mark.parametrize("stack", [50.0, 100.0])
def test_d_aa_raises_from_every_seat_in_every_spot(pool: C.Pool, stack: float) -> None:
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
            wrong.append((spot.seat, spot.limpers, getattr(spot, "size", None), a.best))
    assert not wrong


@pytest.mark.xfail(
    strict=True,
    reason="Gate CW bar (d) FAIL (GATES.md, 2026-12-09): opened shares UTG to BTN are 0.831, 1.0, "
    "1.0, 1.0, 0.91 at both depths. Players behind defend six-max's fixed shares, not more for "
    "3.3 straddles of dead money. The bar is unchanged; strict, so a pass shows up.",
)
@pytest.mark.parametrize("stack", [50.0, 100.0])
def test_d_the_open_share_rises_from_utg_to_btn(pool: C.Pool, stack: float) -> None:
    shares = []
    for seat in ("UTG", "LJ", "HJ", "CO", "BTN"):
        spot = S.Spot(seat, 0, ANTE, fmt=F, stack=stack)
        chart = S.chart(spot, pool.default_profile(), samples=CHART_SAMPLES)
        opened = np.array([S.kind(a.best) == "raise" for a in chart])
        shares.append(float((opened * S.CLASS_SIZES).sum() / 1326))
    assert all(b > a for a, b in zip(shares, shares[1:], strict=False)), shares
