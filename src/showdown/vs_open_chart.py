"""A plain chart for six-max drills facing one open raise (DECISIONS 80): our own ranges from
common 100 bb practice, played by the opener's type. It is not a solve, and it ignores the
open's size and the ante.

Each (hero, opener) pair has five disjoint groups, strongest first: premium value, value
3-bets, strong calls, calls and 3-bet bluffs. Every other hand folds.
"""

from __future__ import annotations

from functools import cache

from showdown.equity.cards import class_of
from showdown.equity.ranges import parse_range

GROUPS = ("premium", "value", "strong", "call", "bluff")
PREMIUM = "QQ+, AKs, AKo"


def _pair(value: str, strong: str, call: str, bluff: str) -> dict[str, str]:
    return dict(zip(GROUPS, (PREMIUM, value, strong, call, bluff), strict=True))


_IP_UTG = _pair("", "JJ-TT, AQs, AJs, KQs", "99-66, AQo, ATs, KJs, QJs, JTs, T9s, 98s", "A5s-A4s")
_IP_HJ = _pair(
    "JJ, AQs",
    "TT, AQo, AJs, KQs",
    "99-55, ATs, KJs, KTs, QJs, JTs, T9s, 98s, 87s, AJo, KQo",
    "A5s-A3s",
)
_IP_CO = _pair(
    "JJ-TT, AQs, AJs, KQs, AQo",
    "99, ATs, KJs, QJs, AJo",
    "88-22, A9s-A6s, KTs, K9s, QTs, JTs, J9s, T9s, 98s, 87s, 76s, 65s, ATo, KQo, KJo, QJo",
    "A5s-A2s",
)
_SB_UTG = _pair("JJ, AQs", "TT, AJs, KQs", "99-88", "A5s-A4s")
_SB_HJ = _pair("JJ-TT, AQs, AQo", "99, AJs, KQs", "88-77, ATs, KJs", "A5s-A3s")
_SB_CO = _pair(
    "JJ-99, AQs, AJs, ATs, KQs, AQo",
    "88, KJs, QJs, AJo",
    "77-66, KTs, JTs",
    "A5s-A2s, K9s, QTs, T9s",
)
_SB_BTN = _pair(
    "JJ-99, AQs-ATs, KQs, KJs, AQo, AJo, KQo",
    "88-77, A9s, KTs, QJs, ATo",
    "66-55, JTs, QTs",
    "A5s-A2s, K9s-K8s, Q9s, J9s, T9s, T8s, 98s, 87s",
)
_BB_UTG = _pair(
    "",
    "JJ-TT, AQs, AQo",
    "99-22, AJs-A6s, A3s-A2s, KQs-KTs, QJs-QTs, JTs, T9s, 98s, 87s, 76s, 65s, AJo, KQo",
    "A5s-A4s",
)
_BB_HJ = _pair(
    "JJ, AQs",
    "TT, AQo, AJs, KQs",
    "99-22, ATs-A6s, A2s, KJs-K9s, QJs-Q9s, JTs-J9s, T9s, 98s, 87s, 76s, 65s, 54s, AJo, ATo,"
    " KQo, KJo",
    "A5s-A3s",
)
_BB_CO = _pair(
    "JJ-TT, AQs, AJs, KQs, AQo",
    "99, ATs, KJs, AJo",
    "88-22, A9s-A6s, KTs-K6s, QJs-Q8s, JTs-J8s, T9s-T8s, 98s-97s, 87s-86s, 76s-75s, 65s-64s,"
    " 54s, ATo-A8o, KQo-KTo, QJo-QTo, JTo",
    "A5s-A2s",
)
_BB_BTN = _pair(
    "JJ-99, AQs-ATs, KQs, KJs, AQo, AJo",
    "88-77, A9s, KTs, QJs, ATo, KQo",
    "66-22, A8s-A6s, K9s-K2s, QTs-Q6s, JTs-J7s, T9s-T7s, 98s-96s, 87s-85s, 76s-75s, 65s-64s,"
    " 54s-53s, 43s, A9o-A2o, KJo-K8o, QJo-Q9o, JTo-J9o, T9o, 98o",
    "A5s-A2s",
)
_BB_SB = _pair(
    "JJ-88, AQs-A9s, KQs-KTs, QJs, AQo-ATo, KQo",
    "77-66, A8s, K9s, QTs, JTs, KJo",
    "55-22, A7s-A6s, K8s-K2s, Q9s-Q4s, J9s-J6s, T9s-T6s, 98s-96s, 87s-85s, 76s-74s, 65s-63s,"
    " 54s-53s, 43s, A9o-A2o, KTo-K7o, QJo-Q8o, JTo-J8o, T9o-T8o, 98o, 87o",
    "A5s-A2s",
)

RANGES: dict[tuple[str, str], dict[str, str]] = {
    ("HJ", "UTG"): _IP_UTG,
    ("CO", "UTG"): _IP_UTG,
    ("BTN", "UTG"): _IP_UTG,
    ("CO", "HJ"): _IP_HJ,
    ("BTN", "HJ"): _IP_HJ,
    ("BTN", "CO"): _IP_CO,
    ("SB", "UTG"): _SB_UTG,
    ("SB", "HJ"): _SB_HJ,
    ("SB", "CO"): _SB_CO,
    ("SB", "BTN"): _SB_BTN,
    ("BB", "UTG"): _BB_UTG,
    ("BB", "HJ"): _BB_HJ,
    ("BB", "CO"): _BB_CO,
    ("BB", "BTN"): _BB_BTN,
    ("BB", "SB"): _BB_SB,
}
"""(hero, opener) -> each group's range."""

_STANDARD = ("raise", "raise", "call", "call", "raise")
_WIDE_VALUE = ("raise", "raise", "raise", "call", "fold")
PLAYS: dict[str, tuple[str, ...]] = {
    "standard": _STANDARD,
    "tag": _STANDARD,
    "nit": ("raise", "call", "call", "fold", "fold"),
    "weak-tight": ("raise", "call", "call", "call", "raise"),
    "lag": ("raise", "raise", "raise", "call", "raise"),
    "maniac": _WIDE_VALUE,
    "station": _WIDE_VALUE,
}
"""Opener type -> the play (fold, call or raise, a 3-bet) for each group, in `GROUPS` order."""

GROUP_TEXT = {
    "premium": "a premium hand",
    "value": "a value hand",
    "strong": "a strong hand",
    "call": "a hand that calls",
    "bluff": "a 3-bet bluff (a suited blocker)",
    None: "outside the range",
}
PLAY_TEXT = {
    "standard": "3-bet value and a few bluffs, call the rest of the range",
    "tag": "3-bet value and a few bluffs, call the rest of the range",
    "nit": "a Nit's range is strong: 3-bet only QQ+ and AK, call good hands, fold the rest",
    "weak-tight": "3-bet only QQ+ and AK for value, call good hands, and 3-bet bluffs because it "
    "folds too much",
    "lag": "a loose opener's range is weak: 3-bet your good hands for value, keep the bluffs",
    "maniac": "3-bet your good hands for value; no bluffs, because it 4-bets light",
    "station": "3-bet your good hands for value; no bluffs, because it calls too much",
}


@cache
def groups(hero: str, opener: str) -> dict[str, frozenset[int]]:
    """Each group's hand classes for the pair."""
    return {
        g: frozenset(class_of(c) for c in parse_range(text)) if text else frozenset()
        for g, text in RANGES[(hero, opener)].items()
    }


def group_of(hero: str, opener: str, cls: int) -> str | None:
    return next((g for g, s in groups(hero, opener).items() if cls in s), None)


def play(hero: str, opener: str, kind: str, cls: int) -> str:
    """fold, call or raise (a 3-bet) for the class against an opener of type `kind`."""
    g = group_of(hero, opener, cls)
    return "fold" if g is None else PLAYS[kind][GROUPS.index(g)]


def three_bet_size(hero: str, open_size: float) -> float:
    """3× the open in position, 4× from the blinds."""
    return (4 if hero in ("SB", "BB") else 3) * open_size


def best_action(hero: str, opener: str, kind: str, cls: int, open_size: float) -> str:
    """The chart's play as one of the drill's action names."""
    p = play(hero, opener, kind, cls)
    return f"3-bet to {three_bet_size(hero, open_size):g}" if p == "raise" else p


def grade(hero: str, opener: str, kind: str, cls: int, action: str) -> str:
    """DECISIONS 80's grade: Best, Inaccuracy, Wrong or Blunder."""
    p = play(hero, opener, kind, cls)
    if action == "jam":
        return "Inaccuracy" if group_of(hero, opener, cls) in ("premium", "value") else "Blunder"
    mine = "raise" if action.startswith("3-bet") else action
    if mine == p:
        return "Best"
    if "fold" in (mine, p):
        return "Wrong"
    return "Inaccuracy"
