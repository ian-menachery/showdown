"""Postflop drills from the solved flop library (Goal 3 step 6, DECISIONS 68).

A drill is one solved flop, one of the four reported nodes the solver reached, and one hand from
that node's range. The library stores frequencies, not EVs, so the grade comes from how often the
solver plays the action you chose.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from showdown.postflop import library

CORRECT_MIN = 20
"""A non-best action the solver plays at least this often (percent) is Correct."""
BLUNDER_BELOW = 5
"""An action the solver plays under this often (percent) is a Blunder."""

NODE_TEXT = {
    "": "You are out of position and act first on the flop.",
    "Check": "You are in position. Your opponent checked.",
    "Bet": "You are in position. Your opponent bet.",
    "Check Bet": "You are out of position. You checked and your opponent bet.",
}


NODE_SHORT = {
    "": "OOP first to act",
    "Check": "IP after a check",
    "Bet": "IP facing a bet",
    "Check Bet": "OOP facing a bet",
}


def spot_name(spot: str, node: str) -> str:
    return f"postflop {spot}, {NODE_SHORT[node]}"


class LibraryEmpty(ValueError):
    """No flop is solved for this spot yet."""


@dataclass(frozen=True)
class PostflopDrill:
    spot: str
    flop: str
    node: str
    player: str
    hand: str
    actions: tuple[str, ...]
    freqs: tuple[int, ...]
    """The solver's whole-percent frequency of each action for this hand."""


def grade(drill: PostflopDrill, action: str) -> tuple[str, int]:
    """(label, the solver's frequency of `action`): Best, Correct, Wrong or Blunder."""
    freq = drill.freqs[drill.actions.index(action)]
    if freq == max(drill.freqs):
        return "Best", freq
    if freq >= CORRECT_MIN:
        return "Correct", freq
    return ("Blunder" if freq < BLUNDER_BELOW else "Wrong"), freq


class PostflopTrainer:
    def __init__(self, spot: str = "SRP100", seed: int = 0) -> None:
        self.spot = spot
        self.rng = random.Random(seed)
        done = library.manifest(spot)
        if not done:
            raise LibraryEmpty(
                f"no {spot} flops are solved yet: run `showdown postflop library build --spot {spot}` "
                "on AC power"
            )
        self.flops = sorted(done)
        self.weights = [done[f]["weight"] for f in self.flops]

    def next(self) -> PostflopDrill:
        flop = self.rng.choices(self.flops, self.weights)[0]
        data = library.load(self.spot, flop)
        nodes = {k: v for k, v in sorted(data["nodes"].items()) if v["reached"]}
        key = self.rng.choice(list(nodes))
        node = nodes[key]
        hand = self.rng.choice(sorted(node["hands"]))
        return PostflopDrill(
            self.spot,
            flop,
            key,
            node["player"],
            hand,
            tuple(node["actions"]),
            tuple(node["hands"][hand]),
        )
