"""The /live reasoning line: why this action, from pot odds and equity (Goal 2 step 4)."""

from __future__ import annotations

from showdown.live.advisor import Suggestion
from showdown.live.explain import why


def s(action, equity, threshold):
    return Suggestion(street="flop", action=action, equity=equity, threshold=threshold)


def test_facing_a_bet_gives_pot_odds_and_the_verdict() -> None:
    text = why(s("call", 0.42, 0.3833), pot_bb=10, to_call_bb=5)
    assert "5 bb into 10" in text and "33.3%" in text and "5%" in text
    assert "38.3%" in text and "42.0%" in text and text.endswith("so call.")


def test_fold_says_fold() -> None:
    assert why(s("fold", 0.20, 0.3833), pot_bb=10, to_call_bb=5).endswith("so fold.")


def test_no_bet_to_face() -> None:
    text = why(s("bet", 0.71, 0.60), pot_bb=8, to_call_bb=0)
    assert text.startswith("Nothing to call.") and "60.0%" in text and text.endswith("so bet.")
    assert why(s("check", 0.31, 0.60), pot_bb=8, to_call_bb=0).endswith("so check.")


def test_push_fold_says_what_the_jam_earns() -> None:
    jam = Suggestion(street="preflop", action="jam", evs={"jam": 0.42, "fold": -0.5})
    assert why(jam, pot_bb=1.5, to_call_bb=0.5) == "EV: jam +0.42 bb, fold -0.50 bb, so jam."


def test_a_mix_says_how_often_each_action_is_played() -> None:
    mix = {"raise": 0.7, "call": 0.3, "fold": 0.001}
    preflop = Suggestion(street="preflop", action="raise", size_bb=2.5, mix=mix)
    said = why(preflop, pot_bb=1.5, to_call_bb=0.5)
    assert said == "The model plays raise 70%, call 30%, so raise."
    river = Suggestion(street="river", action="bet", equity=0.6, mix={"bet": 0.55, "check": 0.45})
    assert why(river, pot_bb=10, to_call_bb=0) == "The solve plays bet 55%, check 45%, so bet."


def test_no_line_without_equity_or_a_basic_action() -> None:
    assert why(Suggestion(street="preflop", action="jam"), pot_bb=1.5, to_call_bb=0) is None
    assert why(s("jam", 0.5, 0.4), pot_bb=10, to_call_bb=5) is None
    assert why(s(None, 0.5, None), pot_bb=10, to_call_bb=0) is None
