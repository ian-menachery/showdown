"""A plain opening chart for six-max unopened drills (DECISIONS 81): our own 100 bb ranges, played
by the type of the table behind. The SB raises or folds. It is not a solve, and it ignores the
ante.

Each seat has three disjoint groups, strongest first: core (opens into any table), wide (not
into a loose table) and steal (only into a Nit or weak-tight table). Every other hand folds.
"""

from __future__ import annotations

from functools import cache

from showdown.equity.cards import class_of
from showdown.equity.ranges import parse_range

GROUPS = ("core", "wide", "steal")
RANGES: dict[str, dict[str, str]] = {
    "UTG": {
        "core": "TT+, AQs+, AQo+",
        "wide": "99-55, AJs-ATs, A5s-A4s, KTs+, QTs+, JTs, T9s, 98s, AJo, KQo",
        "steal": "44-22, A9s-A6s, A3s-A2s, K9s, Q9s, J9s, 87s, 76s, ATo, KJo, QJo",
    },
    "HJ": {
        "core": "99+, AJs+, KQs, AQo+",
        "wide": "88-44, ATs-A8s, A5s-A3s, KTs-KJs, QTs+, JTs, T9s, 98s, 87s, AJo-ATo, KQo-KJo",
        "steal": "33-22, A7s-A6s, A2s, K9s-K8s, Q9s, J9s, T8s, 76s, 65s, A9o, KTo, QJo",
    },
    "CO": {
        "core": "77+, ATs+, KTs+, QJs, AJo+, KQo",
        "wide": "66-22, A9s-A2s, K9s-K8s, QTs-Q9s, JTs-J9s, T9s-T8s, 98s, 87s, 76s, 65s, ATo-A9o,"
        " KJo-KTo, QJo",
        "steal": "K7s-K5s, Q8s, J8s, 97s, 86s, 75s, 54s, A8o-A7o, QTo, JTo",
    },
    "BTN": {
        "core": "55+, A2s+, K9s+, Q9s+, J9s+, T9s, 98s, A9o+, KTo+, QTo+, JTo",
        "wide": "44-22, K8s-K2s, Q8s-Q5s, J8s-J7s, T8s-T7s, 97s, 87s-86s, 76s-75s, 65s-64s, 54s,"
        " A8o-A2o, K9o-K8o, Q9o, J9o, T9o",
        "steal": "Q4s-Q2s, J6s-J4s, T6s, 96s, 85s, 74s, 63s, 53s, 43s, K7o-K5o, Q8o, J8o, T8o, 98o,"
        " 87o",
    },
    "SB": {
        "core": "66+, A2s+, K8s+, Q9s+, J9s+, T9s, A8o+, KTo+, QJo",
        "wide": "55-22, K7s-K2s, Q8s-Q6s, J8s, T8s, 98s, 97s, 87s, 76s, 65s, 54s, A7o-A2o, K9o, QTo,"
        " JTo",
        "steal": "Q5s-Q2s, J7s-J6s, T7s, 86s, 75s, 64s, 53s, K8o-K6o, Q9o, J9o, T9o, 98o",
    },
}
"""Seat -> each group's range."""

_TIGHT = (True, True, True)
_NORMAL = (True, True, False)
_LOOSE = (True, False, False)
OPENS: dict[str, tuple[bool, ...]] = {
    "standard": _NORMAL,
    "tag": _NORMAL,
    "nit": _TIGHT,
    "weak-tight": _TIGHT,
    "lag": _LOOSE,
    "maniac": _LOOSE,
    "station": _LOOSE,
}
"""Table type -> whether each group (in `GROUPS` order) opens."""

TABLE_TEXT = {
    "standard": "open a normal range",
    "tag": "open a normal range",
    "nit": "tight players fold too much, so steal wider",
    "weak-tight": "tight players fold too much, so steal wider",
    "lag": "loose players 3-bet and call a lot, so open only strong hands",
    "maniac": "loose players 3-bet and call a lot, so open only strong hands",
    "station": "calling stations don't fold, so open only hands that play well",
}
GROUP_TEXT = {
    "core": "a strong opening hand",
    "wide": "a normal opening hand",
    "steal": "a steal",
    None: "too weak to open",
}
SIZE = {"SB": 3.0}
"""The chart's open size; 2.5 bb elsewhere."""


@cache
def groups(seat: str) -> dict[str, frozenset[int]]:
    return {g: frozenset(class_of(c) for c in parse_range(t)) for g, t in RANGES[seat].items()}


def group_of(seat: str, cls: int) -> str | None:
    return next((g for g, s in groups(seat).items() if cls in s), None)


def opens(seat: str, table: str, cls: int) -> bool:
    g = group_of(seat, cls)
    return g is not None and OPENS[table][GROUPS.index(g)]


def best_action(seat: str, table: str, cls: int, sizes: tuple[float, ...]) -> str:
    """The chart's play as one of the drill's action names: fold, or the open nearest its size."""
    if not opens(seat, table, cls):
        return "fold"
    size = min(sizes, key=lambda x: abs(x - SIZE.get(seat, 2.5)))
    return f"open to {size:g}"


def grade(seat: str, table: str, cls: int, action: str) -> str:
    """DECISIONS 81's grade: Best, Inaccuracy (a limp where the chart opens) or Wrong."""
    chart = opens(seat, table, cls)
    if action.startswith("open"):
        return "Best" if chart else "Wrong"
    if action == "fold":
        return "Wrong" if chart else "Best"
    return "Inaccuracy" if chart else "Wrong"  # a limp or complete
