"""Gate for DECISIONS 67: multiway postflop advice, approximate."""

from __future__ import annotations

import itertools
import random
import time

import pytest

from showdown.equity.cards import ALL_COMBOS, parse_cards
from showdown.equity.evaluator import EVAL7_CARDS, evaluate_eval7
from showdown.equity.multiway_range import multiway_equity
from showdown.live.multiway import advise_multiway, bet_threshold


def combo(text: str):
    a, b = parse_cards(text)
    return (a, b)


def exact_river(hero, ranges, board):
    """Brute force over every valid assignment of one combo per villain."""
    total = n = 0.0
    for picks in itertools.product(*ranges):
        cards = [*hero, *board, *(c for p in picks for c in p)]
        if len(set(cards)) != len(cards):
            continue
        full = [EVAL7_CARDS[c] for c in board]
        scores = [evaluate_eval7([EVAL7_CARDS[c] for c in h] + full) for h in (hero, *picks)]
        best = max(scores)
        total += (1 / scores.count(best)) if scores[0] == best else 0
        n += 1
    return total / n


def small_range(rng: random.Random, dead: set[int], size: int):
    pool = [c for c in ALL_COMBOS if not (set(c) & dead)]
    return rng.sample(pool, size)


def random_spot(rng: random.Random, opponents: int, board_len: int):
    deck = list(range(52))
    rng.shuffle(deck)
    hero = (deck[0], deck[1])
    board = tuple(deck[2 : 2 + board_len])
    dead = {*hero, *board}
    ranges = [small_range(rng, dead, 8) for _ in range(opponents)]
    return hero, board, ranges


def test_bar1_matches_exact_enumeration_on_the_river():
    rng = random.Random(1)
    for _ in range(20):
        hero, board, ranges = random_spot(rng, 2, 5)
        want = exact_river(hero, ranges, board)
        got = multiway_equity(hero, ranges, board, samples=20_000, seed=3).equity
        assert abs(got - want) <= 0.005, (hero, board, got, want)


def test_bar1_flop_samples_match_a_long_run():
    rng = random.Random(2)
    for _ in range(20):
        hero, board, ranges = random_spot(rng, 2, 3)
        short = multiway_equity(hero, ranges, board, samples=5_000, seed=4)
        long = multiway_equity(hero, ranges, board, samples=200_000, seed=5).equity
        assert abs(short.equity - long) <= 3 * short.se, (hero, board, short, long)


def test_bar3_margin_over_fair_share_and_equity_never_rises_with_k():
    assert all(bet_threshold(k) - 1 / (k + 1) == pytest.approx(0.10) for k in range(1, 8))
    assert bet_threshold(1) == pytest.approx(0.60)
    rng = random.Random(6)
    for _ in range(200):
        hero, board, _ = random_spot(rng, 1, 3)
        dead = {*hero, *board}
        full = [c for c in ALL_COMBOS if not (set(c) & dead)]
        one = multiway_equity(hero, [full], board, samples=3_000, seed=7)
        two = multiway_equity(hero, [full, full], board, samples=3_000, seed=7)
        assert two.equity <= one.equity + 3 * (one.se + two.se)


def test_bar2_and_4_label_and_no_crash_on_random_spots():
    rng = random.Random(8)
    for _ in range(500):
        k = rng.randint(2, 5)
        hero, board, ranges = random_spot(rng, k, rng.choice([3, 4, 5]))
        pot = rng.uniform(2, 60)
        call = rng.choice([0.0, rng.uniform(0.5, pot)])
        s = advise_multiway(hero, board, ranges, pot_bb=pot, to_call_bb=call, samples=100, seed=1)
        assert "approximate" in s.source and f"{k + 1} players" in s.source
        assert s.action in {"call", "fold", "bet", "check"}


def test_rule_facing_a_bet_and_betting():
    nuts = combo("AsAh")
    board = tuple(parse_cards("Ad7c2d"))
    weak = [c for c in ALL_COMBOS if not (set(c) & {*nuts, *board})][:300]
    s = advise_multiway(nuts, board, [weak, weak], pot_bb=10, to_call_bb=0, samples=2_000, seed=1)
    assert s.action == "bet" and s.size_bb == pytest.approx(3.3)
    s = advise_multiway(nuts, board, [weak, weak], pot_bb=10, to_call_bb=5, samples=2_000, seed=1)
    assert s.action == "call"
    air = combo("3h4h")
    strong = [combo("AcKc"), combo("AdKd"), combo("KhKs")]
    s = advise_multiway(
        air, board, [strong, strong], pot_bb=10, to_call_bb=10, samples=2_000, seed=1
    )
    assert s.action == "fold"
    s = advise_multiway(
        air, board, [strong, strong], pot_bb=10, to_call_bb=0, samples=2_000, seed=1
    )
    assert s.action == "check"


def test_bar5_latency_median_at_two_opponents():
    rng = random.Random(9)
    times = []
    for _ in range(20):
        hero, board, _ = random_spot(rng, 2, 3)
        dead = {*hero, *board}
        full = [c for c in ALL_COMBOS if not (set(c) & dead)]
        t = time.perf_counter()
        advise_multiway(hero, board, [full, full], pot_bb=10, to_call_bb=3, samples=5_000, seed=1)
        times.append(time.perf_counter() - t)
    times.sort()
    assert times[10] <= 0.300, times[10]


def test_needs_two_opponents_and_distinct_cards():
    hero = combo("AsKs")
    with pytest.raises(ValueError):
        advise_multiway(hero, (), [[combo("2c3c")]], pot_bb=3, to_call_bb=0)
    with pytest.raises(ValueError):
        multiway_equity(hero, [[combo("AsQs")], [combo("2c3c")]], (), samples=10)
