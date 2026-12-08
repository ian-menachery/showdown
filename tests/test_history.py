"""Progress across sessions: totals, per-day accuracy and the weakest spots."""

import json

from showdown.history import history


def _row(day, grade, lost, seat="BB", opener="HJ"):
    return {
        "time": f"{day}T10:00:00",
        "family": "open",
        "seat": seat,
        "opener": opener,
        "grade": grade,
        "bb_lost": lost,
    }


def test_history_across_two_logs(tmp_path) -> None:
    a = [_row("2026-12-01", "Best", 0.0), _row("2026-12-01", "Blunder", 2.0)]
    b = [_row("2026-12-02", "Correct", 0.1)] + [_row("2026-12-02", "Wrong", 1.0, seat="SB")] * 3
    (tmp_path / "1-trainer.jsonl").write_text(
        "\n".join(json.dumps(r) for r in a) + "\nnot json\n", encoding="utf-8"
    )
    (tmp_path / "2-trainer.jsonl").write_text(
        "\n".join(json.dumps(r) for r in b) + "\n", encoding="utf-8"
    )
    h = history(tmp_path)
    assert h["drills"] == 6
    assert h["accuracy"] == 2 / 6
    assert h["bb_lost"] == 5.1
    assert [d["day"] for d in h["recent_days"]] == ["2026-12-01", "2026-12-02"]
    assert h["recent_days"][0]["accuracy"] == 0.5
    # worst accuracy first; both spots have 3 drills
    assert [s["spot"] for s in h["weakest_spots"]] == ["SB vs HJ open", "BB vs HJ open"]


def test_history_route(tmp_path) -> None:
    import threading
    import urllib.request

    from showdown.bot.policy import LeducStrategy, PushFoldStrategy
    from showdown.bot.server import App, PlayServer

    (tmp_path / "1-trainer.jsonl").write_text(
        json.dumps(_row("2026-12-01", "Best", 0.0)) + "\n", encoding="utf-8"
    )
    srv = PlayServer(App(PushFoldStrategy.load(), LeducStrategy.load(), log_dir=tmp_path), 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with urllib.request.urlopen(srv.url.rstrip("/") + "/api/history") as response:
            assert json.loads(response.read())["drills"] == 1
    finally:
        srv.shutdown()
        srv.server_close()


def test_empty_folder(tmp_path) -> None:
    h = history(tmp_path / "missing")
    assert h["drills"] == 0
    assert h["recent_days"] == [] and h["weakest_spots"] == []
