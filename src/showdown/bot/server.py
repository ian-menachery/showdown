"""The local play server: stdlib HTTP on 127.0.0.1 only, JSON API, one page (DECISIONS 12, 23)."""

from __future__ import annotations

import json
import random
import secrets
import threading
from collections import Counter
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from showdown import lessons
from showdown.bot.policy import LeducStrategy, PushFoldStrategy
from showdown.bot.sessions import (
    LeducSession,
    PlayError,
    PostflopSession,
    PushFoldSession,
    SixmaxSession,
)
from showdown.history import history
from showdown.live import advice_log
from showdown.postflop.drill import LibraryEmpty
from showdown.sixmax_drill import LOG_DIR

HOST = "127.0.0.1"
MAX_BODY = 10_000
SIXMAX_SAMPLES = 10_000
"""Monte Carlo samples for one six-max spot typed into /live (the CLI's default is 40,000)."""
MAX_SESSIONS = 200
"""Oldest sessions are dropped past this, so memory stays bounded."""
CHART_TIMEOUT = 60.0
"""Seconds to wait for a drill's range chart (a six-max one takes about 6 s)."""
MIXED = ("sixmax", "pushfold")
"""The trainer's Mixed: facing an open is left out until a plain chart grades it (DECISIONS 79)."""
GATED_MIXED = ("sixmax", "open", "pushfold")
"""Gate U was scored with all three families in Mixed."""
REVIEW_MAX_BODY = 20_000_000
"""The Review tab posts a whole hand-history file (DECISIONS 63)."""


def _any(value: object, cast=str):
    """A filter value, or None for "any" or missing."""
    if value in (None, "", "any"):
        return None
    try:
        return cast(value)
    except (TypeError, ValueError):
        raise PlayError(f"bad filter value {value!r}") from None


@dataclass
class App:
    """Everything the handlers share: strategies, sessions and the launch token."""

    pushfold: PushFoldStrategy
    leduc: LeducStrategy
    log_dir: Path = LOG_DIR
    """Where the trainer's drill logs go (DECISIONS 62)."""
    live_log: Path | None = None
    """The /live hand log (DECISIONS 74); `showdown play` sets it, tests leave it off."""
    token: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    sessions: dict[str, object] = field(default_factory=dict)
    locks: dict[str, threading.Lock] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _advisor: object | None = None

    def create(self, body: dict) -> dict:
        seed = body.get("seed")
        rng = random.Random(seed if isinstance(seed, int) else secrets.randbits(64))
        game = body.get("game")
        if game == "pushfold":
            session: object = PushFoldSession(
                self.pushfold,
                seat=str(body.get("seat", "alternate")),
                depth_mode=str(body.get("depth_mode", "fixed")),
                depth=_int(body.get("depth", 10)),
                rng=rng,
            )
        elif game == "leduc":
            session = LeducSession(self.leduc, seat=str(body.get("seat", "alternate")), rng=rng)
        elif game == "trainer":
            family = _any(body.get("family"))
            if family == "postflop":
                try:
                    session = PostflopSession(
                        seed=seed if isinstance(seed, int) else secrets.randbits(32),
                        log_dir=self.log_dir,
                    )
                except LibraryEmpty as error:
                    raise PlayError(str(error)) from None
            else:
                session = self._sixmax_session(body, family, seed)
        else:
            raise PlayError("game must be pushfold, leduc or trainer")
        sid = secrets.token_urlsafe(12)
        with self._lock:
            self.sessions[sid] = session
            self.locks[sid] = threading.Lock()
            while len(self.sessions) > MAX_SESSIONS:  # dicts keep insertion order: drop the oldest
                oldest = next(iter(self.sessions))
                del self.sessions[oldest], self.locks[oldest]
        return {"session": sid, **session.view()}  # type: ignore[attr-defined]

    def _sixmax_session(self, body: dict, family: str | None, seed: object) -> SixmaxSession:
        return SixmaxSession(
            self.pushfold,
            families=(family,) if family else MIXED,
            seat=_any(body.get("seat")),
            limpers=_any(body.get("limpers"), int),
            ante=_any(body.get("ante"), float),
            kind=_any(body.get("type")),
            seed=seed if isinstance(seed, int) else secrets.randbits(32),
            log_dir=self.log_dir,
        )

    def _get(self, sid: object) -> tuple[object, threading.Lock]:
        with self._lock:
            if not isinstance(sid, str) or sid not in self.sessions:
                raise PlayError("unknown session")
            return self.sessions[sid], self.locks[sid]

    def hand(self, body: dict) -> dict:
        session, lock = self._get(body.get("session"))
        with lock:
            return session.new_hand()  # type: ignore[attr-defined]

    def act(self, body: dict) -> dict:
        session, lock = self._get(body.get("session"))
        with lock:
            return session.act(str(body.get("action")))  # type: ignore[attr-defined]

    def chart(self, body: dict) -> dict:
        """The answered trainer drill's range chart; waits while it builds (six-max: about 6 s),
        outside the session's lock so the next drill can be dealt meanwhile."""
        session, lock = self._get(body.get("session"))
        if not hasattr(session, "chart"):
            raise PlayError("only trainer drills have a range chart")
        with lock:
            pending = session.chart()
        return pending.result(timeout=CHART_TIMEOUT)

    def summary(self, sid: str | None) -> dict:
        session, lock = self._get(sid)
        with lock:
            return session.summary()  # type: ignore[attr-defined]

    def advise(self, body: dict) -> dict:
        """The live advisor on one heads-up spot typed into the /live page (suggest-only)."""
        from showdown.live.advisor import Advisor
        from showdown.live.explain import why
        from showdown.live.spot import Spot, SpotError

        def number(key: str, default: float | None = None) -> float | None:
            raw = body.get(key)
            if raw in (None, ""):
                return default
            try:
                return float(raw)
            except (TypeError, ValueError):
                raise PlayError(f"{key} must be a number") from None

        try:
            spot = Spot.parse(
                str(body.get("hero", "")),
                str(body.get("board", "")),
                seat=str(body.get("seat", "sb")),
                effective_bb=number("stack", 100.0),
                pot_bb=number("pot", 1.5),
                to_call_bb=number("to_call", 0.0),
                pot_type=str(body.get("pot_type", "srp")),
                preflop=str(body.get("facing", "sb_first")),
                villain_top=number("villain_top"),
            )
            with self._lock:
                if self._advisor is None:
                    self._advisor = Advisor.load(log_path=None)
            suggestion = self._advisor.suggest(spot)
        except (SpotError, ValueError, KeyError) as error:
            raise PlayError(f"bad spot: {error}") from None
        line = why(suggestion, pot_bb=spot.pot_bb, to_call_bb=spot.to_call_bb)
        return self._logged(spot.describe(), suggestion.as_dict(), line)

    def _logged(self, spot: dict, suggestion: dict, line: str | None) -> dict:
        logged = None
        if self.live_log is not None:
            logged = advice_log.append(self.live_log, spot, suggestion, line)
        return {"suggestion": suggestion, "why": line, "logged": logged}

    def took(self, body: dict) -> dict:
        """What Ian did for a logged suggestion (DECISIONS 74)."""
        if self.live_log is None:
            raise PlayError("the hand log is off")
        for_time = body.get("for")
        if not isinstance(for_time, str):
            raise PlayError("for must be the suggestion's logged time")
        try:
            advice_log.took(self.live_log, for_time, str(body.get("took")))
        except ValueError as error:
            raise PlayError(str(error)) from None
        return {}

    def live_entries(self, body: dict) -> dict:
        """The hand log for the Review tab, newest first."""
        return {"entries": advice_log.read(self.live_log) if self.live_log else []}

    def multiway(self, body: dict) -> dict:
        """Approximate postflop advice with 2 to 5 opponents, each on a top-N% range (DECISIONS 67)."""
        from showdown.equity.cards import make_combo, parse_cards
        from showdown.live.advisor import Advisor, top_range
        from showdown.live.explain import why
        from showdown.live.multiway import advise_multiway

        try:
            a, b = parse_cards(str(body.get("hero", "")))
            board = parse_cards(str(body.get("board", "")))
            opponents = int(body.get("opponents") or 2)
            top = float(body.get("top") or 50)
            if not 2 <= opponents <= 5:
                raise ValueError("opponents must be 2 to 5")
            if not 1 <= top <= 100:
                raise ValueError("top % must be 1 to 100")
            with self._lock:
                if self._advisor is None:
                    self._advisor = Advisor.load(log_path=None)
            combos = top_range(top, self._advisor.strategy.matrix)
            pot = float(body.get("pot") or 0)
            to_call = float(body.get("to_call") or 0)
            suggestion = advise_multiway(
                make_combo(a, b),
                board,
                [combos] * opponents,
                pot_bb=pot,
                to_call_bb=to_call,
                label=f"{opponents} opponents, each top {top:g}%",
            )
        except (ValueError, KeyError, TypeError) as error:
            raise PlayError(f"bad spot: {error}") from None
        line = why(suggestion, pot_bb=pot, to_call_bb=to_call)
        spot = {
            "hero": str(body.get("hero", "")).strip(),
            "board": str(body.get("board", "")).strip(),
            "opponents": opponents,
            "top": top,
            "pot_bb": pot,
            "to_call_bb": to_call,
        }
        return self._logged(spot, suggestion.as_dict(), line)

    def sixmax(self, body: dict) -> dict:
        """One six-max preflop spot (unopened, limped or facing an open) against player types:
        the engine's text answer, as `showdown sixmax` prints it (suggest-only)."""
        from showdown import sixmax as S

        try:
            ante = float(body.get("ante") or 0.0)
            opener = str(body.get("opener") or "").upper()
            hand = S.parse_hand(str(body.get("hand", "")))
            types = S.load_types()
            table = str(body.get("table_type") or "standard")
            seat = str(body.get("seat", "")).upper()
            if opener:
                op = S.opener(opener, str(body.get("opener_type") or "standard"), types=types)
                size = float(body.get("open") or 2.5)
                spot = S.OpenSpot(seat, op, size, ante)
                p = S.compose("standard", table, types=types)
                answer = S.answer(spot, p, hand, samples=SIXMAX_SAMPLES, seed=0)
                lines = S.describe_open(spot, p.for_seat(op.seat), answer.hand, types[op.kind].name)
            else:
                spot = S.Spot(seat, int(body.get("limpers") or 0), ante)
                limp = str(body.get("limpers_type") or "standard")
                p = S.compose(limp, table, types=types).for_seat(spot.seat)
                answer = S.answer(spot, p, hand, samples=SIXMAX_SAMPLES, seed=0)
                lines = S.describe_spot(spot, p, answer.hand)
        except (ValueError, KeyError, TypeError) as error:
            raise PlayError(f"bad spot: {error}") from None
        return {"lines": lines + [""] + S.describe_answer(answer, SIXMAX_SAMPLES, 0)}

    def review(self, body: dict) -> dict:
        """The leak finder on a PokerStars export posted from the page, read in memory and
        never saved (DECISIONS 63)."""
        from showdown import sixmax_review as V
        from showdown.hh.parse import parse_pokerstars

        text = body.get("text")
        if not isinstance(text, str) or not text.strip():
            raise PlayError("pick a PokerStars hand-history file")
        name = str(body.get("name") or "upload.txt")
        parsed = parse_pokerstars(text, name)
        if not parsed.records:
            raise PlayError("no hands could be read from this file")
        player = str(body.get("player") or "").strip() or hero_of(parsed.records)
        decisions, players = V.review_typed(parsed.records, player)
        summary = V.summarize_typed(decisions, players, player)
        report = V.describe_typed(parsed, summary, player)
        leaks = [
            leak
            | {
                "hands": [V.hand_line(d) for d in leak["hands"]],
                "lesson": lessons.card(leak["lesson"]) | {"text": ""},
            }
            for leak in summary["leaks"]
        ]
        return {"player": player, "report": report, "summary": summary | {"leaks": leaks}}


def hero_of(records) -> str:
    """The player whose hole cards are known in the most hands."""
    seen = Counter(p.name for r in records for p in r.players if p.hole is not None)
    if not seen:
        raise PlayError("no hole cards in this file; type the player's name")
    return seen.most_common(1)[0][0]


def _int(value: object) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise PlayError("depth must be an integer") from None


def page(token: str, name: str = "index.html") -> bytes:
    html = resources.files("showdown.bot").joinpath(f"static/{name}").read_text("utf-8")
    return html.replace("{{TOKEN}}", token).encode("utf-8")


def lesson(lesson_id: str | None) -> dict:
    try:
        return lessons.card(str(lesson_id))
    except ValueError as error:
        raise PlayError(str(error)) from None


class PlayServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, app: App, port: int = 0) -> None:
        self.app = app
        super().__init__((HOST, port), Handler)

    @property
    def port(self) -> int:
        return self.server_address[1]

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self.port}/"


class Handler(BaseHTTPRequestHandler):
    server: PlayServer
    server_version = "showdown"

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass  # quiet; the CLI prints the URL and errors go back as JSON

    def _host_ok(self) -> bool:
        port = self.server.port
        return self.headers.get("Host", "") in (f"{HOST}:{port}", f"localhost:{port}")

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"), "application/json")

    def do_GET(self) -> None:  # noqa: N802
        if not self._host_ok():
            self._json(403, {"error": "forbidden host"})
            return
        url = urlparse(self.path)
        app = self.server.app
        if url.path == "/":
            self._send(200, page(app.token), "text/html; charset=utf-8")
        elif url.path == "/trainer":
            self._send(200, page(app.token, "trainer.html"), "text/html; charset=utf-8")
        elif url.path == "/live":
            self._send(200, page(app.token, "live.html"), "text/html; charset=utf-8")
        elif url.path == "/api/summary":
            sid = parse_qs(url.query).get("session", [None])[0]
            self._dispatch(lambda: app.summary(sid))
        elif url.path == "/api/history":
            self._dispatch(lambda: history(app.log_dir))
        elif url.path == "/api/lesson":
            lesson_id = parse_qs(url.query).get("id", [None])[0]
            self._dispatch(lambda: lesson(lesson_id))
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        app = self.server.app
        if not self._host_ok() or self.headers.get("X-Showdown-Token") != app.token:
            self._json(403, {"error": "forbidden"})
            return
        routes = {
            "/api/session": app.create,
            "/api/hand": app.hand,
            "/api/act": app.act,
            "/api/chart": app.chart,
            "/api/review": app.review,
            "/api/advise": app.advise,
            "/api/sixmax": app.sixmax,
            "/api/multiway": app.multiway,
            "/api/took": app.took,
            "/api/live-log": app.live_entries,
        }
        path = urlparse(self.path).path
        route = routes.get(path)
        if route is None:
            self._json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0:
            self._json(400, {"error": "bad Content-Length"})
            return
        if length > (REVIEW_MAX_BODY if path == "/api/review" else MAX_BODY):
            self._json(413, {"error": "request too large"})
            return
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._json(400, {"error": "body must be JSON"})
            return
        if not isinstance(body, dict):
            self._json(400, {"error": "body must be a JSON object"})
            return
        self._dispatch(lambda: route(body))

    def _dispatch(self, call) -> None:
        try:
            self._json(200, call())
        except PlayError as error:
            self._json(400, {"error": str(error)})
