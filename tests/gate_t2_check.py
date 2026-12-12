"""Gate T2's checks (DECISIONS 77), run on a few hands by test_gate_t2.py and on all 200 by
test_gate_t2_slow.py."""

import re
import warnings
from collections import Counter
from pathlib import Path

from live_sim import multi_hands
from pokerkit import HandHistory

from showdown.hh.parse import load_phh
from showdown.hh.replay import replay
from showdown.live.advisor import Advisor
from showdown.live.table import frames_from_history
from showdown.live.tracker import Event, Tracker
from showdown.sixmax_review import classify

SEED = 20261212


def _loads(text: str) -> HandHistory:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return HandHistory.loads(text)


def frames(text: str, hero: int, every_change: bool, offset: int) -> list:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        hh = _loads(text)
        return list(frames_from_history(hh, hero, every_change=every_change, offset=offset))


def _betting(actions: list[str]) -> list[str]:
    """Betting actions and board cards; hole cards and show/muck lines are left out."""
    return [a for a in actions if not a.startswith("d dh") and " sm" not in a]


def _hero_turns(text: str, hero: int) -> list[list[float]]:
    """Pot, amount to call, stacks and bets at each of Ian's turns in the hand itself, in bb."""
    out = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for st in _loads(text):
            if st.status and st.actor_index == hero:
                values = [st.total_pot_amount, st.checking_or_calling_amount, *st.stacks, *st.bets]
                out.append([v / 10 for v in values])
    return out


def _tracked(e: Event) -> list[float]:
    d = e.decision
    return [d.pot_bb, d.to_call_bb, *d.stacks_bb.values(), *d.bets_bb.values()]


def _written(events: list[Event]) -> list[str]:
    return [e.text for e in events if e.kind == "written"]


def _first_preflop(events: list[Event]) -> Event | None:
    for e in events:
        d = e.decision
        if d is not None and d.street == "preflop":
            return e if not any(m.seat == d.seat for m in d.history) else None
    return None


def _check_route(e: Event) -> None:
    """Bar 3: six-max advice preflop, approximate advice postflop, or no suggestion with why."""
    if e.kind == "no suggestion":
        assert e.text.startswith("no suggestion: ") and len(e.text) > 15, e.text
        return
    assert e.kind == "advice", e.kind
    source = e.suggestion.source
    if e.decision.street == "preflop":
        assert "six-max engine" in source, source
    else:
        assert "approximate" in source and re.search(r"\d players", source), source


def run_session(count: int, tmp_path: Path) -> Counter:
    """Bars 1 to 3 on the session's first `count` hands; returns the reported counts."""
    advisor = Advisor.load(samples=200)
    every = Tracker(advisor, tmp_path / "every")
    turns = Tracker(advisor, tmp_path / "turns")
    counts: Counter = Counter()
    for k, n, hero, offset, state, text, actions in multi_hands(SEED, count):
        counts["hands"] += 1
        counts[f"{n} players"] += 1

        # Bar 1: every change is seen; the tracker's hand is the hand.
        events = [e for f in frames(text, hero, True, offset) for e in every.feed(f)]
        (path,) = _written(events)
        assert load_phh(path).parsed == 1, k
        got = re.search(r"^actions = (\[.*\])$", Path(path).read_text(encoding="utf-8"), re.M)
        assert _betting(eval(got.group(1))) == _betting(actions), k
        assert list(every.hand.state.stacks) == list(state.stacks), k
        first = _first_preflop(events)
        if n == 6 and first is not None:  # bar 3's cross-check against Gate W's rules
            skip = classify(replay(_loads(text), f"sim{k}"), f"p{hero + 1}", opens=True)
            assert (skip.cause is None) == (first.kind == "advice"), (k, skip.cause, first.text)
            counts[f"six-handed first decisions: {skip.cause or 'six-max advice'}"] += 1

        # Bar 2: only Ian's turns and the end are seen.
        expected = _hero_turns(text, hero)
        events = [e for f in frames(text, hero, False, offset) for e in turns.feed(f)]
        if not expected:
            counts["Ian never acts"] += 1
            assert not _written(events), k
            continue
        seen = [e for e in events if e.decision is not None]
        assert len(seen) == len(expected), (k, [e.text for e in events])
        for e, want in zip(seen, expected, strict=True):
            got_values = _tracked(e)
            assert len(got_values) == len(want), k
            assert all(abs(a - b) <= 1e-9 for a, b in zip(got_values, want, strict=True)), k
        (path,) = _written(events)
        assert load_phh(path).parsed == 1, k
        assert list(turns.hand.state.stacks) == list(state.stacks), k
        counts["unseen sizes"] += turns.hand.unseen

        # Bar 3: one routed event per turn.
        for e in seen:
            _check_route(e)
            counts[f"{e.decision.street} {e.kind}"] += 1
    return counts
