"""Gate H, bars 1 and 2 (DECISIONS 80): the facing-an-open chart is whole and disjoint, and it moves
the right way with the opener's type and seat. Bar 3 (PokerStrategy) is in test_gate_h_slow.py."""

from showdown import sixmax as S
from showdown import vs_open_chart as V
from showdown.equity.cards import CLASS_COMBOS, class_index

MAX_3BET = 0.20


def _continue(hero: str, opener: str, kind: str) -> set[int]:
    return {c for c in range(169) if V.play(hero, opener, kind, c) != "fold"}


def _raise(hero: str, opener: str, kind: str) -> set[int]:
    return {c for c in range(169) if V.play(hero, opener, kind, c) == "raise"}


def test_bar1_whole_and_disjoint() -> None:
    assert set(V.RANGES) == set(S.SIXMAX.open_pairs()) and len(V.RANGES) == 15
    assert set(V.PLAYS) == set(S.TYPE_KEYS)
    for hero, opener in V.RANGES:
        classes = [c for s in V.groups(hero, opener).values() for c in s]
        assert len(classes) == len(set(classes)), (hero, opener)
        for kind in S.TYPE_KEYS:
            assert {V.play(hero, opener, kind, c) for c in range(169)} <= {"fold", "call", "raise"}


def test_bar2_directions() -> None:
    for hero, opener in V.RANGES:
        for loose in ("lag", "maniac"):
            assert _continue(hero, opener, "nit") <= _continue(hero, opener, loose)
            assert _raise(hero, opener, "nit") <= _raise(hero, opener, loose)
        for kind in S.TYPE_KEYS:
            combos = sum(len(CLASS_COMBOS[c]) for c in _raise(hero, opener, kind))
            assert combos <= MAX_3BET * 1326, (hero, opener, kind, combos)
    seats = S.SIXMAX.seats
    for hero in seats:
        openers = sorted((o for h, o in V.RANGES if h == hero), key=seats.index)
        for early, late in zip(openers, openers[1:], strict=False):
            assert _continue(hero, early, "standard") <= _continue(hero, late, "standard")


def test_the_grade_and_the_size() -> None:
    """Ian's hand: SB with Q6o against a TAG CO folds; AA 3-bets to 4× from the blinds."""
    q6o, aa, ajs, x72 = (class_index(n) for n in ("Q6o", "AA", "AJs", "72o"))
    assert V.best_action("SB", "CO", "tag", q6o, 2.5) == "fold"
    assert V.best_action("SB", "CO", "tag", aa, 2.5) == "3-bet to 10"
    assert V.best_action("BTN", "CO", "tag", aa, 2.5) == "3-bet to 7.5"
    assert V.grade("SB", "CO", "tag", q6o, "fold") == "Best"
    assert V.grade("SB", "CO", "tag", q6o, "3-bet to 7.5") == "Wrong"
    assert V.grade("SB", "CO", "tag", aa, "3-bet to 7.5") == "Best"  # either size
    assert V.grade("SB", "CO", "tag", ajs, "call") == "Inaccuracy"  # a value 3-bet
    assert V.grade("SB", "CO", "nit", ajs, "call") == "Best"  # against a Nit, a call
    assert V.grade("SB", "CO", "tag", aa, "jam") == "Inaccuracy"
    assert V.grade("SB", "CO", "tag", x72, "jam") == "Blunder"
    assert V.grade("BB", "BTN", "tag", class_index("K5s"), "fold") == "Wrong"
