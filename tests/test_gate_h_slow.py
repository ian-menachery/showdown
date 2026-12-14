"""Gate H, bar 3 (DECISIONS 80): the facing-an-open chart against PokerStrategy's vs-open lists,
by Gate Z bar 3's spots and per-class rule, with the standard opener. Run with -s to see the
report.
"""

import pytest
from test_gate_z_slow import CHART, vs_open

from showdown import sixmax as S
from showdown import vs_open_chart as V
from showdown.equity.cards import CLASS_COMBOS, CLASS_NAMES

pytestmark = pytest.mark.slow

MIN_CHART, AGREEMENT = 100, 0.85


def test_bar3_against_pokerstrategy() -> None:
    compared = agree = agree3 = 0
    disagree, per_spot = [], {}
    for (hero, seat), (lesson, name) in CHART.items():
        theirs = vs_open(lesson, name)
        n = ok = 0
        for c in range(169):
            cls = CLASS_NAMES[c]
            if cls not in theirs:
                continue
            ours = V.play(hero, seat, "standard", c)
            n += 1
            same = (ours != "fold") == (theirs[cls] != "fold")
            ok += same
            agree3 += ours == theirs[cls]
            if not same:
                disagree.append((hero, seat, cls, ours, theirs[cls]))
        per_spot[f"{hero} vs {seat}"] = f"{ok}/{n}"
        compared += n
        agree += ok
    share = agree / compared if compared else 0.0
    print(
        f"\nbar 3: {compared} compared (at least {MIN_CHART}); continue vs fold agreement "
        f"{share:.1%} (at least {AGREEMENT:.0%}); three-way {agree3 / max(compared, 1):.1%}"
    )
    print(f"  per spot: {per_spot}")
    print(f"  disagreements (ours, theirs): {disagree}")
    assert compared >= MIN_CHART
    assert share >= AGREEMENT


def test_reported_shares_by_type() -> None:
    print("\n(reported) 3-bet / call / fold, % of combos:")
    for hero, opener in V.RANGES:
        cells = []
        for kind in S.TYPE_KEYS:
            n = {"raise": 0, "call": 0, "fold": 0}
            for c in range(169):
                n[V.play(hero, opener, kind, c)] += len(CLASS_COMBOS[c])
            cells.append(f"{kind} {n['raise'] / 13.26:.0f}/{n['call'] / 13.26:.0f}")
        print(f"  {hero} vs {opener}: " + ", ".join(cells))
