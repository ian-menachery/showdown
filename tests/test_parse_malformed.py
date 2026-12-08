"""A malformed PokerStars hand is counted as a failure and the hands after it are still read
(review 2026-12-07, finding 6)."""

import re
from pathlib import Path

from showdown.hh.parse import parse_pokerstars

FIXTURE = Path(__file__).parent / "fixtures" / "hh" / "pokerstars.txt"


def _hands() -> list[str]:
    text = FIXTURE.read_text(encoding="utf-8").replace("\r\n", "\n")
    return [h.strip("\n") for h in re.split(r"\n\s*\n(?=PokerStars Hand)", text) if h.strip()]


def test_hands_after_a_malformed_one_are_still_counted() -> None:
    hands = _hands()
    assert len(hands) == 3
    broken = hands[1].replace("Seat 1: Ann ($2 in chips)", "Seat 1: Ann ($lots in chips)")
    assert broken != hands[1]
    report = parse_pokerstars("\n\n".join([hands[0], broken, hands[2]]) + "\n", "x.txt")
    assert report.found == 3
    assert report.parsed == 2
    assert len(report.failures) == 1
