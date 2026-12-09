"""Progress across trainer sessions, read from the drill logs in data/drills."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

GOOD = ("Best", "Correct")


def _spot_name(row: dict) -> str:
    if row["family"] == "postflop":
        from showdown.postflop.drill import spot_name

        return spot_name(row["spot"], row["node"])
    if row["family"] == "pushfold":
        return f"push/fold {row['seat']}"
    club = f"ClubWPT {row['stack']:g} str " if row.get("format") == "clubwpt8" else ""
    if row["family"] == "open":
        return f"{club}{row['seat']} vs {row['opener']} open"
    k = row["limpers"]
    return f"{club}{row['seat']}, " + (f"{k} limper{'s' * (k != 1)}" if k else "unopened")


def _rows(log_dir: Path) -> list[dict]:
    rows = []
    for path in sorted(Path(log_dir).glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                row["grade"], row["time"], row["bb_lost"], row["family"]  # noqa: B018
                _spot_name(row)
            except (ValueError, KeyError, TypeError):
                continue  # a torn or foreign line is skipped, never fatal
            rows.append(row)
    return rows


def history(log_dir: Path, days: int = 14) -> dict:
    """All-time totals, the last `days` days with drills, and the weakest spots (3+ drills)."""
    rows = _rows(log_dir)
    by_day: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_day[r["time"][:10]].append(r)
    recent = [
        {
            "day": day,
            "drills": len(rs),
            "accuracy": sum(r["grade"] in GOOD for r in rs) / len(rs),
            "bb_lost": sum(r["bb_lost"] for r in rs),
        }
        for day, rs in sorted(by_day.items())[-days:]
    ]
    spots: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        spots[_spot_name(r)].append(r)
    weakest = sorted(
        (
            {
                "spot": name,
                "drills": len(rs),
                "accuracy": sum(r["grade"] in GOOD for r in rs) / len(rs),
                "bb_lost": sum(r["bb_lost"] for r in rs),
            }
            for name, rs in spots.items()
            if len(rs) >= 3
        ),
        key=lambda s: (s["accuracy"], -s["bb_lost"]),
    )[:8]
    grades = Counter(r["grade"] for r in rows)
    return {
        "drills": len(rows),
        "accuracy": sum(grades[g] for g in GOOD) / len(rows) if rows else 0.0,
        "bb_lost": sum(r["bb_lost"] for r in rows),
        "recent_days": recent,
        "weakest_spots": weakest,
    }
