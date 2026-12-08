"""A frame whose hero cards are missing or unreadable is "no suggestion", not a crash
(review 2026-12-07, finding 13)."""

import pytest

from showdown.live.table import Seat, TableState
from showdown.live.tracker import Tracker


@pytest.mark.parametrize("cards", [None, "", "??", "Ax"])
def test_unreadable_hero_cards_do_not_crash(cards) -> None:
    frame = TableState(
        (Seat("a", 995, 5, True, None), Seat("b", 990, 10, True, cards)),
        hero=1,
        button=0,
        big_blind=10,
        small_blind=5,
        to_act=1,
    )
    events = Tracker(None).feed(frame)  # type: ignore[arg-type]
    assert [e.kind for e in events] == ["no suggestion"]
    assert "hero cards" in events[0].text
