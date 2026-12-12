"""One read of the table: what the screen reader must deliver (DECISIONS 42).

Until the reader exists (S1), frames come from recorded files or from replaying a hand
history, which is how the tracker is tested and demonstrated.
"""

from __future__ import annotations

import json
import warnings
from collections.abc import Iterator
from dataclasses import asdict, dataclass

from pokerkit import HandHistory

from showdown.equity.cards import cards_str
from showdown.hh.replay import card_id


@dataclass(frozen=True)
class Seat:
    name: str
    stack: float
    """Chips behind."""
    bet: float = 0.0
    """Chips in front of the player on this street."""
    in_hand: bool = True
    """Still holds cards."""
    cards: str | None = None
    """Hole cards when visible: always Ian's, others' only at a showdown."""


@dataclass(frozen=True)
class TableState:
    seats: tuple[Seat, ...]
    hero: int
    """Ian's seat index."""
    button: int
    to_act: int | None
    """The seat whose turn it is, or None."""
    big_blind: float
    small_blind: float
    board: str = ""
    ended: bool = False
    """The hand's result is showing, so the stacks are final."""
    pot: float | None = None
    """The pot as shown, if the reader reads it; checked against the tracker's count."""

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, line: str) -> TableState:
        data = json.loads(line)
        data["seats"] = tuple(Seat(**s) for s in data["seats"])
        return cls(**data)


@dataclass(frozen=True)
class ReadError:
    """What the reader gives instead of a frame it can't read in full (DECISIONS 51, 52)."""

    reason: str


def frame_from_state(
    state,
    hero: int,
    names: list[str],
    big_blind: float,
    small_blind: float,
    known: dict[int, str] | None = None,
    offset: int = 0,
) -> TableState | None:
    """A frame from a pokerkit state, as Ian at player `hero` would see it.

    Player i sits at seat (i + offset) mod n. Heads-up, player 0 is the BB and player 1 the
    SB, who holds the button; with 3 or more, player 0 is the SB and the last player holds it.
    Cards stay on the table once seen: `known` holds them, and this adds any newly visible.
    None until Ian's cards are seen.
    """
    n = len(state.stacks)
    known = {} if known is None else known
    holes = state.hole_cards
    for i in range(n):
        shown = i == hero or (len(holes[i]) == 2 and all(state.hole_card_statuses[i]))
        if shown and len(holes[i]) == 2 and None not in (card_id(c) for c in holes[i]):
            known[i] = cards_str(card_id(c) for c in holes[i])
    if hero not in known:
        return None
    seats: list[Seat | None] = [None] * n
    for i in range(n):
        seats[(i + offset) % n] = Seat(
            names[i],
            float(state.stacks[i]),
            float(state.bets[i]),
            bool(state.statuses[i]),
            known.get(i),
        )
    board = cards_str(card_id(slot[0]) for slot in state.board_cards)
    actor = state.actor_index if state.status else None
    return TableState(
        tuple(seats),
        (hero + offset) % n,
        (1 if n == 2 else n - 1 + offset) % n,
        None if actor is None else (actor + offset) % n,
        big_blind,
        small_blind,
        board,
        not state.status,
    )


def frames_from_history(
    hh: HandHistory, hero_seat: str | int, *, every_change: bool = True, offset: int = 0
) -> Iterator[TableState]:
    """Frames of a recorded hand: one after every change, or only at Ian's turns and the end.

    Heads-up, `hero_seat` is "sb" or "bb"; with 3 or more players it is Ian's pokerkit player.
    """
    hero = {"bb": 0, "sb": 1}[hero_seat] if isinstance(hero_seat, str) else hero_seat
    names = (
        list(hh.players) if hh.players else [f"p{i + 1}" for i in range(len(hh.starting_stacks))]
    )
    blinds = [float(b) for b in hh.blinds_or_straddles if b]
    big, small = max(blinds), min(blinds)
    last, known = None, {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for state in hh:
            frame = frame_from_state(state, hero, names, big, small, known, offset)
            if frame is None:
                continue
            if frame == last:
                continue
            if every_change or frame.ended or frame.to_act == frame.hero:
                yield frame
            last = frame
