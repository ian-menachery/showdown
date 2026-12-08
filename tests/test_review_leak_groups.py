"""Unopened and limped spots are separate leaks, so each gets its own lesson card
(review 2026-12-07, finding 8)."""

from showdown import sixmax_review as V


def _decision(limpers: int) -> V.Decision:
    return V.Decision(
        source="x",
        seat="BTN",
        limpers=limpers,
        family="sixmax",
        action="fold",
        best="raise",
        grade="Blunder",
        bb_lost=1.0,
        limpers_type="standard",
        table_type="standard",
    )


def test_unopened_and_limped_are_separate_leaks() -> None:
    decisions = [_decision(0) for _ in range(3)] + [_decision(2) for _ in range(3)]
    summary = V.summarize_typed(decisions, {}, "hero")
    lessons = sorted(leak["lesson"] for leak in summary["leaks"])
    assert [leak["count"] for leak in summary["leaks"]] == [3, 3]
    assert len(set(lessons)) == 2
    assert "dont-fold-behind-limpers" in lessons
