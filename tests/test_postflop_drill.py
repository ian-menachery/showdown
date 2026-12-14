"""Postflop drills from the solved flop library (Goal 3 step 6), tested on a fake library."""

from __future__ import annotations

import gzip
import json
from dataclasses import replace

import pytest

from showdown.bot.sessions import PlayError, PostflopSession
from showdown.postflop import library
from showdown.postflop.drill import LibraryEmpty, PostflopDrill, PostflopTrainer, grade
from showdown.postflop.spot import pot_line

OOP = {
    "reached": True,
    "player": "OOP",
    "actions": ["Check", "Bet 33%"],
    "hands": {"AsAd": [10, 90], "7h2c": [100, 0], "KsQd": [70, 30], "9h8h": [96, 4]},
}
FACING = {
    "reached": True,
    "player": "IP",
    "actions": ["Fold", "Call", "Raise"],
    "hands": {"AsKd": [0, 50, 50], "7h2c": [100, 0, 0]},
}


def flop_file(flop: str, weight: int) -> dict:
    nodes = {"": OOP, "Check": {"reached": False}, "Bet": FACING, "Check Bet": FACING}
    return {"spot": "SRP100", "flop": flop, "weight": weight, "nodes": nodes}


@pytest.fixture
def lib(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "LIBRARY", tmp_path)
    folder = tmp_path / "SRP100"
    folder.mkdir()
    rows = []
    for flop, weight in (("Kc7d6c", 6), ("As5h2d", 1)):
        data = flop_file(flop, weight)
        with gzip.open(folder / f"{flop}.json.gz", "wt", encoding="utf-8") as f:
            json.dump(data, f)
        rows.append({k: v for k, v in data.items() if k != "nodes"})
    (folder / "manifest.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return tmp_path


def test_deals_only_solved_flops_and_hands_in_the_range(lib) -> None:
    t = PostflopTrainer("SRP100", seed=1)
    for _ in range(60):
        d = t.next()
        assert d.flop in ("Kc7d6c", "As5h2d")
        node = flop_file(d.flop, 1)["nodes"][d.node]
        assert node["reached"] and d.hand in node["hands"]
        assert list(d.actions) == node["actions"] and list(d.freqs) == node["hands"][d.hand]


def test_flops_are_dealt_by_weight(lib) -> None:
    t = PostflopTrainer("SRP100", seed=2)
    seen = [t.next().flop for _ in range(700)]
    assert 0.78 <= seen.count("Kc7d6c") / len(seen) <= 0.93  # 6 of 7


def test_grades_by_the_solver_frequency(lib) -> None:
    d = PostflopTrainer("SRP100", seed=3).next()
    d = replace(d, actions=("Check", "Bet 33%"), freqs=(70, 30))
    assert grade(d, "Check") == ("Best", 70)
    assert grade(d, "Bet 33%") == ("Correct", 30)
    d = replace(d, freqs=(90, 10))
    assert grade(d, "Bet 33%") == ("Wrong", 10)
    d = replace(d, freqs=(96, 4))
    assert grade(d, "Bet 33%") == ("Blunder", 4)
    d = replace(d, freqs=(50, 50))
    assert grade(d, "Check")[0] == "Best" and grade(d, "Bet 33%")[0] == "Best"


def test_an_empty_library_is_a_clear_error(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(library, "LIBRARY", tmp_path)
    with pytest.raises(LibraryEmpty, match="library build"):
        PostflopTrainer("SRP100")


def test_session_flow_log_summary_and_repeat(lib, tmp_path) -> None:
    s = PostflopSession(spot="SRP100", seed=4, log_dir=tmp_path / "logs")
    v = s.new_hand()
    assert v["family"] == "postflop" and len(v["cards"]) == 2 and v["actions"]
    with pytest.raises(PlayError):
        s.new_hand()  # answer first
    with pytest.raises(PlayError):
        s.act("Nonsense")
    assert all("freq" not in a for a in v["actions"])  # the answer is not shown before acting
    v = s.act(v["actions"][1]["action"])
    r = v["result"]
    assert r["label"] in ("Best", "Correct", "Wrong", "Blunder")
    assert all("freq" in row for row in r["ev"]) and r["best"]
    assert v["summary"]["drills"] == 1
    lines = [json.loads(x) for x in s.log_path.read_text().splitlines()]
    assert lines[0]["family"] == "postflop" and lines[0]["grade"] == r["label"]
    assert "flop" in lines[0] and "hand" in lines[0] and lines[0]["bb_lost"] == 0.0


def test_a_missed_drill_comes_back(lib, tmp_path) -> None:
    s = PostflopSession(spot="SRP100", seed=5, log_dir=tmp_path / "logs")
    missed = None
    for _ in range(40):
        v = s.new_hand()
        res = s.act(v["actions"][1]["action"])["result"]
        if res["label"] in ("Wrong", "Blunder"):
            missed = v
            break
    assert missed is not None
    for _ in range(3):
        v = s.new_hand()
        s.act(v["actions"][0]["action"])
        if v["repeat"]:
            assert v["cards"] == missed["cards"]
            return
    pytest.fail("the missed drill never came back")


def test_solver_sizes_read_in_bb(lib, tmp_path) -> None:
    """The real library names sizes in solver chips of 0.1 bb: Bet(17), Raise(67), AllIn(975)."""
    s = PostflopSession(spot="SRP100", seed=4, log_dir=tmp_path / "logs")
    s.new_hand()
    raw = ("Fold", "Call", "Raise(67)", "AllIn(975)")
    s._current = PostflopDrill("SRP100", "Kc7d6c", "Bet", "IP", "Kh8c", raw, (0, 55, 45, 0))
    names = [a["action"] for a in s.view()["actions"]]
    assert names == ["Fold", "Call", "Raise to 6.7 bb", "All-in 97.5 bb"]
    r = s.act("Raise to 6.7 bb")["result"]
    assert r["label"] == "Correct" and r["best"] == "Call"
    assert [e["action"] for e in r["ev"]] == names
    assert "Raise to 6.7 bb 45%" in r["why"][0]
    assert json.loads(s.log_path.read_text().splitlines()[-1])["action"] == "Raise(67)"
    s._current = replace(s._current, node="", actions=("Check", "Bet(17)"), freqs=(99, 1))
    s._result = None
    assert [a["action"] for a in s.view()["actions"]] == ["Check", "Bet 1.7 bb"]


def test_the_chart_averages_each_class_over_its_combos(lib, tmp_path) -> None:
    node = {
        "reached": True,
        "player": "OOP",
        "actions": ["Check", "Bet(17)", "AllIn(975)"],
        "hands": {"AsAd": [10, 90, 0], "AhAc": [30, 50, 20], "7h2c": [100, 0, 0]},
    }
    with gzip.open(lib / "SRP100" / "Jd5s3c.json.gz", "wt", encoding="utf-8") as f:
        json.dump({"spot": "SRP100", "flop": "Jd5s3c", "nodes": {"": node}}, f)
    s = PostflopSession(spot="SRP100", seed=4, log_dir=tmp_path / "logs")
    v = s.new_hand()
    with pytest.raises(PlayError, match="answer"):
        s.chart()
    s.act(v["actions"][0]["action"])
    assert len(s.chart().result(timeout=10)["cells"]) == 169
    drill = PostflopDrill(
        "SRP100", "Jd5s3c", "", "OOP", "AsAd", tuple(node["actions"]), (10, 90, 0)
    )
    chart = s._chart(drill)
    cells = {c["hand"]: c for c in chart["cells"]}
    assert chart["hero"] == "AA"
    assert cells["AA"]["mix"] == [["call", 0.2], ["raise", 0.7], ["allin", 0.1]]
    assert cells["AA"]["text"] == "Check 20%, Bet 1.7 bb 70%, All-in 97.5 bb 10%"
    assert cells["72o"]["mix"] == [["call", 1.0]] and cells["72o"]["text"] == "Check"
    assert cells["KK"] == {"hand": "KK", "mix": [], "text": "not in range"}
    assert v.get("board") and len(v["board"]) == 3


def test_the_table_shows_both_seats_and_the_bet_you_face(lib, tmp_path) -> None:
    with gzip.open(lib / "SRP100" / "Jd5s3c.json.gz", "wt", encoding="utf-8") as f:
        json.dump({"nodes": {"": {"actions": ["Check", "Bet(17)", "AllIn(975)"]}}}, f)
    s = PostflopSession(spot="SRP100", seed=4, log_dir=tmp_path / "logs")
    put_in = pot_line(100, "srp")[1]
    drill = PostflopDrill("SRP100", "Jd5s3c", "Bet", "IP", "AsAd", ("Fold", "Call"), (0, 100))
    seats, pot = s._table(drill)
    assert {x["seat"]: (x["role"], x["bet"]) for x in seats} == {
        "BB": ("bet", 1.7),
        "BTN": ("you", 0.0),
    }
    assert pot == 2 * put_in + 1.7 and seats[0]["stack"] == 100 - put_in - 1.7
    seats, pot = s._table(replace(drill, node=""))
    assert [x["role"] for x in seats] == ["you", "behind"] and pot == 2 * put_in


def _app(tmp_path):
    from showdown.bot.policy import LeducStrategy, PushFoldStrategy
    from showdown.bot.server import App

    return App(PushFoldStrategy.load(), LeducStrategy.load(), log_dir=tmp_path / "logs")


def test_the_app_says_to_build_the_library_when_it_is_empty(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(library, "LIBRARY", tmp_path / "none")
    with pytest.raises(PlayError, match="library build"):
        _app(tmp_path).create({"game": "trainer", "family": "postflop"})


def test_the_app_plays_a_postflop_drill_end_to_end(lib, tmp_path, monkeypatch) -> None:
    app = _app(tmp_path)
    made = app.create({"game": "trainer", "family": "postflop", "seed": 7})
    sid = made["session"]
    v = app.hand({"session": sid})
    assert v["family"] == "postflop" and v["pot"] > 0 and len(v["seats"]) == 2
    v = app.act({"session": sid, "action": v["actions"][0]["action"]})
    assert v["result"]["label"] and v["summary"]["drills"] == 1
