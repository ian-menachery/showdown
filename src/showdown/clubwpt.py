"""ClubWPT Gold's cash game, for study away from the table only (DECISIONS 69, 70).

8-max, blinds 0.2/0.5, a forced 1.0 straddle and a 0.2 ante from everyone, counted in straddles
(`sixmax.CLUBWPT8`). The pool's players are the types fitted on 2009 PokerStars hands (DECISIONS
60), labelled as coming from another site, mixed as Ian describes the pool (data/clubwpt_pool.json).

Limits: never run showdown while the ClubWPT client is open; no chart, sheet or range matrix at the
table in any form, printed included; no scraping or reading the client or its Hand Analysis page.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from showdown import sixmax as S

POOL_PATH = S.ROOT / "data" / "clubwpt_pool.json"
FORMAT = S.CLUBWPT8
ANTE = 0.2
SOURCE = "fitted on 2009 PokerStars hands, another site"
LIMITS = (
    "Study away from the table only. Never run showdown while ClubWPT is open, and keep no "
    "chart or sheet at the table in any form, printed included (DECISIONS 69)."
)


def _blend(key: str, name: str, weights: dict, types: dict, standard: S.Profile) -> S.PlayerType:
    """A mix of types: each ratio, and each limper rate, the weighted mean of its members'."""
    total = sum(weights.values())
    members = [(types[k], w / total) for k, w in weights.items()]
    keys = sorted(set().union(*(t.ratio for t, _ in members)))
    ratio = {r: sum(w * t.ratio.get(r, 1.0) for t, w in members) for r in keys}
    rates = {
        r: sum(w * (t.rates[r] if t.rates else getattr(standard, r)) for t, w in members)
        for r in S.LIMPER_RATES
    }
    players = sum(t.players for t, _ in members)
    return S.PlayerType(key, name, rates, {}, ratio, {}, players)


@dataclass(frozen=True)
class Pool:
    """The pool's types (the 7 fitted ones and the mixes), and how drills draw them."""

    types: dict
    profiles: dict
    default: dict
    """Role (limpers, table, opener) -> the default table's type."""
    draws: dict
    """Role -> {type: weight} for drills."""
    tells: dict
    mixes: tuple[str, ...]
    note: str

    def compose(self, limpers: str, table: str) -> S.Profile:
        return S.compose(limpers, table, profiles=self.profiles, types=self.types)

    def default_profile(self) -> S.Profile:
        return self.compose(self.default["limpers"], self.default["table"])

    def opener(self, seat: str, kind: str | None = None) -> S.Opener:
        kind = kind or self.default["opener"]
        return S.opener(seat, kind, profiles=self.profiles, types=self.types, fmt=FORMAT)

    def type_card(self, key: str) -> str:
        """The type's trait card, its source, and plain tells to note after a session."""
        t = self.types[key]
        if key in self.mixes:
            return f"{t.name} (a mix of types {SOURCE}): {self.tells[key]}"
        if key == "standard":
            card = (
                f"Standard: regulars {SOURCE}; blinds defend like a modern 100 bb chart; "
                "limpers are loose-passive (DECISIONS 54, 57)"
            )
        else:
            card = S.type_card(t).replace("2009 online", SOURCE)
        return f"{card}. Tells: {self.tells[key]}"


def load_pool(path: str | Path = POOL_PATH) -> Pool:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    profiles = S.load_profiles()
    types = S.load_types()
    tells = dict(data["tells"])
    for key, mix in data["mixes"].items():
        types[key] = _blend(key, mix["name"], mix["weights"], types, profiles["standard"])
        tells[key] = mix["tell"]
    return Pool(
        types,
        profiles,
        data["default"],
        data["draws"],
        tells,
        tuple(data["mixes"]),
        data["pool"]["note"],
    )


def spot_label(spot: S.Spot | S.OpenSpot) -> str:
    if isinstance(spot, S.OpenSpot):
        return f"{spot.seat} vs {spot.opener.seat} open to {spot.size:g}"
    k = spot.limpers
    return f"{spot.seat} " + (f"vs {k} limper{'s' * (k != 1)}" if k else "unopened")
