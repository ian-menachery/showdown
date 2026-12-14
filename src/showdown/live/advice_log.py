"""The /live hand log (DECISIONS 32, 74): one JSON line per suggestion, plus a line for what Ian
did. Append-only; no line is ever rewritten."""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

TOOK = ("fold", "check", "call", "bet", "raise", "jam")


_last = [datetime.min.replace(tzinfo=UTC)]
_lock = threading.Lock()


def _now() -> str:
    """The time, which is a line's id: always after the last one this process gave, because the
    clock can tick slower than lines come (about every 1.6 ms on Windows)."""
    with _lock:
        _last[0] = max(datetime.now(UTC), _last[0] + timedelta(microseconds=1))
        return _last[0].isoformat(timespec="microseconds")


def _write(path: Path, line: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(line) + "\n")


def append(path: Path, spot: dict, suggestion: dict, why: str | None) -> str:
    """Log one suggestion; its time is the id a later `took` line points at."""
    time = _now()
    _write(path, {"time": time, "spot": spot, "suggestion": suggestion, "why": why})
    return time


def took(path: Path, for_time: str, action: str) -> None:
    """Log what Ian did for the suggestion logged at `for_time`."""
    if action not in TOOK:
        raise ValueError(f"took must be one of {', '.join(TOOK)}")
    _write(path, {"time": _now(), "took": action, "for": for_time})


def read(path: Path, limit: int = 200) -> list[dict]:
    """The newest `limit` suggestions first, each with what Ian did (or None). Bad lines are skipped."""
    if not path.exists():
        return []
    entries: list[dict] = []
    done: dict[str, str] = {}
    for raw in path.read_text("utf-8").splitlines():
        try:
            line = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(line, dict):
            continue
        if "took" in line:
            done[str(line.get("for"))] = line["took"]
        elif "suggestion" in line:
            entries.append(line)
    return [e | {"took": done.get(e.get("time"))} for e in reversed(entries[-limit:])]
