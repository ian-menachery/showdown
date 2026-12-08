"""Live-path gaps from the 2026-12-07 review: the pot-type warning and the solver-column guard."""

from types import SimpleNamespace

import numpy as np
import pytest

from showdown.live.overlay import event_lines
from showdown.live.solve import NoSolve, hero_column


def _event(pot_type_note):
    decision = SimpleNamespace(
        seat="sb",
        street="flop",
        pot_bb=6.0,
        to_call_bb=0.0,
        stacks_bb={"sb": 90.0, "bb": 90.0},
        pot_type=("srp", pot_type_note),
    )
    suggestion = SimpleNamespace(
        action="check",
        size_bb=None,
        evs={},
        mix={},
        notes=[],
        equity=None,
        threshold=None,
        source="equity heuristic",
    )
    return SimpleNamespace(decision=decision, suggestion=suggestion, text="", kind="advice")


def test_odd_preflop_line_shows_a_warning() -> None:
    _, lines, _ = event_lines(_event("preflop line 'rrc' is not an open-call: srp ranges"))
    assert any(line.startswith("! preflop line") for line in lines)


def test_standard_line_shows_none() -> None:
    _, lines, _ = event_lines(_event(None))
    assert not any(line.startswith("! ") for line in lines)


def test_missing_hero_combo_is_no_solve() -> None:
    node = SimpleNamespace(index=np.array([3, 5, 9]))
    assert hero_column(node, 5) == 1
    with pytest.raises(NoSolve):
        hero_column(node, 7)
