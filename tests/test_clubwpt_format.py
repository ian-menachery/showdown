"""DECISIONS 70 bars (b) to (f): the ClubWPT Gold 8-max format (forced straddle, antes).

Bar (a) is tests/test_sixmax_baseline.py. Chips count in straddles. The slow sweeps (every spot
for AA, the open share by seat) are in tests/test_clubwpt_format_slow.py.
"""

from __future__ import annotations

import subprocess
import sys
import time

import numpy as np
import pytest

from showdown import clubwpt as C
from showdown import sixmax as S
from showdown.bot.sessions import SixmaxSession
from showdown.equity.cards import class_index
from showdown.postflop.library import on_ac_power

F = S.CLUBWPT8
ANTE = 0.2
LEDGER_SAMPLES = 20
"""Deals per spot for bar (b): 81 spots, so 1,620 deals at each depth."""


@pytest.fixture(scope="module")
def pool() -> C.Pool:
    return C.load_pool()


def all_spots(pool: C.Pool, stack: float) -> list[tuple[S.Spot | S.OpenSpot, S.Profile]]:
    """Every CLUBWPT8 spot against the default table: unopened and limped, then facing an open."""
    out: list[tuple[S.Spot | S.OpenSpot, S.Profile]] = []
    for seat, k in F.shapes():
        spot = S.Spot(seat, k, ANTE, fmt=F, stack=stack)
        out.append((spot, pool.default_profile()))
    for hero, seat in F.open_pairs():
        for size in F.open_sizes:
            spot = S.OpenSpot(hero, pool.opener(seat), size, ANTE, fmt=F, stack=stack)
            out.append((spot, pool.default_profile()))
    return out


# --- (b) chips add up -------------------------------------------------------------------


def test_b_three_point_three_straddles_are_in_before_anyone_acts() -> None:
    assert F.seats.__len__() == 8
    assert sum(F.posts.values()) + len(F.seats) * ANTE == pytest.approx(3.3, abs=1e-12)
    assert S.Spot("UTG", 0, ANTE, fmt=F, stack=50.0).pot == pytest.approx(3.3, abs=1e-12)
    assert F.posts == {"SB": 0.2, "BB": 0.5, "STR": 1.0}


def _prior(spot, kind: str, seat: str) -> float:
    """Chips an opponent has in before the hero acts, antes aside: its post, a limp, the open."""
    if kind == "limper":
        return 1.0
    if kind == "opener":
        return spot.size
    return F.posts.get(seat, 0.0)


def _calls_before_reraise(d: S.Deal, o: S.Outcome, delta: float) -> np.ndarray:
    """(n, m): the opponent called the hero's bet before someone re-raised it, from the rules of
    DECISIONS 53 and 61 re-derived here (players behind and limpers call a band of their range)."""
    p, spot = d.profile, d.spot
    bet = spot.posted + o.cost
    calls = np.zeros(d.q.shape, dtype=bool)
    for j, kind in enumerate(d.kinds):
        q = d.q[:, j]
        if kind == "opener":
            continue
        if kind == "limper":
            r = p.iso_reraise
            f = min(1.0 - r, max(0.0, p.iso_fold + p.iso_slope * (bet - spot.sizes[1]) + delta))
            calls[:, j] = (q >= f) & (q < 1.0 - r)
            continue
        t, c = {
            "behind": (p.behind_3bet, p.behind_call),
            "SB": (p.sb_3bet, p.sb_call),
            "BB": (p.bb_3bet, p.bb_call),
        }[kind]
        ref = 3.0 if isinstance(spot, S.OpenSpot) else spot.sizes[1]
        c = min(1.0 - t, max(0.0, c - p.behind_slope * (bet - ref) - delta))
        calls[:, j] = (q >= 1.0 - t - c) & (q < 1.0 - t)
    before = np.arange(d.q.shape[1])[None, :] < o.reraiser[:, None]
    return calls & before


def _ledger(d: S.Deal, o: S.Outcome, delta: float) -> tuple[np.ndarray, np.ndarray]:
    """Per deal, every player's chips in: (the pot if nobody re-raises, the stack-off pot)."""
    spot = d.spot
    bet = spot.posted + o.cost
    folded = [s for s in F.seats if s != spot.seat and s not in d.seats]
    sunk = len(F.seats) * ANTE + sum(F.posts.get(s, 0.0) for s in folded)
    prior = np.array([_prior(spot, k, s) for k, s in zip(d.kinds, d.seats, strict=True)])
    pot = sunk + bet + np.where(o.callers, bet, prior[None, :]).sum(axis=1)
    # Facing a 3-bet or a jam, players behind 4-bet or fold: nobody calls in front of it.
    calls_first = isinstance(spot, S.Spot) or o.name == "call"
    calls = _calls_before_reraise(d, o, delta) if calls_first else np.zeros(d.q.shape, bool)
    left = np.where(calls, bet, prior[None, :])
    rr = np.maximum(o.reraiser, 0)
    left[np.arange(len(rr)), rr] = 0.0
    # The hero and the re-raiser each put in the whole stack, antes included.
    allin = sunk - ANTE * 2 + 2 * spot.stack + left.sum(axis=1)
    return pot, allin


@pytest.mark.parametrize("stack", [50.0, 100.0])
def test_b_every_pot_is_the_chips_everyone_put_in(pool: C.Pool, stack: float) -> None:
    """Opponents get what the hero's share leaves of the pot, so the payoffs sum to zero
    across players exactly when each pot paid out equals a ledger of every player's chips."""
    deals = 0
    for spot, profile in all_spots(pool, stack):
        d = S.deal(spot, profile, samples=LEDGER_SAMPLES, seed=deals)
        deals += LEDGER_SAMPLES
        for delta, outcomes in S.outcome_table(d).items():
            for o in outcomes:
                pot, allin = _ledger(d, o, delta)
                paid = o.won | o.went_on
                hero_in = ANTE + spot.posted + o.cost
                net = np.where(o.won, o.pot - hero_in, 0.0)
                others = np.where(o.won, -(pot - hero_in), 0.0)
                assert np.abs(net + others)[paid].max(initial=0.0) <= 1e-9, (spot, o.name)
                assert np.abs(o.pot - pot)[paid].max(initial=0.0) <= 1e-9, (spot, o.name)
                rr = o.reraiser >= 0
                assert np.abs(o.allin_pot - allin)[rr].max(initial=0.0) <= 1e-9, (spot, o.name)
    assert deals >= 1_000


# --- (c) order --------------------------------------------------------------------------


def test_c_utg_first_and_the_straddle_last_preflop() -> None:
    assert F.seats == ("UTG", "LJ", "HJ", "CO", "BTN", "SB", "BB", "STR")
    behind = [s for _, s in S.Spot("UTG", 0, ANTE, fmt=F).opponents()]
    assert behind == ["LJ", "HJ", "CO", "BTN", "SB", "BB", "STR"]


def test_c_the_straddle_facing_limps_has_an_option() -> None:
    for k in (1, 2, 3):
        spot = S.Spot("STR", k, ANTE, fmt=F)
        names = spot.action_names()
        assert names[0] == "check"
        assert {S.kind(n) for n in names} == {"limp", "raise"}
        assert "fold" not in names and "call" not in names
        assert spot.posted == 1.0
    with pytest.raises(ValueError, match="walk"):
        S.Spot("STR", 0, ANTE, fmt=F)
    # The SB and BB face the straddle: they fold, complete or raise.
    for seat in ("SB", "BB"):
        assert S.Spot(seat, 1, ANTE, fmt=F).action_names()[:2] == ["fold", "complete"]


def test_c_the_sb_acts_first_postflop(pool: C.Pool) -> None:
    order = sorted(F.postflop, key=F.postflop.get)
    assert order == ["SB", "BB", "STR", "UTG", "LJ", "HJ", "CO", "BTN"]
    # The engine's in-position check reads that order: the BTN is in position on the straddle.
    spot = S.Spot("BTN", 0, ANTE, fmt=F)
    d = S.deal(spot, pool.default_profile(), samples=4_000)
    o = S.outcome_table(d)[0.0][2]
    alone = o.callers.sum(axis=1) == 1
    by_str = alone & o.callers[:, d.seats.index("STR")]
    assert by_str.any() and (o.r[by_str] == S.R["raise_ip"]).all()
    spot = S.Spot("SB", 0, ANTE, fmt=F)
    d = S.deal(spot, pool.default_profile(), samples=4_000)
    o = S.outcome_table(d)[0.0][2]
    called = o.callers.any(axis=1)
    assert called.any() and (o.r[called] == S.R["raise_oop"]).all()


# --- (d) known answers, fast part -------------------------------------------------------


@pytest.mark.parametrize("stack", [50.0, 100.0])
def test_d_72o_folds_utg_unopened(pool: C.Pool, stack: float) -> None:
    spot = S.Spot("UTG", 0, ANTE, fmt=F, stack=stack)
    a = S.answer(spot, pool.default_profile(), class_index("72o"), samples=4_000)
    assert a.best == "fold"


# --- (e) depth --------------------------------------------------------------------------


def test_e_both_depths_run_and_the_stack_reaches_the_all_in_pot(pool: C.Pool) -> None:
    pots = {}
    for stack in (50.0, 100.0):
        spot = S.Spot("CO", 1, ANTE, fmt=F, stack=stack)
        d = S.deal(spot, pool.default_profile(), samples=2_000)
        table = S.outcome_table(d)
        a = S.evaluate(d, class_index("AKo"), table)
        assert np.isfinite(a.ev).all() and S.kind(a.best) == "raise"
        o = table[0.0][2]
        pots[stack] = o.allin_pot[o.reraiser >= 0]
    assert np.allclose(pots[100.0] - pots[50.0], 100.0)
    with pytest.raises(ValueError, match="stack"):
        S.Spot("CO", 0, ANTE, fmt=F, stack=75.0)


# --- (f) speed --------------------------------------------------------------------------


def _clubwpt_open() -> bool:
    if sys.platform != "win32":
        return False
    out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout
    names = [line.split(",")[0].strip('"').lower() for line in out.splitlines() if line]
    return any("club" in n or "wpt" in n for n in names)


@pytest.mark.skipif(not on_ac_power(), reason="bar (f) is timed on AC power only")
@pytest.mark.skipif(_clubwpt_open(), reason="bar (f): close ClubWPT Gold first")
@pytest.mark.parametrize(("family", "seat"), [("sixmax", "UTG"), ("open", "LJ")])
def test_f_one_drill_answer_takes_three_seconds_or_less(family: str, seat: str, tmp_path) -> None:
    """The slowest spots (7 opponents), dealt cold at the trainer's samples."""
    session = SixmaxSession(
        None,
        families=(family,),
        fmt="clubwpt8",
        stack=50.0,
        seat=seat,
        limpers=0,
        seed=1,
        log_dir=tmp_path,
    )
    start = time.perf_counter()
    view = session.new_hand()
    dealt = time.perf_counter() - start
    start = time.perf_counter()
    session.act(view["actions"][0]["action"])
    graded = time.perf_counter() - start
    assert dealt <= 3.0 and graded <= 3.0, (dealt, graded)
