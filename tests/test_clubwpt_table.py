"""DECISIONS 72 bar 2 (Gate CW3): in CLUBWPT8 the share of deals where every defender folds to the
hero's raise is f = 4.5 / 6.3 times its value at six-max's fixed shares, split by one λ per spot;
six-max is untouched. Bars 3 and 5 are tests/test_clubwpt_table_slow.py."""

from __future__ import annotations

from dataclasses import fields

import numpy as np
import pytest

from showdown import clubwpt as C
from showdown import sixmax as S
from showdown.sixmax_drill import Trainer

F = S.CLUBWPT8
ANTE = 0.2
FOLD = 4.5 / 6.3
PRICED = {"iso_fold", "iso_reraise"} | {r for pair in S.CAPS[:3] for r in pair}


@pytest.fixture(scope="module")
def pool() -> C.Pool:
    return C.load_pool()


def _spots(pool: C.Pool) -> list[S.Spot | S.OpenSpot]:
    spots: list = [S.Spot(seat, k, ANTE, fmt=F) for seat, k in F.shapes()]
    spots += [
        S.OpenSpot(hero, pool.opener(seat), size, ANTE, fmt=F)
        for hero, seat in F.open_pairs()
        for size in F.open_sizes
    ]
    assert len(spots) == 81
    return spots


def _shares(p: S.Profile, spot) -> np.ndarray:
    """(re-raise, call) of each defender facing the hero's raise (or call of an open)."""
    out = []
    for kind, _ in spot.opponents():
        if kind == "limper":
            out.append((p.iso_reraise, 1.0 - p.iso_fold - p.iso_reraise))
        elif kind != "opener":
            out.append(S._behind(p, kind))
    return np.array(out).reshape(-1, 2)


def _check(base: S.Profile, priced: S.Profile, spot) -> None:
    before, after = _shares(base, spot), _shares(priced, spot)
    k, k2 = before.sum(axis=1), after.sum(axis=1)
    if not k.any():
        assert priced == base
        return
    assert np.prod(1 - k2) == pytest.approx(FOLD * np.prod(1 - k), abs=1e-9)
    lam = k2[k > 0] / k[k > 0]
    assert np.ptp(lam) <= 1e-9 and lam[0] > 1.0
    assert (k2 < 1.0).all()  # the amendment: λk < 1 for every defender
    assert np.allclose(after, lam[0] * before, rtol=0, atol=1e-9)
    for f in fields(S.Profile):
        if f.name not in PRICED:
            assert getattr(priced, f.name) == getattr(base, f.name), f.name


def test_f_is_the_ratio_of_the_two_bluff_prices() -> None:
    assert S.fold_ratio(F) == pytest.approx(FOLD, abs=1e-12)
    assert S.fold_ratio(S.SIXMAX) == 1.0
    assert S.price_ratio(F) == 1.0  # Gate CW2's per-player r is off by default


def test_the_table_folds_f_times_as_often_in_every_spot(pool: C.Pool) -> None:
    profiles = [pool.default_profile()]
    profiles += [pool.compose(lt, tt) for lt in pool.draws["limpers"] for tt in pool.draws["table"]]
    checked = 0
    for profile in profiles:
        for spot in _spots(pool):
            _check(profile.for_seat(spot.defence_seat), S.seat_profile(profile, spot), spot)
            checked += 1
    assert checked == 81 * len(profiles)


def test_a_spot_with_no_defender_is_left_alone(pool: C.Pool) -> None:
    profile = pool.default_profile()
    spot = S.OpenSpot("STR", pool.opener("BB"), 3.0, ANTE, fmt=F)
    assert S.seat_profile(profile, spot) == profile.for_seat(spot.defence_seat)


def test_the_opener_folds_f_times_as_often(pool: C.Pool, monkeypatch) -> None:
    for kind in pool.draws["opener"]:
        for seat in F.open_width:
            priced = pool.opener(seat, kind)
            with monkeypatch.context() as mp:
                mp.setattr(S, "PRICE_DEFENCE", S.GATED_PRICE_DEFENCE)
                base = pool.opener(seat, kind)
            fold = 1.0 - base.four_bet - base.call
            assert 1.0 - priced.four_bet - priced.call == pytest.approx(FOLD * fold, abs=1e-12)
            assert priced.four_bet * base.call == pytest.approx(priced.call * base.four_bet)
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
    call = S.outcome_table(d)[0.0][0]
    for kind, w in zip(d.kinds, call.rr_ranges, strict=True):
        if kind != "opener":
            assert np.array_equal(w, S.top(S.ALL_HANDS, S._behind(want, kind)[0]))


@pytest.mark.parametrize("pin", ["GATED_PRICE_DEFENCE", "GATED_PLAYER_PRICE"])
def test_the_pins_restore_the_old_gates(pool: C.Pool, monkeypatch, pin: str) -> None:
    monkeypatch.setattr(S, "PRICE_DEFENCE", getattr(S, pin))
    assert S.fold_ratio(F) == 1.0
    profile = pool.default_profile()
    spot = S.Spot("UTG", 0, ANTE, fmt=F)
    p, base = S.seat_profile(profile, spot), profile.for_seat(spot.defence_seat)
    r = S.price_ratio(F)
    assert p.behind_3bet == pytest.approx(r * base.behind_3bet, abs=1e-12)
    assert r == (1.0 if pin == "GATED_PRICE_DEFENCE" else pytest.approx((3.3 / 6.3) / (1.5 / 4.5)))
