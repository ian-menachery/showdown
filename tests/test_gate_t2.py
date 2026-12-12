"""Gate T2 (DECISIONS 77) on the session's first 12 hands; all 200 and the latency are in
test_gate_t2_slow.py."""

import pytest
from gate_t2_check import SEED, frames, run_session
from live_sim import multi_hands

from showdown.live.advisor import Advisor
from showdown.live.overlay import event_lines
from showdown.live.tracker import Tracker


def test_bars_1_to_3_first_hands(tmp_path) -> None:
    counts = run_session(12, tmp_path)
    assert counts["hands"] == 12
    assert all(counts[f"{n} players"] == 3 for n in (3, 4, 5, 6))


@pytest.mark.parametrize("hand", [170, 192])
def test_named_hands_track_from_hero_turn_frames(hand, tmp_path) -> None:
    """170: a raise then folds, its size never seen; 192: an all-in run-out that a search
    branch could not deal (pokerkit's assertion)."""
    _, _, hero, offset, state, text, _ = next(
        h for h in multi_hands(SEED, hand + 1) if h[0] == hand
    )
    tracker = Tracker(Advisor.load(samples=200), tmp_path)
    events = [e for f in frames(text, hero, False, offset) for e in tracker.feed(f)]
    assert [e.kind for e in events].count("written") == 1, [e.text for e in events]
    assert list(tracker.hand.state.stacks) == list(state.stacks)


def test_the_overlay_names_no_heads_up_villain_in_a_multiway_hand() -> None:
    tracker = Tracker(Advisor.load(samples=200), None)
    shown = 0
    for _, n, hero, offset, _, text, _ in multi_hands(SEED, 12):
        for f in frames(text, hero, True, offset):
            for e in tracker.feed(f):
                if e.decision is None:
                    continue
                _, lines, state = event_lines(e)
                assert f"{n}-handed" in state and "  SB " not in state and "  BB " not in state
                assert not any(line.startswith("! preflop line") for line in lines), lines
                shown += 1
    assert shown >= 12
