"""Gate O, bars 1 and 2 (DECISIONS 81): the opening chart is whole and disjoint, and it widens into
tighter tables and later seats. Bar 3 (PokerStrategy) is in test_gate_o_slow.py."""

from showdown import open_chart as O
from showdown import sixmax as S
from showdown.equity.cards import CLASS_COMBOS, class_index

SEATS = ("UTG", "HJ", "CO", "BTN", "SB")
MAX_OPEN = 0.60


def _opens(seat: str, table: str) -> set[int]:
    return {c for c in range(169) if O.opens(seat, table, c)}


def test_bar1_whole_and_disjoint() -> None:
    assert tuple(O.RANGES) == SEATS and set(O.OPENS) == set(S.TYPE_KEYS)
    for seat in SEATS:
        classes = [c for s in O.groups(seat).values() for c in s]
        assert len(classes) == len(set(classes)), seat


def test_bar2_directions() -> None:
    for seat in SEATS:
        for loose in ("lag", "maniac", "station"):
            assert _opens(seat, loose) <= _opens(seat, "standard")
        for tight in ("nit", "weak-tight"):
            assert _opens(seat, "standard") <= _opens(seat, tight)
        for table in S.TYPE_KEYS:
            combos = sum(len(CLASS_COMBOS[c]) for c in _opens(seat, table))
            assert combos <= MAX_OPEN * 1326, (seat, table, combos)
    for table in S.TYPE_KEYS:
        for early, late in zip(SEATS[:3], SEATS[1:4], strict=True):
            assert _opens(early, table) <= _opens(late, table), (early, late, table)


def test_the_grade_and_the_size() -> None:
    """Ian's hand: UTG folds 72o into any table, Nits included."""
    x72, a9s, aa = (class_index(n) for n in ("72o", "A9s", "AA"))
    sizes = (2.5, 3.0, 4.0)
    assert all(O.best_action("UTG", t, x72, sizes) == "fold" for t in S.TYPE_KEYS)
    assert O.best_action("UTG", "nit", a9s, sizes) == "open to 2.5"  # a steal
    assert O.best_action("UTG", "standard", a9s, sizes) == "fold"
    assert O.best_action("SB", "station", aa, sizes) == "open to 3"
    assert O.grade("UTG", "nit", x72, "open to 4") == "Wrong"
    assert O.grade("UTG", "nit", aa, "open to 4") == "Best"
    assert O.grade("UTG", "nit", aa, "limp") == "Inaccuracy"
    assert O.grade("UTG", "nit", x72, "limp") == "Wrong"
    assert O.grade("SB", "standard", x72, "complete") == "Wrong"
