"""Play sessions: the game logic behind the play page, independent of HTTP (DECISIONS 23, 24).

A session plays hands between a human seat and a bot. Every response is a
plain dict for the JSON API. It never contains the bot's cards before the hand
is over.
"""

from __future__ import annotations

import json
import random
import re
import time
from collections import Counter
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path

import numpy as np

from showdown import clubwpt, lessons
from showdown import open_chart as O
from showdown import sixmax as S
from showdown import sixmax_drill as D
from showdown import vs_open_chart as V
from showdown.bot.policy import Grade, LeducStrategy, PushFoldStrategy, act
from showdown.engine.pokerkit_adapter import HandResult, PushFoldHand, deal_cards
from showdown.equity.cards import (
    ALL_COMBOS,
    CLASS_NAMES,
    card_str,
    cards_str,
    class_of,
    make_combo,
    parse_cards,
)
from showdown.exploit import typed_spot
from showdown.games.base import CHANCE, TERMINAL
from showdown.games.leduc import CALL, DECK, FOLD, RAISE, LeducState, card_name
from showdown.postflop import library
from showdown.postflop.drill import NODE_TEXT, PostflopDrill, PostflopTrainer
from showdown.postflop.drill import grade as postflop_grade
from showdown.postflop.drill import spot_name as postflop_spot_name
from showdown.postflop.spot import CHIPS_PER_BB, pot_line

RANDOM_DEPTHS = (2, 20)


class PlayError(ValueError):
    """A request that does not fit the session's state."""


def _summary_line(total: float, count: int) -> float:
    return total / count if count else 0.0


@dataclass
class PushFoldSession:
    strategy: PushFoldStrategy
    seat: str = "alternate"
    """"sb", "bb" or "alternate"."""
    depth_mode: str = "fixed"
    """"fixed" or "random" (an integer from 2 to 20 bb each hand)."""
    depth: int = 10
    rng: random.Random = field(default_factory=random.Random)
    hands: int = 0
    decisions: int = 0
    mistakes: int = 0
    loss: float = 0.0
    net: float = 0.0
    _hand: PushFoldHand | None = None
    _human: str = "sb"
    _events: list[dict] = field(default_factory=list)
    _grades: list[dict] = field(default_factory=list)
    _result: HandResult | None = None

    def __post_init__(self) -> None:
        if self.seat not in ("sb", "bb", "alternate"):
            raise PlayError("seat must be sb, bb or alternate")
        if self.depth_mode not in ("fixed", "random"):
            raise PlayError("depth mode must be fixed or random")
        if not 1 <= int(self.depth) <= 20:
            raise PlayError("depth must be an integer from 1 to 20 bb")
        self.depth = int(self.depth)

    # --- hand flow --------------------------------------------------------------

    def new_hand(self) -> dict:
        if self._hand is not None and self._result is None:
            raise PlayError("finish the current hand first")
        if self.seat == "alternate":
            self._human = "sb" if self.hands % 2 == 0 else "bb"
        else:
            self._human = self.seat
        depth = self.depth if self.depth_mode == "fixed" else self.rng.randint(*RANDOM_DEPTHS)
        self._hand = PushFoldHand(depth, deal_cards(self.rng))
        self.hands += 1
        self._events, self._grades, self._result = [], [], None
        self._run_bot()
        return self.view()

    def act(self, action: str) -> dict:
        hand = self._hand
        if hand is None or self._result is not None or hand.to_act != self._human:
            raise PlayError("it is not your turn")
        if action not in ("fold", "all-in"):
            raise PlayError("action must be fold or all-in")
        allin = action == "all-in"
        cls = hand.sb_class if self._human == "sb" else hand.bb_class
        grade = self.strategy.grade(hand.stack, self._human, cls, allin)
        self._record(grade)
        if self._human == "sb":
            hand.sb_act(allin)
        else:
            hand.bb_act(allin)
        self._events.append({"who": "you", "seat": self._human, "action": action})
        self._run_bot()
        return self.view()

    def _record(self, grade: Grade) -> None:
        self.decisions += 1
        self.loss += grade.loss
        self.mistakes += grade.mistake
        self._grades.append(
            {
                "ev_fold": grade.ev_fold,
                "ev_allin": grade.ev_allin,
                "chosen": grade.chosen,
                "loss": grade.loss,
                "nash_allin": grade.nash_allin,
                "mistake": grade.mistake,
            }
        )

    def _run_bot(self) -> None:
        hand = self._hand
        assert hand is not None
        while hand.to_act is not None and hand.to_act != self._human:
            if hand.to_act == "sb":
                jam = act(self.strategy.push_prob(hand.stack, hand.sb_class), self.rng)
                hand.sb_act(jam)
                self._bot_event("sb", jam)
            else:
                call = act(self.strategy.call_prob(hand.stack, hand.bb_class), self.rng)
                hand.bb_act(call)
                self._bot_event("bb", call)
        if hand.to_act is None:
            self._result = hand.finish()
            sign = 1 if self._human == "sb" else -1
            self.net += sign * self._result.sb_net

    def _bot_event(self, seat: str, allin: bool) -> None:
        self._events.append({"who": "bot", "seat": seat, "action": "all-in" if allin else "fold"})

    # --- views ------------------------------------------------------------------

    def summary(self) -> dict:
        return {
            "game": "pushfold",
            "hands": self.hands,
            "decisions": self.decisions,
            "mistakes": self.mistakes,
            "bb_lost": self.loss,
            "bb_lost_per_decision": _summary_line(self.loss, self.decisions),
            "net_bb": self.net,
        }

    def view(self) -> dict:
        hand = self._hand
        if hand is None:
            return {"game": "pushfold", "summary": self.summary()}
        mine = hand.sb_cards if self._human == "sb" else hand.bb_cards
        cls = hand.sb_class if self._human == "sb" else hand.bb_class
        view: dict = {
            "game": "pushfold",
            "hand": self.hands,
            "depth": hand.stack,
            "seat": self._human,
            "cards": [card_str(c) for c in mine],
            "class": CLASS_NAMES[cls],
            "your_turn": self._result is None and hand.to_act == self._human,
            "events": list(self._events),
            "grades": list(self._grades),
            "summary": self.summary(),
        }
        if self._result is not None:
            r = self._result
            bot = r.bb_cards if self._human == "sb" else r.sb_cards
            sign = 1 if self._human == "sb" else -1
            view["result"] = {
                "bot_cards": [card_str(c) for c in bot],
                "board": [card_str(c) for c in r.board],
                "net_bb": sign * r.sb_net,
            }
        return view


_ACTION_NAMES = {FOLD: "fold", CALL: "call", RAISE: "raise"}


def _labels(state: LeducState) -> dict[str, str]:
    """Display names: a call with nothing to call is a check, a raise into nothing is a bet."""
    facing = state.contrib[state.to_act] < state.contrib[1 - state.to_act]
    return {
        "fold": "fold",
        "call": "call" if facing else "check",
        "raise": "raise" if facing else "bet",
    }


@dataclass
class LeducSession:
    strategy: LeducStrategy
    seat: str = "alternate"
    """"first" (player 0, acts first), "second" or "alternate"."""
    rng: random.Random = field(default_factory=random.Random)
    hands: int = 0
    net: float = 0.0
    _state: LeducState | None = None
    _deal: tuple[int, int, int] = (0, 0, 0)
    _human: int = 0
    _events: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.seat not in ("first", "second", "alternate"):
            raise PlayError("seat must be first, second or alternate")

    def new_hand(self) -> dict:
        if self._state is not None and self._state.current_player() != TERMINAL:
            raise PlayError("finish the current hand first")
        if self.seat == "alternate":
            self._human = self.hands % 2
        else:
            self._human = 0 if self.seat == "first" else 1
        a, b, public = self.rng.sample(DECK, 3)
        self._deal = (a, b, public)
        self._state = LeducState().child(a).child(b)
        self.hands += 1
        self._events = []
        self._advance()
        return self.view()

    def act(self, action: str) -> dict:
        state = self._state
        if state is None or state.current_player() != self._human:
            raise PlayError("it is not your turn")
        ids = {name: a for a, name in _ACTION_NAMES.items() if a in state.legal_actions()}
        if action not in ids:
            raise PlayError(f"legal actions: {', '.join(ids)}")
        label = _labels(state)[action]
        self._state = state.child(ids[action])
        self._events.append({"who": "you", "action": label})
        self._advance()
        return self.view()

    def _advance(self) -> None:
        """Deal the public card and play the bot until the human acts or the hand ends."""
        while True:
            state = self._state
            assert state is not None
            player = state.current_player()
            if player == CHANCE:
                self._state = state.child(self._deal[2])
                dealt = card_name(self._deal[2])
                self._events.append({"who": "dealer", "action": f"public card {dealt}"})
            elif player == TERMINAL:
                self.net += state.returns()[self._human]
                return
            elif player == self._human:
                return
            else:
                actions = {a: _ACTION_NAMES[a] for a in state.legal_actions()}
                label = _labels(state)
                choice = self.strategy.choose(state.information_state(), actions, self.rng)
                self._state = state.child(choice)
                self._events.append({"who": "bot", "action": label[_ACTION_NAMES[choice]]})

    def summary(self) -> dict:
        return {
            "game": "leduc",
            "hands": self.hands,
            "net_chips": self.net,
            "net_per_hand": _summary_line(self.net, self.hands),
        }

    def view(self) -> dict:
        state = self._state
        if state is None:
            return {"game": "leduc", "summary": self.summary()}
        done = state.current_player() == TERMINAL
        view: dict = {
            "game": "leduc",
            "hand": self.hands,
            "seat": "first" if self._human == 0 else "second",
            "card": card_name(state.private[self._human]),
            "public": card_name(state.public) if state.public is not None else None,
            "pot": sum(state.contrib),
            "your_turn": not done and state.current_player() == self._human,
            "events": list(self._events),
            "summary": self.summary(),
        }
        if view["your_turn"]:
            labels = _labels(state)
            view["actions"] = [
                {"action": _ACTION_NAMES[a], "label": labels[_ACTION_NAMES[a]]}
                for a in state.legal_actions()
            ]
        if done:
            view["result"] = {
                "bot_card": card_name(state.private[1 - self._human]),
                "net_chips": state.returns()[self._human],
                "folded": state.folded is not None,
            }
        return view


# --- the trainer page (DECISIONS 62) ------------------------------------------------

FAMILIES = ("sixmax", "open", "pushfold")
FAMILY_NAMES = {
    "sixmax": "Six-max, unopened or limped",
    "open": "Six-max, facing an open",
    "pushfold": "Push/fold, tournament-style (no ICM)",
}
PUSHFOLD_DEPTHS = (2, 20)
GATE_Z_NOTE = (
    "Facing an open, the engine still leans towards 3-betting (Gate Z and Gate Z2 FAIL, bar 3): "
    "trust folds, calls and value 3-bets; read a close 3-bet with a weak hand as a fold."
)
OPEN_GRADING = "chart"
"""Six-max drills facing an open: graded by the plain chart (DECISIONS 80) or the "engine"."""
UNOPENED_GRADING = "chart"
"""Six-max unopened drills: graded by the opening chart (DECISIONS 81) or the "engine"."""
GATED_OPEN_GRADING = GATED_UNOPENED_GRADING = "engine"
"""Gate U was scored on the engine's grades."""
TIE_BB = 0.10
"""Engine-graded six-max drills: an answer this close to the best grades at least Correct, and the
grid shows it beside the best (DECISIONS 81)."""
GATED_TIE_BB = 0.0
CHART_KINDS = ("fold", "call", "raise", "allin")
_CHARTS = ThreadPoolExecutor(max_workers=1, thread_name_prefix="chart")
"""Range charts build here while a drill is open: a six-max chart takes about 6 s."""


def chart_kind(action: str) -> str:
    """A chart colour: fold, call (check, call, limp, complete), raise (any bet or raise
    short of all-in) or allin."""
    a = action.lower()
    if a == "fold":
        return "fold"
    if a in ("jam", "all-in") or a.startswith("allin"):
        return "allin"
    if " to " in a or a.startswith(("bet", "raise")):
        return "raise"
    return "call"


def _chart_folds(spot: S.Spot | S.OpenSpot, kind: str, cls: int) -> bool | None:
    """The deal's fold rule for chart-graded drills: like a clear fold, a chart fold is shown
    one time in five. None leaves the engine's rule."""
    if isinstance(spot, S.OpenSpot):
        return V.play(spot.seat, spot.opener.seat, kind, cls) == "fold"
    if spot.limpers == 0 and UNOPENED_GRADING == "chart":
        return not O.opens(spot.seat, kind, cls)
    return None


def _chart(hero: str, mixes: dict[str, dict[str, float]], label=str) -> dict:
    """The page's range chart: the 169 classes in grid order (`CLASS_NAMES`), each with its
    actions' shares merged into `CHART_KINDS` for colour and spelled out for the tooltip."""

    def cell(name: str) -> dict:
        mix = {a: s for a, s in mixes.get(name, {}).items() if s > 0}
        if not mix:
            return {"hand": name, "mix": [], "text": "not in range"}
        kinds = Counter()
        for a, s in mix.items():
            kinds[chart_kind(a)] += s
        text = ", ".join(f"{label(a)} {100 * s:.0f}%" for a, s in mix.items())
        return {
            "hand": name,
            "mix": [[k, kinds[k]] for k in CHART_KINDS if k in kinds],
            "text": label(next(iter(mix))) if len(mix) == 1 else text,
        }

    return {"hero": hero, "cells": [cell(n) for n in CLASS_NAMES]}


@dataclass
class _Drill:
    family: str
    combo: tuple
    spot: object
    """A sixmax `Spot` or `OpenSpot`, or an `exploit.TypedSpot`."""
    drill: D.Drill | None = None
    villain: str = ""
    """The push/fold villain's type."""
    seconds: float = 0.0
    repeat: bool = False
    """A drill dealt again because it was missed."""
    chart: Future | None = None
    """The spot's range chart, building in the background once the drill is answered."""


REPEAT_AFTER = 3
"""A missed drill comes back this many drills later, until answered Best or Correct."""
REPEAT_QUEUE_MAX = 10
CLUB_FAMILY_NAMES = {
    "sixmax": "ClubWPT 8-max, unopened or limped",
    "open": "ClubWPT 8-max, facing an open",
}


@dataclass
class SixmaxSession:
    """Drills from the three families, graded on DECISIONS 60's scale. Every response is a
    plain dict for the JSON API; each answered drill is one line in the log."""

    pushfold: PushFoldStrategy
    families: tuple[str, ...] = FAMILIES
    seat: str | None = None
    limpers: int | None = None
    ante: float | None = None
    kind: str | None = None
    """One type for every opponent role, or None for random types."""
    seed: int = 0
    log_dir: Path = D.LOG_DIR
    samples: int = S.SAMPLES
    fmt: str = "sixmax"
    """The table format (DECISIONS 70): sixmax, or clubwpt8 (ClubWPT Gold, DECISIONS 69)."""
    stack: float | None = None
    """clubwpt8's depth in straddles, 50 or 100; None draws one per drill."""
    drills: int = 0
    rows: list[dict] = field(default_factory=list)
    _current: _Drill | None = None
    _result: dict | None = None
    _missed: list[tuple[int, _Drill]] = field(default_factory=list)
    """(drill number when due, drill) for each drill missed and not yet answered right."""
    _epoch: int = 0
    """Counts deals; a chart built for an earlier one stops."""

    def __post_init__(self) -> None:
        if self.fmt not in S.FORMATS:
            raise PlayError("format must be " + " or ".join(S.FORMATS))
        f = self.format = S.FORMATS[self.fmt]
        self.pool = clubwpt.load_pool() if f is S.CLUBWPT8 else None
        kinds = tuple(self.pool.types) if self.pool else S.TYPE_KEYS
        if not self.families or any(fam not in FAMILIES for fam in self.families):
            raise PlayError("family must be sixmax, open or pushfold")
        if self.seat is not None and self.seat not in f.seats:
            raise PlayError(f"seat must be {', '.join(f.seats[:-1])} or {f.seats[-1]}")
        if self.limpers is not None and not 0 <= self.limpers <= 3:
            raise PlayError("limpers must be 0 to 3")
        if self.ante is not None and self.ante not in f.antes:
            raise PlayError("ante must be " + " or ".join(f"{a:g}" for a in f.antes))
        if self.stack is not None and self.stack not in f.stacks:
            raise PlayError("stack must be " + " or ".join(f"{s:g}" for s in f.stacks))
        if self.kind is not None and self.kind not in kinds:
            raise PlayError("type must be one of " + ", ".join(kinds))
        shapes = tuple(
            (s, k) for s, k in f.shapes() if self.seat in (None, s) and self.limpers in (None, k)
        )
        pairs = tuple(p for p in f.open_pairs() if self.seat in (None, p[0]))
        usable = {
            "sixmax": bool(shapes),
            "open": bool(pairs) and self.limpers in (None, 0),
            "pushfold": f is S.SIXMAX
            and self.seat in (None, "SB", "BB")
            and self.limpers in (None, 0),
        }
        self.families = tuple(fam for fam in self.families if usable[fam])
        if not self.families:
            raise PlayError("no drill fits these filters")
        k = self.kind
        self.trainer = D.Trainer(
            self.pool.default_profile() if self.pool else S.load_profiles()["standard"],
            ante=self.ante,
            samples=self.samples,
            seed=self.seed,
            types=True,
            limpers_type=k,
            table_type=k,
            opener_type=k,
            shapes=shapes or f.shapes(),
            pairs=pairs or f.open_pairs(),
            fmt=f,
            stack=self.stack,
            pool=self.pool,
        )
        self.types = self.trainer._types
        self.rng = np.random.default_rng([self.seed, 62])
        self.log_dir = Path(self.log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.log_dir / f"{datetime.now():%Y%m%d-%H%M%S-%f}-trainer.jsonl"

    # --- drills ---------------------------------------------------------------------

    def new_hand(self) -> dict:
        if self._current is not None and self._result is None:
            raise PlayError("answer the current drill first")
        self._epoch += 1  # stops the last drill's chart (`_chart`)
        start = time.perf_counter()
        if self._missed and self._missed[0][0] <= self.drills + 1:
            _, again = self._missed.pop(0)
            self._current, self._result = replace(again, repeat=True), None
            self.drills += 1
            return self.view()
        family = self.families[self.rng.integers(len(self.families))]
        folds = _chart_folds if self.pool is None else None
        if family == "sixmax":
            drill = self.trainer.next(folds)
            current = _Drill(family, drill.combo, drill.spot, drill)
        elif family == "open":
            drill = self.trainer.next_open(folds if OPEN_GRADING == "chart" else None)
            current = _Drill(family, drill.combo, drill.spot, drill)
        else:
            depth = int(self.rng.integers(PUSHFOLD_DEPTHS[0], PUSHFOLD_DEPTHS[1] + 1))
            hero = self.seat.lower() if self.seat else ("sb", "bb")[self.rng.integers(2)]
            villain = self.kind or S.TYPE_KEYS[self.rng.integers(len(S.TYPE_KEYS))]
            combo = ALL_COMBOS[self.rng.integers(len(ALL_COMBOS))]
            p = self.pushfold
            spot = typed_spot(
                p.solution, p.matrix, depth, hero, self.types[villain], class_of(combo)
            )
            current = _Drill(family, combo, spot, villain=villain)
        current.seconds = time.perf_counter() - start
        self._current, self._result = current, None
        self.drills += 1
        return self.view()

    def _chart_of(self, c: _Drill) -> str | None:
        """Which plain chart grades the drill: "open" facing an open (DECISIONS 80), "unopened"
        (DECISIONS 81), or None for the engine. ClubWPT keeps the engine."""
        if self.pool is not None:
            return None
        if c.family == "open" and OPEN_GRADING == "chart":
            return "open"
        if c.family == "sixmax" and c.spot.limpers == 0 and UNOPENED_GRADING == "chart":
            return "unopened"
        return None

    def _chart(self, c: _Drill, epoch: int) -> dict:
        """Each class's best action in the drill's spot: the plain chart's facing an open, the
        engine's for other six-max drills, the typed push/fold spot's for push/fold. Either way
        the drill's own class matches its grade. It stops once the next drill is dealt, so it
        never slows a deal."""
        hero, chart = CLASS_NAMES[class_of(c.combo)], self._chart_of(c)
        if chart:
            spot = c.spot
            if chart == "open":
                kind = c.drill.opener_type
                best = (
                    V.best_action(spot.seat, spot.opener.seat, kind, i, spot.size)
                    for i in range(169)
                )
            else:
                best = (
                    O.best_action(spot.seat, c.drill.table_type, i, spot.sizes) for i in range(169)
                )
            mixes = {name: {b: 1.0} for name, b in zip(CLASS_NAMES, best, strict=True)}
            note = "The chart for this spot. Yours is outlined; hover for the play."
            return _chart(hero, mixes) | {"note": note}
        if c.family == "pushfold":
            t, p = c.spot, self.pushfold
            kind = self.types[c.villain]
            answers = (
                typed_spot(p.solution, p.matrix, t.depth, t.hero, kind, i) for i in range(169)
            )
        else:
            answers = self.trainer.chart(c.drill)
        tie = TIE_BB if c.family == "sixmax" and self.pool is None else 0.0
        ties = []
        for a in answers:
            if self._epoch != epoch:
                raise PlayError("moved on to the next drill")
            near = []
            if tie:  # engine answers: every action within TIE_BB of the best (DECISIONS 81)
                top = float(a.ev[a.actions.index(a.best)])
                near = [n for n, e in zip(a.actions, a.ev, strict=True) if top - e <= tie]
            ties.append([a.best] + [n for n in near if n != a.best])
        mixes = {n: dict.fromkeys(t, 1.0 / len(t)) for n, t in zip(CLASS_NAMES, ties, strict=True)}
        out = _chart(hero, mixes)
        for cell, t in zip(out["cells"], ties, strict=True):
            if len(t) > 1:
                cell["text"] = "Close: " + " or ".join(t)
        return out

    def chart(self) -> Future:
        """The answered drill's range chart; it may still be building."""
        if self._current is None or self._result is None:
            raise PlayError("answer the drill first")
        return self._current.chart

    def _actions(self) -> list[str]:
        c = self._current
        return list(c.spot.ev) if c.family == "pushfold" else c.drill.answer.actions

    def act(self, action: str) -> dict:
        c = self._current
        if c is None or self._result is not None:
            raise PlayError("deal a drill first")
        if action not in self._actions():
            raise PlayError("actions: " + ", ".join(self._actions()))
        cls = class_of(c.combo)
        if c.family == "pushfold":
            result = self._grade_pushfold(c, action)
        else:
            result = self._grade_sixmax(c, action, cls)
        self._result = result
        row = self._row(c, action, result)
        with self.log_path.open("a", encoding="utf-8", newline="\n") as log:
            log.write(json.dumps(row) + "\n")
        self.rows.append(row)
        if result["label"] not in ("Best", "Correct") and len(self._missed) < REPEAT_QUEUE_MAX:
            self._missed.append((self.drills + REPEAT_AFTER, c))
        c.chart = _CHARTS.submit(self._chart, c, self._epoch)
        return self.view()

    def _grade_chart(self, c: _Drill, action: str, cls: int) -> dict:
        """DECISIONS 80: the plain chart's grade, with no EVs and no bb lost."""
        spot, kind = c.spot, c.drill.opener_type
        hero, opener = spot.seat, spot.opener.seat
        best = V.best_action(hero, opener, kind, cls, spot.size)
        std = V.best_action(hero, opener, "standard", cls, spot.size)
        group = V.GROUP_TEXT[V.group_of(hero, opener, cls)]
        hand = CLASS_NAMES[cls]
        verb = {"fold": "folds", "call": "calls"}.get(best, best.replace("3-bet", "3-bets"))
        lesson = lessons.lesson_for(c.family, hero, 0, S.kind(action), S.kind(best))
        return {
            "label": V.grade(hero, opener, kind, cls, action),
            "lost": 0.0,
            "pct": 0.0,
            "best": best,
            "tier": "chart",
            "ev": [],
            "why": [
                f"The chart {verb}: {hand} is {group} for the {hero} against a {opener} open.",
                f"Against {self.types[kind].name}: {V.PLAY_TEXT[kind]}.",
            ],
            "standard": f"Against a standard opener the chart would {std}.",
            "band": [],
            "lesson": lessons.card(lesson),
            "chart": True,
        }

    def _grade_opening(self, c: _Drill, action: str, cls: int) -> dict:
        """DECISIONS 81: the opening chart's grade, with no EVs and no bb lost."""
        spot, table = c.spot, c.drill.table_type
        best = O.best_action(spot.seat, table, cls, spot.sizes)
        verb = "folds" if best == "fold" else best.replace("open", "opens")
        group = O.GROUP_TEXT[O.group_of(spot.seat, cls)]
        std = O.best_action(spot.seat, "standard", cls, spot.sizes)
        lesson = lessons.lesson_for(c.family, spot.seat, 0, S.kind(action), S.kind(best))
        return {
            "label": O.grade(spot.seat, table, cls, action),
            "lost": 0.0,
            "pct": 0.0,
            "best": best,
            "tier": "chart",
            "ev": [],
            "why": [
                f"The chart {verb}: {CLASS_NAMES[cls]} is {group} from the {spot.seat}.",
                f"With {self.types[table].name} players behind: {O.TABLE_TEXT[table]}.",
            ],
            "standard": f"With a standard table behind the chart would {std}.",
            "band": [],
            "lesson": lessons.card(lesson),
            "chart": True,
        }

    def _grade_sixmax(self, c: _Drill, action: str, cls: int) -> dict:
        chart = self._chart_of(c)
        if chart == "open":
            return self._grade_chart(c, action, cls)
        if chart == "unopened":
            return self._grade_opening(c, action, cls)
        a, spot, d = c.drill.answer, c.spot, c.drill
        g = S.grade(a, action, spot.pot)
        if self.pool is None and g.lost <= TIE_BB and g.label not in ("Best", "Correct"):
            g = replace(g, label="Correct")  # a near-tie (DECISIONS 81)
        if c.family == "open":
            std_spot = replace(spot, opener=self.trainer.opener(spot.opener.seat, "standard"))
            limpers = 0
        else:
            std_spot, limpers = spot, spot.limpers
        std = self.trainer.answer(std_spot, self.trainer.compose("standard", "standard"), cls)
        std_ev = float(std.ev[std.actions.index(std.best)])
        seat = "BB" if spot.seat == spot.fmt.option else spot.seat  # the option, for the lesson
        lesson = lessons.lesson_for(c.family, seat, limpers, S.kind(action), S.kind(a.best))
        return {
            "label": g.label,
            "lost": g.lost,
            "pct": g.pct,
            "best": a.best,
            "tier": a.tier,
            "ev": [
                {"action": n, "ev": float(e), "pct": 100 * float(e) / spot.pot}
                for n, e in zip(a.actions, a.ev, strict=True)
            ],
            "why": S.why(d.deal, d.table, cls, a, action),
            "standard": f"Against a standard player you'd {std.best} "
            f"({std_ev:+.2f} {spot.fmt.unit}).",
            "band": S.band_note(a),
            "lesson": lessons.card(lesson),
        }

    def _grade_pushfold(self, c: _Drill, action: str) -> dict:
        t = c.spot
        g = t.grade(action)
        p = self.pushfold
        cls = class_of(c.combo)
        std = typed_spot(p.solution, p.matrix, t.depth, t.hero, self.types["standard"], cls)
        name = self.types[c.villain].name
        verb = "calls" if t.hero == "sb" else "jams"
        other = next(a for a in t.ev if a != t.best)
        why = [
            f"{name} {verb} the top {t.width:.0f}% of hands. {t.best} {t.ev[t.best]:+.2f} bb, "
            f"{other} {t.ev[other]:+.2f} bb. Nash would {t.nash}."
        ]
        band = [
            f"Band: the villain's width {max(1, t.width - 10):.0f}% to "
            f"{min(100, t.width + 10):.0f}% of hands."
        ]
        if t.band_winners:
            band.append("  " + ", ".join(sorted(t.band_winners)) + " wins somewhere in it.")
        return {
            "label": g.label,
            "lost": g.lost,
            "pct": g.pct,
            "best": t.best,
            "tier": "",
            "ev": [{"action": n, "ev": e, "pct": 100 * e / t.pot} for n, e in t.ev.items()],
            "why": why,
            "standard": f"Against a standard player (Nash's width, {std.width:.0f}%) you'd "
            f"{std.best} ({std.ev[std.best]:+.2f} bb).",
            "band": band,
            "lesson": lessons.card("pushfold-vs-types"),
        }

    def _row(self, c: _Drill, action: str, result: dict) -> dict:
        row = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "family": c.family,
            "hand": cards_str(c.combo),
            "class": CLASS_NAMES[class_of(c.combo)],
            "action": action,
            "grade": result["label"],
            "bb_lost": result["lost"],
            "pct_lost": result["pct"],
            "best": result["best"],
            "tier": result["tier"],
            "ev": {e["action"]: e["ev"] for e in result["ev"]},
            "seconds": c.seconds,
        }
        spot = c.spot
        if c.family == "pushfold":
            row |= {"seat": spot.hero.upper(), "depth": spot.depth, "villain_type": c.villain}
        else:
            row |= {"seat": spot.seat, "ante": spot.ante, "table_type": c.drill.table_type}
            if self.pool is not None:
                row |= {"format": self.fmt, "stack": spot.stack}
            if c.family == "open":
                row |= {
                    "opener": spot.opener.seat,
                    "open": spot.size,
                    "opener_type": c.drill.opener_type,
                }
            else:
                row |= {"limpers": spot.limpers, "limpers_type": c.drill.limpers_type}
        return row

    # --- views --------------------------------------------------------------------------

    def summary(self) -> dict:
        rows = self.rows
        grades = Counter(r["grade"] for r in rows)
        missed = [r for r in rows if r["grade"] != "Best"]
        by_type = Counter(
            r.get("villain_type") or r.get("opener_type") or r.get("table_type") for r in missed
        )
        return {
            "game": "trainer",
            "drills": len(rows),
            "grades": {label: grades[label] for label in S.LABELS},
            "accuracy": (grades["Best"] + grades["Correct"]) / len(rows) if rows else 0.0,
            "bb_lost": sum(r["bb_lost"] for r in rows),
            "misses_by_spot": dict(Counter(_spot_name(r) for r in missed).most_common()),
            "misses_by_type": {self.types[k].name: n for k, n in by_type.most_common() if k},
            "log": str(self.log_path),
        }

    def _seats(self) -> list[dict]:
        c = self._current
        roles: dict[str, tuple[str, str | None]] = {}
        bets = dict(self.format.posts)  # chips in front of each seat before the hero acts
        if c.family == "pushfold":
            hero = c.spot.hero.upper()
            villain = "BB" if hero == "SB" else "SB"
            roles = {hero: ("you", None), villain: ("villain", c.villain)}
            stack = float(c.spot.depth)
            if hero == "BB":
                bets["SB"] = stack  # the SB jammed
        else:
            spot, drill = c.spot, c.drill
            roles[spot.seat] = ("you", None)
            stack = spot.stack
            for kind, seat in spot.opponents():
                if kind == "limper":
                    roles[seat] = ("limper", drill.limpers_type)
                    bets[seat] = self.format.limp
                elif kind == "opener":
                    roles[seat] = ("opener", drill.opener_type)
                    bets[seat] = spot.size
                else:
                    roles[seat] = ("behind", drill.table_type)
        out = []
        for seat in self.format.seats:
            role, kind = roles.get(seat, ("folded", None))
            bet = bets.get(seat, 0.0)
            entry = {"seat": seat, "role": role, "bet": bet, "stack": stack - bet}
            if kind:
                t = self.types[kind]
                card = self.pool.type_card(kind) if self.pool else S.type_card(t)
                entry |= {"type": kind, "type_name": t.name, "card": card}
            out.append(entry)
        return out

    def view(self) -> dict:
        c = self._current
        club = {"unit": self.format.unit}
        if self.pool is not None:
            club["limits"] = clubwpt.LIMITS
        if c is None:
            return {"game": "trainer", "summary": self.summary(), **club}
        hand = CLASS_NAMES[class_of(c.combo)]
        names = CLUB_FAMILY_NAMES if self.pool else FAMILY_NAMES
        view: dict = {
            "game": "trainer",
            **club,
            "drill": self.drills,
            "repeat": c.repeat,
            "family": c.family,
            "family_name": names[c.family],
            "cards": [card_str(x) for x in c.combo],
            "hand": hand,
            "seats": self._seats(),
            "actions": [{"action": a, "label": a[0].upper() + a[1:]} for a in self._actions()],
            "your_turn": self._result is None,
            "summary": self.summary(),
        }
        if c.family == "pushfold":
            t = c.spot
            role = "SB: jam or fold" if t.hero == "sb" else "BB: the SB jams; call or fold"
            view |= {
                "prompt": f"Heads-up, {t.depth} bb deep. Jam or fold?"
                if t.hero == "sb"
                else f"The small blind went all-in for {t.depth} bb. Call or fold?",
                "headline": f"{t.depth} bb heads-up, you are the {role}. Tournament-style, no ICM.",
                "pot": t.pot,
                "ranges": [
                    f"Villain: {S.type_card(self.types[c.villain])}",
                    f"It {'calls' if t.hero == 'sb' else 'jams'} the top {t.width:.0f}% of hands "
                    "by equity: Nash's width times its type's ratio (DECISIONS 60).",
                ],
            }
        else:
            spot, drill = c.spot, c.drill
            if c.family == "open":
                lines = S.describe_open(
                    spot, drill.profile, hand, self.types[drill.opener_type].name
                )
                if not self._chart_of(c):
                    view["note"] = GATE_Z_NOTE
                view["prompt"] = f"The {spot.opener.seat} raised to {spot.size:g} {spot.fmt.unit}."
            else:
                lines = S.describe_spot(spot, drill.profile, hand)
                k = spot.limpers
                view["prompt"] = (
                    f"{('One', 'Two', 'Three')[k - 1]} player{'s' * (k > 1)} limped."
                    if k
                    else "Everyone folded to you."
                )
            if self.pool is not None:
                lines.insert(2, f"Player types {clubwpt.SOURCE}; the pool mix is Ian's notes.")
            view |= {"headline": lines[0], "pot": round(spot.pot, 2), "ranges": lines[1:]}
        if self._result is not None:
            view["result"] = self._result
        return view


def _spot_name(row: dict) -> str:
    if row["family"] == "postflop":
        return postflop_spot_name(row["spot"], row["node"])
    if row["family"] == "pushfold":
        return f"push/fold {row['seat']}"
    club = f"ClubWPT {row['stack']:g} str " if row.get("format") == "clubwpt8" else ""
    if row["family"] == "open":
        return f"{club}{row['seat']} vs {row['opener']} open"
    k = row["limpers"]
    return f"{club}{row['seat']}, " + (f"{k} limper{'s' * (k != 1)}" if k else "unopened")


_SIZED = re.compile(r"(Bet|Raise|AllIn)\((\d+)\)")


def _class_name(combo: str) -> str:
    """A combo like "AhKd" as its class, "AKo"."""
    return CLASS_NAMES[class_of(make_combo(*parse_cards(combo)))]


def _size_label(action: str) -> str:
    """A library action as the page shows it: the solver sizes in chips of 0.1 bb."""
    m = _SIZED.fullmatch(action)
    if m is None:
        return action
    bb = f"{int(m[2]) / CHIPS_PER_BB:g} bb"
    return {"Bet": f"Bet {bb}", "Raise": f"Raise to {bb}", "AllIn": f"All-in {bb}"}[m[1]]


@dataclass
class PostflopSession:
    """Postflop drills from the solved flop library, graded by the solver's frequency (DECISIONS
    68). Shaped like `SixmaxSession`, so the trainer page renders it the same way."""

    spot: str = "SRP100"
    seed: int = 0
    log_dir: Path = D.LOG_DIR
    drills: int = 0
    rows: list[dict] = field(default_factory=list)
    _current: PostflopDrill | None = None
    _repeat: bool = False
    _result: dict | None = None
    _pending: Future | None = None
    """The current drill's range chart (`_chart`)."""
    _missed: list[tuple[int, PostflopDrill]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.trainer = PostflopTrainer(self.spot, self.seed)
        self.log_dir = Path(self.log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.log_dir / f"{datetime.now():%Y%m%d-%H%M%S-%f}-postflop.jsonl"

    def new_hand(self) -> dict:
        if self._current is not None and self._result is None:
            raise PlayError("answer the current drill first")
        self._repeat = bool(self._missed and self._missed[0][0] <= self.drills + 1)
        self._current = self._missed.pop(0)[1] if self._repeat else self.trainer.next()
        self._result = None
        self.drills += 1
        return self.view()

    def _chart(self, c: PostflopDrill) -> dict:
        """The solver's mix for each class in the node's range, averaged over its combos."""
        node = library.load(c.spot, c.flop)["nodes"][c.node]
        rows: dict[str, list] = {}
        for combo, freqs in node["hands"].items():
            rows.setdefault(_class_name(combo), []).append(freqs)
        mixes = {
            name: {
                a: sum(col) / (100 * len(fs))
                for a, col in zip(c.actions, zip(*fs, strict=True), strict=True)
            }
            for name, fs in rows.items()
        }
        return _chart(_class_name(c.hand), mixes, _size_label)

    def chart(self) -> Future:
        """The answered drill's range chart; it may still be building."""
        if self._current is None or self._result is None:
            raise PlayError("answer the drill first")
        return self._pending

    def _table(self, c: PostflopDrill) -> tuple[list[dict], float]:
        """(both seats, the pot) on the flop: heads-up the BB is out of position and the button
        in it; when you face a bet, the opponent's chips are the bet its parent node made."""
        pot_type, depth = library.SPOTS[c.spot]
        put_in = float(pot_line(depth, pot_type)[1])
        bet = 0.0
        if c.node.endswith("Bet"):
            parent = c.node.rsplit(" ", 1)[0] if " " in c.node else ""
            actions = library.load(c.spot, c.flop)["nodes"].get(parent, {}).get("actions", [])
            sizes = [m for a in actions if (m := _SIZED.fullmatch(a)) and m[1] == "Bet"]
            bet = int(sizes[0][2]) / CHIPS_PER_BB if sizes else 0.0
        them = {"Check": "checked", "Bet": "bet", "Check Bet": "bet"}.get(c.node, "behind")
        oop = c.node in ("", "Check Bet")
        roles = {"BB": "you" if oop else them, "BTN": them if oop else "you"}
        seats = []
        for seat, role in roles.items():
            chips = 0.0 if role == "you" else bet
            seats.append(
                {"seat": seat, "role": role, "bet": chips, "stack": depth - put_in - chips}
            )
        return seats, 2 * put_in + bet

    def act(self, action: str) -> dict:
        c = self._current
        if c is None or self._result is not None:
            raise PlayError("deal a drill first")
        names = {_size_label(a): a for a in c.actions}
        action = names.get(action, action)
        if action not in c.actions:
            raise PlayError("actions: " + ", ".join(names))
        label, freq = postflop_grade(c, action)
        best = c.actions[c.freqs.index(max(c.freqs))]
        mix = ", ".join(f"{_size_label(a)} {f}%" for a, f in zip(c.actions, c.freqs, strict=True))
        self._result = {
            "label": label,
            "lost": 0.0,
            "pct": 0.0,
            "best": _size_label(best),
            "tier": "",
            "freq": freq,
            "ev": [
                {"action": _size_label(a), "ev": 0.0, "pct": 0.0, "freq": f}
                for a, f in zip(c.actions, c.freqs, strict=True)
            ],
            "why": [
                f"The solver plays {c.hand} as: {mix}.",
                f"You chose {_size_label(action)}: {freq}%.",
            ],
            "standard": "",
            "band": [],
            "lesson": {
                "title": "Mixed strategies",
                "summary": "The solver often mixes. Any action it plays 20% or more is a fine play.",
                "path": "",
                "text": "",
            },
        }
        row = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "family": "postflop",
            "spot": self.spot,
            "flop": c.flop,
            "node": c.node,
            "hand": c.hand,
            "action": action,
            "grade": label,
            "bb_lost": 0.0,
            "pct_lost": 0.0,
            "freq": freq,
            "best": best,
        }
        with self.log_path.open("a", encoding="utf-8", newline="\n") as log:
            log.write(json.dumps(row) + "\n")
        self.rows.append(row)
        if label not in ("Best", "Correct") and len(self._missed) < REPEAT_QUEUE_MAX:
            self._missed.append((self.drills + REPEAT_AFTER, c))
        self._pending = _CHARTS.submit(self._chart, c)
        return self.view()

    def summary(self) -> dict:
        grades = Counter(r["grade"] for r in self.rows)
        missed = [r for r in self.rows if r["grade"] != "Best"]
        return {
            "game": "trainer",
            "drills": len(self.rows),
            "grades": {label: grades[label] for label in S.LABELS},
            "accuracy": (grades["Best"] + grades["Correct"]) / len(self.rows) if self.rows else 0.0,
            "bb_lost": 0.0,
            "misses_by_spot": dict(Counter(_spot_name(r) for r in missed).most_common()),
            "misses_by_type": {},
            "log": str(self.log_path),
        }

    def view(self) -> dict:
        c = self._current
        if c is None:
            return {"game": "trainer", "summary": self.summary()}
        a, b = parse_cards(c.hand)
        seats, pot = self._table(c)
        view: dict = {
            "game": "trainer",
            "drill": self.drills,
            "repeat": self._repeat,
            "family": "postflop",
            "family_name": "Postflop, heads-up",
            "cards": [card_str(a), card_str(b)],
            "board": [card_str(x) for x in parse_cards(c.flop)],
            "hand": c.hand,
            "seats": seats,
            "actions": [{"action": _size_label(x), "label": _size_label(x)} for x in c.actions],
            "your_turn": self._result is None,
            "summary": self.summary(),
            "headline": f"Flop {c.flop} ({c.spot}). {NODE_TEXT[c.node]}",
            "prompt": NODE_TEXT[c.node],
            "pot": round(pot, 2),
            "ranges": [
                "Both players use the solver's ranges for this spot. Frequencies come from a "
                "solved flop; there is no EV, so a play is graded by how often the solver makes it."
            ],
        }
        if self._result is not None:
            view["result"] = self._result
        return view
