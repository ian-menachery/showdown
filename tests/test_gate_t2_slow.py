"""Gate T2 bars 1 to 3 and 5 (DECISIONS 77): 200 simulated hands of 3 to 6 players as frames.

The hands come from tests/live_sim.py's `multi_hands` with seed 20261212, 50 of each size in
turn. One tracker per frame kind follows the whole session, so new hands are detected as they
would be live. Bar 4 is in test_gate_t.py.
"""

import json
import os
import subprocess
import sys

import numpy as np
import pytest
from gate_t2_check import SEED, run_session

pytestmark = pytest.mark.slow

HANDS = 200
LATENCY_P95_MS = 300.0
LATENCY_TURNS = 20


def test_bars_1_to_3_simulated_session(tmp_path) -> None:
    counts = run_session(HANDS, tmp_path)
    print(f"\n{dict(sorted(counts.items()))}")
    assert counts["hands"] == HANDS
    assert all(counts[f"{n} players"] == HANDS // 4 for n in (3, 4, 5, 6))


_LATENCY_SCRIPT = r"""
import json, sys
sys.path.insert(0, "tests")
from gate_t2_check import frames
from live_sim import multi_hands
from showdown.live.advisor import Advisor
from showdown.live.tracker import Tracker
need = int(sys.argv[2])
tracker = Tracker(Advisor.load(), None)
times = {"preflop": [], "flop": []}
for k, n, hero, offset, state, text, actions in multi_hands(int(sys.argv[1]), 5000):
    for frame in frames(text, hero, True, offset):
        for e in tracker.feed(frame):
            if e.kind != "advice":
                continue
            street, source = e.decision.street, e.suggestion.source
            if street == "preflop" and len(times["preflop"]) < need:
                times["preflop"].append(e.elapsed_ms)
            if street == "flop" and "3 players" in source and len(times["flop"]) < need:
                times["flop"].append(e.elapsed_ms)
    if min(len(t) for t in times.values()) >= need:
        break
print(json.dumps(times))
"""


def test_bar5_latency_without_coverage_tracing() -> None:
    """Frame to suggestion on every-change frames: 20 first preflop turns with six-max advice and
    20 flop turns with 2 opponents, each group's 95th percentile at most 300 ms, timed in a
    separate process without pytest-cov's tracer (DECISIONS 32's method). Needs AC power and an
    otherwise idle machine."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("COV_CORE")}
    out = subprocess.run(
        [sys.executable, "-c", _LATENCY_SCRIPT, str(SEED), str(LATENCY_TURNS)],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    ).stdout
    times = json.loads(out)
    p95 = {kind: float(np.percentile(t, 95)) for kind, t in times.items()}
    for kind, t in times.items():
        print(f"\n{kind}: {len(t)} turns, 95th percentile {p95[kind]:.0f} ms, max {max(t):.0f} ms")
    assert all(len(t) == LATENCY_TURNS for t in times.values())
    assert all(p <= LATENCY_P95_MS for p in p95.values())
