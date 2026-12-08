"""A solve that failed (not a NoSolve) is tried again on the next ask, not cached forever
(review 2026-12-07, finding 12)."""

from showdown.live.solve import Context, LiveSolves, NoSolve


def _ctx() -> Context:
    return Context((0, 1), "sb", 10.0, (2, 3, 4), (), "srp")


def test_failed_solve_is_retried(monkeypatch) -> None:
    solves = LiveSolves(None)  # type: ignore[arg-type]
    calls = []

    def fake(ctx, street):
        calls.append(street)
        if len(calls) == 1:
            raise RuntimeError("solver timed out")
        return "solved"

    monkeypatch.setattr(solves, "_solve", fake)
    first = solves.future(_ctx(), "flop")
    assert isinstance(first.exception(timeout=5), RuntimeError)
    second = solves.future(_ctx(), "flop")
    assert second.result(timeout=5) == "solved"
    assert solves.future(_ctx(), "flop") is second  # a good result stays cached
    assert len(calls) == 2


def test_no_solve_is_not_retried(monkeypatch) -> None:
    solves = LiveSolves(None)  # type: ignore[arg-type]
    calls = []

    def fake(ctx, street):
        calls.append(street)
        raise NoSolve("left the tree")

    monkeypatch.setattr(solves, "_solve", fake)
    first = solves.future(_ctx(), "flop")
    assert isinstance(first.exception(timeout=5), NoSolve)
    assert solves.future(_ctx(), "flop") is first
    assert len(calls) == 1
