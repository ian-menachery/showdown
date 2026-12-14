"""The /live page: one heads-up spot typed in, the advisor's suggestion back."""

import http.client
import json
import threading
import urllib.error
import urllib.request
from datetime import UTC, datetime

import pytest

from showdown.bot.policy import LeducStrategy, PushFoldStrategy
from showdown.bot.server import App, PlayServer
from showdown.live import advice_log


@pytest.fixture(scope="module")
def server():
    srv = PlayServer(App(PushFoldStrategy.load(), LeducStrategy.load()), 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _post(srv, body, token=True):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Showdown-Token"] = srv.app.token
    request = urllib.request.Request(
        srv.url.rstrip("/") + "/api/advise",
        data=json.dumps(body).encode(),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_the_page_is_served_with_the_token(server) -> None:
    with urllib.request.urlopen(server.url.rstrip("/") + "/live") as response:
        html = response.read().decode()
    assert response.status == 200
    assert server.app.token in html and "{{TOKEN}}" not in html
    assert "http://" not in html and "https://" not in html  # nothing loads from the network


def test_preflop_push_fold_spot(server) -> None:
    status, data = _post(
        server,
        {
            "hero": "AsKd",
            "seat": "sb",
            "stack": "8",
            "pot": "1.5",
            "to_call": "0.5",
            "facing": "sb_first",
        },
    )
    assert status == 200
    s = data["suggestion"]
    assert s["street"] == "preflop" and s["action"] == "jam"
    assert s["evs"]


def test_postflop_spot_gives_equity(server) -> None:
    status, data = _post(
        server,
        {
            "hero": "AsKs",
            "board": "Ts9s2d",
            "seat": "bb",
            "stack": "20",
            "pot": "6",
            "to_call": "0",
        },
    )
    assert status == 200
    assert data["suggestion"]["street"] == "flop"


@pytest.mark.parametrize(
    "body",
    [
        {"hero": ""},
        {"hero": "AsAs"},  # the same card twice
        {"hero": "AsKd", "stack": "lots"},
        {"hero": "AsKd", "seat": "button"},
        {"hero": "AsKd", "board": "Ts9s"},  # two board cards
    ],
)
def test_bad_spots_are_a_400(server, body) -> None:
    status, data = _post(server, body)
    assert status == 400 and "error" in data


def _sixmax(srv, body):
    request = urllib.request.Request(
        srv.url.rstrip("/") + "/api/sixmax",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "X-Showdown-Token": srv.app.token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_sixmax_unopened_and_limped(server) -> None:
    status, data = _sixmax(
        server,
        {"hand": "A5s", "seat": "BTN", "limpers": "2", "ante": "0.5", "limpers_type": "station"},
    )
    assert status == 200
    text = "\n".join(data["lines"])
    assert "BTN with A5s" in text and "EV" in text


def test_sixmax_facing_an_open(server) -> None:
    status, data = _sixmax(
        server,
        {"hand": "KJo", "seat": "BB", "opener": "HJ", "open": "2.5", "opener_type": "lag"},
    )
    assert status == 200
    assert "BB with KJo" in data["lines"][0]  # the hand's name, not an index


@pytest.mark.parametrize(
    "body",
    [
        {"hand": "", "seat": "BTN"},
        {"hand": "A5s", "seat": "MP"},
        {"hand": "A5s", "seat": "BB", "opener": "BB"},
        {"hand": "A5s", "seat": "BTN", "limpers": "9"},
        {"hand": "A5s", "seat": "BTN", "table_type": "whale"},
    ],
)
def test_sixmax_bad_spots_are_a_400(server, body) -> None:
    status, data = _sixmax(server, body)
    assert status == 400 and "error" in data


def test_advise_needs_the_token(server) -> None:
    conn = http.client.HTTPConnection("127.0.0.1", server.port)
    conn.request("POST", "/api/advise", body=b"{}", headers={"Host": f"127.0.0.1:{server.port}"})
    assert conn.getresponse().status == 403


def _multiway(srv, body):
    request = urllib.request.Request(
        srv.url.rstrip("/") + "/api/multiway",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "X-Showdown-Token": srv.app.token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_multiway_postflop_is_labelled_approximate(server) -> None:
    status, data = _multiway(
        server,
        {
            "hero": "AsAh",
            "board": "Ad7c2d",
            "opponents": "3",
            "top": "40",
            "pot": "10",
            "to_call": "0",
        },
    )
    x = data["suggestion"]
    assert status == 200 and x["action"] == "bet"
    assert "approximate" in x["source"] and "4 players" in x["source"]


@pytest.mark.parametrize(
    "body",
    [
        {"hero": "AsAh", "board": "Ad7c2d", "opponents": "1", "pot": "10"},
        {"hero": "AsAh", "board": "Ad7c2d", "opponents": "9", "pot": "10"},
        {"hero": "AsAh", "board": "", "opponents": "2", "pot": "10"},
        {"hero": "AsAh", "board": "Ad7c2d", "opponents": "2", "top": "0", "pot": "10"},
        {"hero": "AsAh", "board": "Ad7c2d", "opponents": "2", "pot": "x"},
        {"hero": "AsAh", "board": "As7c2d", "opponents": "2", "pot": "10"},
    ],
)
def test_multiway_bad_spots_are_a_400(server, body) -> None:
    status, data = _multiway(server, body)
    assert status == 400 and "error" in data


def test_the_why_line_comes_with_postflop_advice(server) -> None:
    status, data = _multiway(
        server, {"hero": "AsAh", "board": "Ad7c2d", "opponents": "2", "pot": "10", "to_call": "5"}
    )
    assert (
        status == 200 and "Facing 5 bb into 10" in data["why"] and data["why"].endswith("so call.")
    )
    status, data = _post(
        server,
        {
            "hero": "AsAh",
            "board": "Ad7c2d",
            "seat": "sb",
            "stack": "100",
            "pot": "10",
            "to_call": "0",
        },
    )
    assert status == 200 and (data["why"] is None or data["why"].startswith("Nothing to call."))


def _api(srv, path, body, token=True):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Showdown-Token"] = srv.app.token
    request = urllib.request.Request(
        srv.url.rstrip("/") + path, data=json.dumps(body).encode(), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


@pytest.fixture
def logged(tmp_path):
    """A server that writes the hand log (DECISIONS 74) to a temporary file."""
    log = tmp_path / "advice.jsonl"
    srv = PlayServer(App(PushFoldStrategy.load(), LeducStrategy.load(), live_log=log), 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv, log
    srv.shutdown()
    srv.server_close()


def _lines(log):
    return [json.loads(line) for line in log.read_text("utf-8").splitlines()]


def test_each_suggestion_is_logged_with_its_why(logged) -> None:
    srv, log = logged
    status, data = _api(srv, "/api/advise", {"hero": "AsKd", "seat": "sb", "stack": "8"})
    assert status == 200 and data["logged"]
    status, data = _api(
        srv, "/api/multiway", {"hero": "AsAh", "board": "Ad7c2d", "pot": "10", "to_call": "5"}
    )
    assert status == 200
    first, second = _lines(log)
    assert first["suggestion"]["action"] == "jam" and first["spot"]["seat"] == "sb"
    assert sorted(first["spot"]["hero"]) == sorted("AsKd") and first["why"].startswith("EV: jam")
    assert second["suggestion"]["action"] == "call" and second["spot"]["board"] == "Ad7c2d"
    assert second["time"] == data["logged"]


def test_what_ian_did_is_appended_and_merged_newest_first(logged) -> None:
    srv, log = logged
    _, a = _api(srv, "/api/advise", {"hero": "AsKd", "seat": "sb", "stack": "8"})
    _, b = _api(srv, "/api/advise", {"hero": "7c2d", "seat": "sb", "stack": "8"})
    status, _ = _api(srv, "/api/took", {"for": a["logged"], "took": "fold"})
    assert status == 200
    with log.open("a", encoding="utf-8") as f:
        f.write("not json\n")
    status, data = _api(srv, "/api/live-log", {})
    assert status == 200
    newest, oldest = data["entries"]
    assert newest["time"] == b["logged"] and newest["took"] is None
    assert oldest["time"] == a["logged"] and oldest["took"] == "fold"
    assert len(log.read_text("utf-8").splitlines()) == 4  # nothing rewritten: 2 + 1 + the bad line


@pytest.mark.parametrize(
    "body", [{"for": "x", "took": "dance"}, {"for": 3, "took": "fold"}, {"took": "fold"}]
)
def test_a_bad_took_is_a_400(logged, body) -> None:
    status, data = _api(logged[0], "/api/took", body)
    assert status == 400 and "error" in data


def test_no_log_by_default(server, tmp_path) -> None:
    status, data = _api(server, "/api/advise", {"hero": "AsKd", "seat": "sb", "stack": "8"})
    assert status == 200 and data["logged"] is None
    assert _api(server, "/api/live-log", {}) == (200, {"entries": []})
    status, _ = _api(server, "/api/took", {"for": "x", "took": "fold"})
    assert status == 400


@pytest.mark.parametrize("path", ["/api/took", "/api/live-log"])
def test_the_log_routes_need_the_token(logged, path) -> None:
    status, _ = _api(logged[0], path, {}, token=False)
    assert status == 403


def test_two_suggestions_in_one_clock_tick_get_their_own_times(tmp_path, monkeypatch) -> None:
    """Windows' clock ticks about every 1.6 ms here, and a time is a suggestion's id: two logged in
    one tick shared it, so one "You did" tap marked both."""
    tick = datetime(2026, 12, 14, 2, 0, tzinfo=UTC)

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return tick

    monkeypatch.setattr(advice_log, "datetime", Frozen)
    log = tmp_path / "advice.jsonl"
    a = advice_log.append(log, {}, {"action": "jam"}, None)
    b = advice_log.append(log, {}, {"action": "fold"}, None)
    assert a != b
    advice_log.took(log, a, "fold")
    newest, oldest = advice_log.read(log)
    assert (newest["time"], newest["took"]) == (b, None) and oldest["took"] == "fold"
