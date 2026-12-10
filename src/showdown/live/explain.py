"""One plain line saying why an action was suggested (Goal 2 step 4, DECISIONS 74)."""

from __future__ import annotations

from showdown.live.advisor import CALL_MARGIN, Suggestion

ACTIONS = ("call", "fold", "bet", "check")


def why(s: Suggestion, *, pot_bb: float, to_call_bb: float) -> str | None:
    """Pot odds against equity for a call, fold, bet or check; else the mix or the EVs; else None."""
    if s.action not in ACTIONS or s.equity is None or s.threshold is None:
        if s.action and s.mix:
            plays = ", ".join(f"{a} {p:.0%}" for a, p in s.mix.items() if p >= 0.005)
            who = "model" if s.street == "preflop" else "solve"
            return f"The {who} plays {plays}, so {s.action}."
        if s.action and s.evs:
            evs = ", ".join(f"{a} {v:+.2f} bb" for a, v in s.evs.items())
            return f"EV: {evs}, so {s.action}."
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
