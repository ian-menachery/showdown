"""Gate O, bar 3 (DECISIONS 81): the opening chart against PokerStrategy's opening ranges (Gate M bar
3's lists and rule: raise vs not), with the standard table, pooled over the five seats. Run with -s
to see the report.
"""

import pytest
from test_gate_m_slow import LESSONS, chart_range

from showdown import open_chart as O
from showdown import sixmax as S
from showdown.equity.cards import CLASS_COMBOS, CLASS_NAMES

pytestmark = pytest.mark.slow

AGREEMENT = 0.85


def test_bar3_against_pokerstrategy() -> None:
    compared = agree = 0
    per_seat, disagree = {}, []
    for seat, lesson in LESSONS.items():
        theirs = chart_range(lesson)
        ok = 0
        for c in range(169):
            same = O.opens(seat, "standard", c) == (CLASS_NAMES[c] in theirs)
            ok += same
            if not same:
                who = "ours opens" if O.opens(seat, "standard", c) else "theirs opens"
                disagree.append((seat, CLASS_NAMES[c], who))
        per_seat[seat] = f"{ok}/169"
        compared += 169
        agree += ok
    share = agree / compared
    print(f"\nbar 3: {compared} classes; agreement {share:.1%} (at least {AGREEMENT:.0%})")
    print(f"  per seat: {per_seat}")
    print(f"  disagreements: {disagree}")
    assert compared == 845 and share >= AGREEMENT


def test_reported_open_shares() -> None:
    print("\n(reported) open share, % of combos, by table type:")
    for seat in O.RANGES:
        cells = []
        for t in S.TYPE_KEYS:
            n = sum(len(CLASS_COMBOS[c]) for c in range(169) if O.opens(seat, t, c))
            cells.append(f"{t} {n / 13.26:.0f}")
        print(f"  {seat}: " + ", ".join(cells))
