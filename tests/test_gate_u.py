"""The trainer page (DECISIONS 62), fast checks: the session's families, filters and views,
the server's routes, and the lesson cards. Gate U's bars are in test_gate_u_slow.py."""

import json
import threading
import urllib.error
import urllib.request

import pytest

from showdown import lessons
from showdown import open_chart as O
from showdown import sixmax as S
from showdown import vs_open_chart as V
from showdown.bot import sessions
from showdown.bot.policy import LeducStrategy, PushFoldStrategy
from showdown.bot.server import App, PlayServer
from showdown.bot.sessions import CHART_KINDS, PlayError, SixmaxSession, chart_kind
from showdown.equity.cards import CLASS_NAMES


@pytest.fixture(scope="module")
def strategy() -> PushFoldStrategy:
    return PushFoldStrategy.load()


def _session(strategy, tmp_path, **kw) -> SixmaxSession:
    return SixmaxSession(strategy, samples=1_500, log_dir=tmp_path, **kw)


def _gate_u_engine(monkeypatch) -> None:
    """Gate U's grades: the engine everywhere, no near-ties (DECISIONS 80, 81)."""
    monkeypatch.setattr(sessions, "OPEN_GRADING", sessions.GATED_OPEN_GRADING)
    monkeypatch.setattr(sessions, "UNOPENED_GRADING", sessions.GATED_UNOPENED_GRADING)
    monkeypatch.setattr(sessions, "TIE_BB", sessions.GATED_TIE_BB)


def test_missed_drills_come_back(strategy, tmp_path) -> None:
    """Spaced repetition: a missed drill is dealt again 3 drills later, flagged as a repeat,
    until it is answered Best or Correct."""
    s = _session(strategy, tmp_path, families=("sixmax",), seed=4)
    missed, missed_at, repeats = None, 0, {}
    for n in range(1, 13):
        v = s.new_hand()
        if v["repeat"]:
            repeats[n] = v["cards"]
        else:
            assert n not in repeats
        r = s.act(v["actions"][-1]["action"])["result"]  # the last (boldest) action
        if missed is None and r["label"] not in ("Best", "Correct"):
            missed, missed_at = v, n
    assert missed is not None, "the seeded run must miss at least one drill"
    assert repeats[missed_at + 3] == missed["cards"]
    assert all(n >= 4 for n in repeats)


@pytest.mark.parametrize("family", ["sixmax", "open", "pushfold"])
def test_each_family_deals_grades_and_logs(strategy, tmp_path, family, monkeypatch) -> None:
    _gate_u_engine(monkeypatch)
    s = _session(strategy, tmp_path, families=(family,), seed=4)
    for _ in range(2):
        v = s.new_hand()
        assert v["family"] == family and v["your_turn"] and len(v["seats"]) == 6
        assert sum(seat["role"] == "you" for seat in v["seats"]) == 1
        assert all("card" in seat for seat in v["seats"] if seat["role"] not in ("you", "folded"))
        with pytest.raises(PlayError):
            s.new_hand()
        action = v["actions"][-1]["action"]
        r = s.act(action)["result"]
        assert r["label"] in S.LABELS and r["lesson"]["id"] in lessons.IDS
        assert r["why"] and r["standard"].startswith("Against a standard player")
        assert {e["action"] for e in r["ev"]} == {a["action"] for a in v["actions"]}
        with pytest.raises(PlayError):
            s.act(action)
    summary = s.summary()
    assert summary["drills"] == 2 and sum(summary["grades"].values()) == 2
    with open(summary["log"], encoding="utf-8") as f:
        rows = [json.loads(x) for x in f]
    assert len(rows) == 2 and all(r["family"] == family for r in rows)
    if family == "open":
        assert "Gate Z" in v["note"]


@pytest.mark.parametrize("family", ["sixmax", "open", "pushfold"])
def test_the_range_chart_agrees_with_the_grade(strategy, tmp_path, family, monkeypatch) -> None:
    monkeypatch.setattr(sessions, "TIE_BB", 0.0)  # one action per cell
    s = _session(strategy, tmp_path, families=(family,), seed=6)
    v = s.new_hand()
    with pytest.raises(PlayError, match="answer"):
        s.chart()  # the chart would give the answer away
    r = s.act(v["actions"][0]["action"])["result"]
    chart = s.chart().result(timeout=120)
    assert [c["hand"] for c in chart["cells"]] == list(CLASS_NAMES) and chart["hero"] == v["hand"]
    mine = chart["cells"][CLASS_NAMES.index(v["hand"])]
    assert mine["text"] == r["best"] and mine["mix"] == [[chart_kind(r["best"]), 1.0]]
    kinds = {c["mix"][0][0] for c in chart["cells"]}
    assert kinds <= set(CHART_KINDS) and all(len(c["mix"]) == 1 for c in chart["cells"])


def test_facing_an_open_is_graded_by_the_plain_chart(strategy, tmp_path) -> None:
    """DECISIONS 80: the chart's grade and play, no EVs or bb lost, and its own range grid."""
    s = _session(strategy, tmp_path, families=("open",), seed=4)
    for _ in range(3):
        v = s.new_hand()
        assert "note" not in v
        spot, kind = s._current.spot, s._current.drill.opener_type
        cls = CLASS_NAMES.index(v["hand"])
        action = v["actions"][2]["action"]  # the smaller 3-bet
        r = s.act(action)["result"]
        assert r["chart"] and r["label"] == V.grade(spot.seat, spot.opener.seat, kind, cls, action)
        assert r["best"] == V.best_action(spot.seat, spot.opener.seat, kind, cls, spot.size)
        assert (r["lost"], r["pct"], r["ev"]) == (0.0, 0.0, []) and len(r["why"]) == 2
        cells = s.chart().result(timeout=10)["cells"]
        assert [c["text"] for c in cells] == [
            V.best_action(spot.seat, spot.opener.seat, kind, i, spot.size) for i in range(169)
        ]
    assert s.summary()["bb_lost"] == 0.0


def test_unopened_drills_are_graded_by_the_opening_chart(strategy, tmp_path) -> None:
    """DECISIONS 81: the opening chart's grade and play, and its own range grid."""
    s = _session(strategy, tmp_path, families=("sixmax",), limpers=0, seed=4)
    for _ in range(3):
        v = s.new_hand()
        spot, table = s._current.spot, s._current.drill.table_type
        cls = CLASS_NAMES.index(v["hand"])
        action = v["actions"][-1]["action"]  # the biggest open
        r = s.act(action)["result"]
        assert r["chart"] and r["label"] == O.grade(spot.seat, table, cls, action)
        assert r["best"] == O.best_action(spot.seat, table, cls, spot.sizes) and r["ev"] == []
        cells = s.chart().result(timeout=10)["cells"]
        assert [c["text"] for c in cells] == [
            O.best_action(spot.seat, table, i, spot.sizes) for i in range(169)
        ]


def test_near_ties_grade_correct_and_share_a_cell(strategy, tmp_path, monkeypatch) -> None:
    """DECISIONS 81: with every action inside TIE_BB, any answer in a limped pot grades at least
    Correct, and every cell lists them all."""
    monkeypatch.setattr(sessions, "TIE_BB", 1e9)
    s = _session(strategy, tmp_path, families=("sixmax",), seat="BTN", limpers=1, seed=2)
    v = s.new_hand()
    r = s.act(v["actions"][0]["action"])["result"]
    assert r["label"] in ("Best", "Correct") and r["ev"]
    cells = s.chart().result(timeout=120)["cells"]
    assert all(c["text"].startswith("Close: ") for c in cells)


def test_the_chart_waits_for_the_answer_and_stops_when_you_move_on(strategy, tmp_path) -> None:
    """A chart building in the background takes CPU from deals and grades (clubwpt bar f's 3 s):
    it starts only once the drill is answered and stops when the next one is dealt."""
    s = _session(strategy, tmp_path, families=("sixmax",), seed=6)
    v = s.new_hand()
    assert s._current.chart is None
    s.act(v["actions"][0]["action"])
    pending = s.chart()
    s.new_hand()
    with pytest.raises(PlayError, match="moved on"):
        pending.result(timeout=60)


def test_seats_carry_their_chips_and_stacks(strategy, tmp_path) -> None:
    v = _session(strategy, tmp_path, seat="BB", limpers=2, ante=0.5, seed=1).new_hand()
    bets = {x["seat"]: x["bet"] for x in v["seats"]}
    limpers = [x["seat"] for x in v["seats"] if x["role"] == "limper"]
    assert len(limpers) == 2 and all(bets[x] == 1.0 for x in limpers)
    assert bets["SB"] == 0.5 and bets["BB"] == 1.0 and sum(bets.values()) + 6 * 0.5 == v["pot"]
    assert all(x["stack"] == 100.0 - x["bet"] for x in v["seats"])
    assert v["prompt"] == "Two players limped."
    v = _session(strategy, tmp_path, families=("open",), seed=2).new_hand()
    opener = next(x for x in v["seats"] if x["role"] == "opener")
    assert opener["bet"] in S.SIXMAX.open_sizes
    assert v["prompt"] == f"The {opener['seat']} raised to {opener['bet']:g} bb."
    v = _session(strategy, tmp_path, families=("pushfold",), seat="BB", seed=3).new_hand()
    sb = next(x for x in v["seats"] if x["seat"] == "SB")
    assert sb["stack"] == 0.0 and sb["bet"] + 1.0 == v["pot"]  # the SB jammed
    assert v["prompt"] == f"The small blind went all-in for {sb['bet']:g} bb. Call or fold?"


def test_chart_kinds() -> None:
    assert [chart_kind(a) for a in ("fold", "check", "limp", "complete", "call")] == ["fold"] + [
        "call"
    ] * 4
    assert {chart_kind(a) for a in ("open to 2.5", "3-bet to 7.5", "Bet(17)", "Raise(67)")} == {
        "raise"
    }
    assert {chart_kind(a) for a in ("jam", "all-in", "AllIn(975)")} == {"allin"}


def test_filters(strategy, tmp_path) -> None:
    s = _session(strategy, tmp_path, seat="BB", limpers=2, ante=0.5, kind="station", seed=1)
    assert s.families == ("sixmax",)
    v = s.new_hand()
    you = next(x for x in v["seats"] if x["role"] == "you")
    assert you["seat"] == "BB" and "2 limpers" in v["headline"] and "ante 0.5" in v["headline"]
    assert {x.get("type") for x in v["seats"] if x["role"] != "you"} - {None} == {"station"}
    assert _session(strategy, tmp_path, seat="SB", limpers=0).families == FAMILIES_ALL
    for bad in (
        {"seat": "XX"},
        {"limpers": 5},
        {"ante": 1.0},
        {"kind": "fish"},
        {"families": ("poker",)},
        {"seat": "UTG", "limpers": 1},
    ):
        with pytest.raises(PlayError):
            _session(strategy, tmp_path, **bad)
    with pytest.raises(PlayError, match="actions"):
        s.act("shove")


FAMILIES_ALL = ("sixmax", "open", "pushfold")


def test_lesson_choice() -> None:
    assert lessons.lesson_for("pushfold", "SB", 0, "fold", "raise") == "pushfold-vs-types"
    assert lessons.lesson_for("open", "BTN", 0, "call", "raise") == "loose-openers"
    assert lessons.lesson_for("open", "BB", 0, "call", "fold") == "tight-openers"
    assert lessons.lesson_for("sixmax", "BB", 2, "limp", "raise") == "blinds-vs-limpers"
    assert lessons.lesson_for("sixmax", "BTN", 2, "fold", "limp") == "dont-fold-behind-limpers"
    assert lessons.lesson_for("sixmax", "BTN", 1, "limp", "raise") == "isolate-limpers"
    assert lessons.lesson_for("sixmax", "BTN", 0, "fold", "raise") == "steal-tight-blinds"
    assert lessons.lesson_for("sixmax", "HJ", 0, "raise", "fold") == "open-tighter"
    for lesson_id in lessons.IDS:
        c = lessons.card(lesson_id)
        assert c["title"] and c["summary"] and "Ian approves" in c["text"]
    with pytest.raises(ValueError):
        lessons.card("nope")


@pytest.fixture(scope="module")
def server(strategy, tmp_path_factory):
    app = App(strategy, LeducStrategy.load(), log_dir=tmp_path_factory.mktemp("logs"))
    srv = PlayServer(app, 0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _post(srv, path, body):
    request = urllib.request.Request(
        srv.url.rstrip("/") + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "X-Showdown-Token": srv.app.token},
        method="POST",
    )
    with urllib.request.urlopen(request) as response:
        return json.loads(response.read())


def test_the_routes(server) -> None:
    with urllib.request.urlopen(server.url + "trainer") as response:
        page = response.read().decode()
    assert server.app.token in page and "showdown trainer" in page
    with urllib.request.urlopen(server.url) as response:
        assert "/trainer" in response.read().decode()
    with urllib.request.urlopen(server.url + "api/lesson?id=open-tighter") as response:
        assert json.loads(response.read())["title"].startswith("Open tighter")
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(server.url + "api/lesson?id=nope")
    assert error.value.code == 400
    created = _post(server, "/api/session", {"game": "trainer", "family": "pushfold", "seed": 3})
    v = _post(server, "/api/hand", {"session": created["session"]})
    assert v["family"] == "pushfold"
    r = _post(server, "/api/act", {"session": created["session"], "action": "fold"})
    assert r["result"]["label"] in S.LABELS
    assert len(_post(server, "/api/chart", {"session": created["session"]})["cells"]) == 169
    _post(server, "/api/hand", {"session": created["session"]})
    with pytest.raises(urllib.error.HTTPError) as error:
        _post(server, "/api/chart", {"session": created["session"]})  # not answered yet
    assert error.value.code == 400
    leduc = _post(server, "/api/session", {"game": "leduc", "seed": 1})
    with pytest.raises(urllib.error.HTTPError) as error:
        _post(server, "/api/chart", {"session": leduc["session"]})
    assert error.value.code == 400
    with pytest.raises(urllib.error.HTTPError):
        _post(server, "/api/session", {"game": "trainer", "limpers": "many"})


def test_mixed_deals_every_family(strategy, tmp_path) -> None:
    """Facing an open left Mixed (DECISIONS 79) and came back chart-graded (DECISIONS 80)."""
    app = App(strategy, LeducStrategy.load(), log_dir=tmp_path)
    mixed = app.sessions[app.create({"game": "trainer", "seed": 1})["session"]]
    alone = app.sessions[app.create({"game": "trainer", "family": "open", "seed": 1})["session"]]
    assert mixed.families == ("sixmax", "open", "pushfold") and alone.families == ("open",)
