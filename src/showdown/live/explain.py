"""One plain line saying why a call, fold, bet or check was suggested (Goal 2 step 4)."""

from __future__ import annotations

from showdown.live.advisor import CALL_MARGIN, Suggestion

ACTIONS = ("call", "fold", "bet", "check")


def why(s: Suggestion, *, pot_bb: float, to_call_bb: float) -> str | None:
    """None unless the suggestion is a call, fold, bet or check with its equity and bar."""
    if s.action not in ACTIONS or s.equity is None or s.threshold is None:
        return None
    if to_call_bb > 0:
        odds = to_call_bb / (pot_bb + to_call_bb)
        head = (
            f"Facing {to_call_bb:g} bb into {pot_bb:g}: pot odds {odds:.1%} plus a "
            f"{CALL_MARGIN:.0%} margin need {s.threshold:.1%}."
        )
    else:
        head = f"Nothing to call. Betting needs {s.threshold:.1%} equity."
    return f"{head} Your equity is {s.equity:.1%}, so {s.action}."
