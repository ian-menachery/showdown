"""Antes: a jam in a hand with antes is still an all-in (review 2026-12-07, finding 1)."""

from showdown.hh.parse import load_phh

HAND = """variant = 'NT'
ante_trimming_status = true
antes = [1, 1]
blinds_or_straddles = [1, 2]
min_bet = 2
starting_stacks = [20, 20]
actions = ['d dh p1 9s9c', 'd dh p2 AhKh', 'p2 cbr 19', 'p1 cc', 'p2 sm AhKh', 'p1 sm 9s9c', 'd db 2c7d9h', 'd db 3s', 'd db Jc']
players = ['Hero', 'Vil']
finishing_stacks = [40, 0]
"""


def test_jam_with_antes_is_all_in(tmp_path) -> None:
    path = tmp_path / "ante_jam.phh"
    path.write_text(HAND, encoding="utf-8")
    report = load_phh(path)
    assert report.failures == []
    record = report.records[0]
    jammer = next(p for p in record.players if p.name == "Vil")
    caller = next(p for p in record.players if p.name == "Hero")
    assert jammer.first_preflop_allin
    assert caller.first_preflop_allin
