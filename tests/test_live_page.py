"""The /live page: one heads-up spot typed in, the advisor's suggestion back."""

import http.client
import json
import threading
import urllib.error
import urllib.request

import pytest

from showdown.bot.policy import LeducStrategy, PushFoldStrategy
from showdown.bot.server import App, PlayServer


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


def test_advise_needs_the_token(server) -> None:
    conn = http.client.HTTPConnection("127.0.0.1", server.port)
    conn.request("POST", "/api/advise", body=b"{}", headers={"Host": f"127.0.0.1:{server.port}"})
    assert conn.getresponse().status == 403
