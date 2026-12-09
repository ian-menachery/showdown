"""DECISIONS 71 bar 2 (Gate CW2): in CLUBWPT8 every share that continues against a raise is the
six-max share times r = (3.3 / 6.3) / (1.5 / 4.5), capped; six-max is untouched.

Bars 3 and 5 are tests/test_clubwpt_price_slow.py; bars 1 and 4 are the existing fast suite."""

from __future__ import annotations

from dataclasses import fields

import numpy as np
import pytest

from showdown import clubwpt as C
from showdown import sixmax as S
from showdown.sixmax_drill import Trainer

F = S.CLUBWPT8
ANTE = 0.2
R = (3.3 / 6.3) / (1.5 / 4.5)
PAIRS = (("behind_3bet", "behind_call"), ("sb_3bet", "sb_call"), ("bb_3bet", "bb_call"))
PRICED = {"iso_fold", "iso_reraise", *(r for pair in PAIRS for r in pair)}


@pytest.fixture(scope="module")
def pool() -> C.Pool:
    return C.load_pool()


@pytest.fixture(autouse=True)
def gate_cw2_model(monkeypatch) -> None:
    monkeypatch.setattr(S, "PRICE_DEFENCE", S.GATED_PLAYER_PRICE)  # per-player r (DECISIONS 72)


def _spots(pool: C.Pool) -> list[S.Spot | S.OpenSpot]:
    spots: list = [S.Spot(seat, k, ANTE, fmt=F) for seat, k in F.shapes()]
    size = F.open_sizes[0]
    spots += [S.OpenSpot(h, pool.opener(o), size, ANTE, fmt=F) for h, o in F.open_pairs()]
    return spots


def _check(base: S.Profile, priced: S.Profile) -> None:
    """The closed form of DECISIONS 71, and every other rate unchanged."""
    for t, c in PAIRS:
        t2 = min(1.0, R * getattr(base, t))
        assert getattr(priced, t) == pytest.approx(t2, abs=1e-12), t
        assert getattr(priced, c) == pytest.approx(min(1.0 - t2, R * getattr(base, c)), abs=1e-12)
    g = min(1.0, R * (1.0 - base.iso_fold))
    assert priced.iso_fold == pytest.approx(1.0 - g, abs=1e-12)
    assert priced.iso_reraise == pytest.approx(min(g, R * base.iso_reraise), abs=1e-12)
    for f in fields(S.Profile):
        if f.name not in PRICED:
            assert getattr(priced, f.name) == getattr(base, f.name), f.name


def test_r_is_the_ratio_of_the_two_prices() -> None:
    assert S.price_ratio(F) == pytest.approx(R, abs=1e-12)
    assert pytest.approx(1.5714, abs=1e-4) == R
    assert S.price_ratio(S.SIXMAX) == 1.0


def test_every_priced_rate_is_the_closed_form(pool: C.Pool) -> None:
    profiles = [pool.default_profile()]
    profiles += [pool.compose(lt, tt) for lt in pool.draws["limpers"] for tt in pool.draws["table"]]
    for profile in profiles:
        for spot in _spots(pool):
            _check(profile.for_seat(spot.defence_seat), S.seat_profile(profile, spot))


def test_the_caps() -> None:
    wide = dict(iso_fold=0.2, iso_reraise=0.5, behind_3bet=0.7, behind_call=0.2, bb_3bet=0.1)
    wide = S.Profile("wide", **(dict.fromkeys(S.RATES, 0.0) | wide | {"bb_call": 0.6}))
    p = S.seat_profile(wide, S.Spot("STR", 2, ANTE, fmt=F))
    _check(wide, p)
    assert (p.behind_3bet, p.behind_call) == (1.0, 0.0)
    assert p.bb_call == pytest.approx(1.0 - R * 0.1, abs=1e-12)
    assert p.iso_fold == 0.0
    assert p.iso_reraise == pytest.approx(R * 0.5, abs=1e-12)


def test_the_opener_facing_a_3bet_is_priced(pool: C.Pool, monkeypatch) -> None:
    for kind in pool.draws["opener"]:
        for seat in F.open_width:
            priced = pool.opener(seat, kind)
            with monkeypatch.context() as mp:
                mp.setattr(S, "PRICE_DEFENCE", S.GATED_PRICE_DEFENCE)
                base = pool.opener(seat, kind)
            t = min(1.0, R * base.four_bet)
            assert priced.four_bet == pytest.approx(t, abs=1e-12)
            assert priced.call == pytest.approx(min(1.0 - t, R * base.call), abs=1e-12)
            assert (priced.width, priced.slope) == (base.width, base.slope)


@pytest.mark.parametrize("ante", [0.0, 0.5])
def test_six_max_is_untouched(ante: float) -> None:
    std = S.load_profiles()["standard"]
    for seat, k in S.SIXMAX.shapes():
        spot = S.Spot(seat, k, ante)
        assert S.seat_profile(std, spot) == std.for_seat(spot.defence_seat)
    op = S.opener("CO")
    assert (op.four_bet, op.call) == (S.OPENER_4BET, S.OPENER_CALL)
    assert S.seat_profile(std, S.OpenSpot("BTN", op, 2.5, ante)) == std.for_seat("CO")


def test_the_deal_and_the_trainer_use_the_priced_profile(pool: C.Pool) -> None:
    profile = pool.default_profile()
    spot = S.OpenSpot("BTN", pool.opener("CO"), 3.0, ANTE, fmt=F, stack=50.0)
    want = S.seat_profile(profile, spot)
    assert want != profile.for_seat(spot.defence_seat)
    d = S.deal(spot, profile, samples=200)
    assert d.profile == want
    trainer = Trainer(profile, ante=ANTE, samples=200, types=True, fmt=F, stack=50.0, pool=pool)
    assert trainer._deal(spot, profile).profile == want
    # The squeeze range behind the hero's call is the priced 3-bet share's top hands.
    call = S.outcome_table(d)[0.0][0]
    for kind, w in zip(d.kinds, call.rr_ranges, strict=True):
        if kind != "opener":
            assert np.array_equal(w, S.top(S.ALL_HANDS, S._behind(want, kind)[0]))


def test_the_pin_restores_gate_cws_model(pool: C.Pool, monkeypatch) -> None:
    monkeypatch.setattr(S, "PRICE_DEFENCE", S.GATED_PRICE_DEFENCE)
    assert S.price_ratio(F) == 1.0
    profile = pool.default_profile()
    for spot in _spots(pool):
        assert S.seat_profile(profile, spot) == profile.for_seat(spot.defence_seat)
