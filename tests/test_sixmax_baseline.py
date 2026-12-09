"""DECISIONS 70 bar (a): six-max answers stay exactly as they were before the table-format change.

The baseline in tests/data/sixmax_baseline.json was written from the code before `Format` existed
(`python tests/test_sixmax_baseline.py --write`). Every EV must match to the last bit.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

from showdown import sixmax as S

BASELINE = Path(__file__).parent / "data" / "sixmax_baseline.json"
CASES = 50
SAMPLES = 2_000


def cases() -> list[dict]:
    rng = random.Random(70)
    out = []
    for i in range(CASES):
        ante = rng.choice([0.0, 0.5])
        table = rng.choice(S.TYPE_KEYS)
        hand = rng.randrange(169)
        if i % 2:
            opener_seat = rng.choice(list(S.OPEN_WIDTH))
            seat = rng.choice(S.SEATS[S.SEATS.index(opener_seat) + 1 :])
            out.append(
                {
                    "kind": "open",
                    "seat": seat,
                    "opener": opener_seat,
                    "opener_type": rng.choice(S.TYPE_KEYS),
                    "size": rng.choice([2.5, 3.0]),
                    "ante": ante,
                    "table": table,
                    "hand": hand,
                }
            )
        else:
            seat = rng.choice(S.SEATS)
            low = 1 if seat == "BB" else 0
            limpers = rng.randint(low, S.MAX_LIMPERS[seat]) if S.MAX_LIMPERS[seat] >= low else 0
            out.append(
                {
                    "kind": "spot",
                    "seat": seat,
                    "limpers": limpers,
                    "limpers_type": rng.choice(S.TYPE_KEYS),
                    "ante": ante,
                    "table": table,
                    "hand": hand,
                }
            )
    return out


def run(case: dict, types: dict) -> dict:
    if case["kind"] == "open":
        op = S.opener(case["opener"], case["opener_type"], types=types)
        spot = S.OpenSpot(case["seat"], op, case["size"], case["ante"])
        profile = S.compose("standard", case["table"], types=types)
    else:
        spot = S.Spot(case["seat"], case["limpers"], case["ante"])
        profile = S.compose(case["limpers_type"], case["table"], types=types).for_seat(spot.seat)
    a = S.answer(spot, profile, case["hand"], samples=SAMPLES, seed=case["hand"])
    return {"actions": list(a.actions), "ev": [float(x).hex() for x in a.ev], "best": a.best}


def test_sixmax_answers_match_the_baseline_to_the_bit() -> None:
    types = S.load_types()
    want = json.loads(BASELINE.read_text(encoding="utf-8"))
    assert len(want) == CASES
    for case, expected in zip(cases(), want, strict=True):
        assert run(case, types) == expected["answer"], case


if __name__ == "__main__" and "--write" in sys.argv:
    types = S.load_types()
    rows = [{"case": c, "answer": run(c, types)} for c in cases()]
    BASELINE.parent.mkdir(parents=True, exist_ok=True)
    BASELINE.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {len(rows)} cases to {BASELINE}")
