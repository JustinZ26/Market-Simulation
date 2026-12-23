import sys
sys.path.insert(0, ".")

import json
import time
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from core.order import Trade
from server.app import create_app, is_local_origin
from server.book_view import bucket_side
from server.commands import MAX_MESSAGE_CHARS, parse_command, read_ref
from server.live import MAX_CLOSED_PER_FRAME, Client, LiveMarket, newest_events
from server.run import reserve_port
from server.session import START_TIME, MarketSession


# ── a small fake engine that follows docs/ARCHITECTURE.md ────────────────────

def make_config(**changes):
    values = dict(
        SERVER_HOST="127.0.0.1", SERVER_PORT=8000, SPEEDS=(1, 5, 20), FRAMES_PER_SECOND=50,
        TICKS_PER_SECOND=10, CANDLE_SIZE=5, BOOK_BUCKET=0.05, BOOK_VIEW_RANGE=0.04,
        MAX_CANDLES_SENT=8, MAX_BOOK_HISTORY=4, BIG_TRADE_SIZE=100, MAX_BIG_TRADES=3, WHALE_DEFAULT_SIZE=2000, WHALE_MAX_SIZE=20000,
        RANDOM_SEED=42, MARKET_MODE="wild", WARMUP_CANDLES=3,
    )
    return SimpleNamespace(**{**values, **changes})


class FakeEngine:
    """One trade per tick, and the best bid size equals the tick, so book history can be checked."""

    def __init__(self, config, seed=None, mode=None):
        self.cfg, self.seed, self.mode = config, seed, mode or config.MARKET_MODE
        self.tick = 0
        self.calls = []
        self.fail_on_step = False
        self.trades, self.events = [], []
        self.actors = [SimpleNamespace(actor_id="r1", group="retail"),
                       SimpleNamespace(actor_id="m1", group="maker")]
        self.book = SimpleNamespace(
            last_price=100.0, best_bid=99.99, best_ask=100.01,
            ohlc=SimpleNamespace(candles=[], current=None),
            depth=lambda: {"bids": [(99.99, self.tick)], "asks": [(100.01, 7)]},
            trades_since=lambda i: [t for t in self.trades if t.id > i],
        )

    def step(self):
        if self.fail_on_step:
            raise RuntimeError("engine bug")
        self.tick += 1
        self.trades.append(Trade("r1", "m1", 100.0, 1, self.tick, self.tick, "buy"))
        self.events.append({"id": self.tick, "tick": self.tick, "kind": "news", "text": "x"})
        candle = SimpleNamespace(open=100.0, high=100.0, low=100.0, close=100.0, volume=5, tick=self.tick)
        ohlc = self.book.ohlc
        ohlc.current = candle
        if self.tick % self.cfg.CANDLE_SIZE == 0:
            ohlc.candles.append(candle)
            ohlc.current = None

    def events_since(self, i):
        return [e for e in self.events if e["id"] > i]

    def group_stats(self):
        return [{"group": "retail", "label": "Retail", "count": 1, "position": 0,
                 "pnl": 0.0, "bought": 0, "sold": 0}]

    def player_state(self):
        return {"cash": 10000.0, "position": 0, "orders": []}

    def set_wall_reaction(self, enabled):
        self.wall_reaction = enabled

    def whale_action(self, kind, side, size, price=None):
        self.calls.append(("whale", kind, side, size, price))

    def trigger_news(self, direction):
        self.calls.append(("news", direction))
        raise KeyError("a bug inside the engine")

    def player_order(self, side, order_type, quantity, price=None):
        if quantity > 100:
            raise ValueError("You cannot afford that.")
        self.calls.append(("order", side, order_type, quantity, price))

    def player_close(self):
        self.calls.append(("close",))

    def player_cancel(self, order_id):
        self.calls.append(("cancel", order_id))


def make_session(cfg, candles=0):
    session = MarketSession(FakeEngine(cfg, seed=1), 1, cfg)
    for _ in range(candles * cfg.CANDLE_SIZE):
        session.step()
    return session


def make_live(candles=0, **changes):
    cfg = make_config(**changes)
    live = LiveMarket(cfg, FakeEngine)
    live.session = make_session(cfg, candles)
    return live


@contextmanager
def connected(cfg=None):
    """A running server with one paused browser that has its snapshot."""
    app = create_app(cfg or make_config(), engine_factory=FakeEngine)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        snapshot = ws.receive_json()
        ws.send_json({"type": "pause"})
        receive(ws, lambda m: m["type"] == "frame" and not m["status"]["running"])
        yield SimpleNamespace(app=app, live=app.state.live, http=http, ws=ws, snapshot=snapshot)


def receive(ws, wanted, limit=300):
    for _ in range(limit):
        message = ws.receive_json()
        if wanted(message):
            return message
    raise AssertionError("the expected message never came")


def is_error(message):
    return message["type"] == "error"


# ── order book groups ────────────────────────────────────────────────────────

def test_bids_round_down_and_asks_round_up():
    assert bucket_side([(100.04, 5), (100.01, 2), (99.99, 1)], 0.05, "bids", 100, 0.04) == [[100.0, 7], [99.95, 1]]
    assert bucket_side([(100.01, 5), (100.05, 2), (100.06, 1)], 0.05, "asks", 100, 0.04) == [[100.05, 7], [100.1, 1]]


def test_prices_on_a_bucket_edge_stay_there():
    for i in range(1, 4000):
        price = round(i * 0.05, 2)
        for side in ("bids", "asks"):
            assert bucket_side([(price, 1)], 0.05, side, price, 0.04) == [[price, 1]]


def test_only_levels_near_the_price_are_kept():
    assert bucket_side([(100, 1), (96, 1), (95.9, 1)], 0.05, "bids", 100, 0.04) == [[100.0, 1], [96.0, 1]]
    assert bucket_side([(100, 1), (104, 1), (104.1, 1)], 0.05, "asks", 100, 0.04) == [[100.0, 1], [104.0, 1]]
    # after a jump the best levels can be the far ones
    assert bucket_side([(110, 1), (100, 1)], 0.05, "bids", 100, 0.04) == [[100.0, 1]]
    assert bucket_side([], 0.05, "asks", 100, 0.04) == []


# ── candles and their books ──────────────────────────────────────────────────

def test_every_candle_keeps_the_book_of_its_own_close():
    live = make_live()
    client = Client()
    live.next_message(client)
    for _ in range(17):                 # three candles close between two frames
        live.session.step()
    live.changed()
    frame = live.next_message(client)
    assert [c["book"]["bids"][0][1] for c in frame["closed"]] == [5, 10, 15]
    assert [c["candle"]["time"] for c in frame["closed"]] == [START_TIME, START_TIME + 0.5, START_TIME + 1]
    assert frame["candle"]["time"] == START_TIME + 1.5
    assert live.next_message(client)["closed"] == []


def test_history_is_capped_and_survives_a_trimmed_engine_list():
    cfg = make_config()
    session = make_session(cfg, candles=20)
    del session.engine.book.ohlc.candles[:15]
    for _ in range(5):
        session.step()
    assert session.closed_total == 21
    assert len(session.history) == 8
    assert session.history[-1]["candle"]["time"] == START_TIME + 20 * 0.5


def test_a_browser_far_behind_gets_a_new_snapshot():
    live = make_live(MAX_CANDLES_SENT=1000)
    slow, fast = Client(), Client()
    live.next_message(slow), live.next_message(fast)
    for _ in range(MAX_CLOSED_PER_FRAME):
        for _ in range(5):
            live.session.step()
        assert live.next_message(fast)["type"] == "frame"
    assert len(live.next_message(slow)["closed"]) == MAX_CLOSED_PER_FRAME
    for _ in range((MAX_CLOSED_PER_FRAME + 1) * 5):
        live.session.step()
    assert live.next_message(slow)["type"] == "snapshot"


# ── real-time pacing ─────────────────────────────────────────────────────────

def test_speed_sets_the_number_of_ticks():
    live = make_live(FRAMES_PER_SECOND=10)
    assert sum(live.advance(0.1) for _ in range(50)) == pytest.approx(50, abs=1)
    live.execute({"type": "speed", "value": 20})
    assert sum(live.advance(0.1) for _ in range(50)) == pytest.approx(1000, abs=1)


def test_a_long_freeze_is_not_caught_up():
    live = make_live(FRAMES_PER_SECOND=10)
    live.execute({"type": "speed", "value": 20})
    assert live.advance(3600) <= 50


def test_a_slow_engine_cannot_block_the_loop():
    live = make_live(FRAMES_PER_SECOND=10)
    live.session.engine.step = lambda: time.sleep(0.03)
    live.execute({"type": "speed", "value": 20})
    assert live.advance(1) < 10


# ── checking commands ────────────────────────────────────────────────────────

@pytest.mark.parametrize("command, clean", [
    ({"type": "play"}, {"type": "play"}),
    ({"type": "speed", "value": 5}, {"type": "speed", "value": 5}),
    ({"type": "reset", "mode": "calm", "seed": None}, {"type": "reset", "mode": "calm", "seed": None}),
    ({"type": "whale", "kind": "wall", "side": "sell", "size": 5000, "price": 105},
     {"type": "whale", "kind": "wall", "side": "sell", "size": 5000, "price": 105.0}),
    ({"type": "whale", "kind": "market", "side": "buy", "size": 1},
     {"type": "whale", "kind": "market", "side": "buy", "size": 1, "price": None}),
    ({"type": "order", "side": "buy", "orderType": "limit", "quantity": 10, "price": 99.5},
     {"type": "order", "side": "buy", "order_type": "limit", "quantity": 10, "price": 99.5}),
    ({"type": "cancel", "id": 77}, {"type": "cancel", "id": 77}),
    ({"type": "closePosition"}, {"type": "closePosition"}),
])
def test_good_commands(command, clean):
    assert parse_command(json.dumps(command), make_config()) == clean


BAD_MESSAGES = [
    "", "hello", "[]", "null", "5", "{}", '{"type": 5}', '{"type": ["play"]}', '{"type": "explode"}',
    "[" * 1900, "x" * (MAX_MESSAGE_CHARS + 1),
    '{"type": "speed"}', '{"type": "speed", "value": 3}', '{"type": "speed", "value": true}',
    '{"type": "speed", "value": "5"}', '{"type": "speed", "value": NaN}',
    '{"type": "reset", "mode": "crazy"}', '{"type": "reset", "mode": "calm", "seed": -1}',
    '{"type": "reset", "mode": "calm", "seed": 1.5}', '{"type": "reset", "mode": "calm", "seed": true}',
    '{"type": "wallReaction", "enabled": 1}', '{"type": "news", "direction": "up"}',
    '{"type": "whale", "kind": "wall", "side": "sell", "size": 100}',
    '{"type": "whale", "kind": "wall", "side": "sell", "size": 100, "price": -1}',
    '{"type": "whale", "kind": "wall", "side": "sell", "size": 100, "price": Infinity}',
    '{"type": "whale", "kind": "wall", "side": "sell", "size": 100, "price": 1e999}',
    '{"type": "whale", "kind": "wall", "side": "sell", "size": 100, "price": "105"}',
    '{"type": "whale", "kind": "market", "side": "sell", "size": 20001}',
    '{"type": "whale", "kind": "market", "side": "sell", "size": 0}',
    '{"type": "whale", "kind": "market", "side": "sell", "size": true}',
    '{"type": "order", "side": "up", "orderType": "market", "quantity": 1}',
    '{"type": "order", "side": "buy", "orderType": "limit", "quantity": 1}',
    '{"type": "order", "side": "buy", "orderType": "market", "quantity": 1.5}',
    '{"type": "order", "side": "buy", "orderType": "market", "quantity": 1' + "0" * 400 + "}",
    '{"type": "cancel", "id": "77"}', '{"type": "cancel"}',
]


@pytest.mark.parametrize("text", BAD_MESSAGES, ids=range(len(BAD_MESSAGES)))
def test_bad_commands_give_a_message(text):
    with pytest.raises(ValueError) as error:
        parse_command(text, make_config())
    assert 5 < len(str(error.value)) < 200


@pytest.mark.parametrize("quantity", [0, None, 1.5])
def test_an_empty_shares_box_gives_a_friendly_message(quantity):
    command = {"type": "order", "side": "buy", "orderType": "market", "quantity": quantity}
    with pytest.raises(ValueError, match="^Enter a number of shares between 1 and 1,000,000.$"):
        parse_command(json.dumps(command), make_config())


# ── big trades ───────────────────────────────────────────────────────────────

def test_a_big_order_is_added_up_from_its_small_trades():
    session = make_session(make_config())
    trades = session.engine.trades
    trades += [Trade("r1", "m1", 100.0, 60, 0, 1, "buy"), Trade("r1", "m1", 101.0, 60, 0, 2, "buy"),
               Trade("r1", "m1", 100.0, 99, 0, 3, "sell")]     # another taker and side, just too small
    assert session.big_trades_since(0) == [
        {"id": 1, "tick": 0, "side": "buy", "size": 120, "price": 100.5, "group": "retail"}]
    assert [t["big"] for t in session.trades_json(trades)] == [True, True, False]
    assert session.big_trades_since(1) == []       # nothing is counted twice


def test_only_the_newest_big_trades_are_kept():
    session = make_session(make_config())
    session.engine.trades += [Trade("r1", "m1", 100.0, 100, i, i, "buy") for i in range(1, 6)]
    assert [t["id"] for t in session.big_trades_since(0)] == [3, 4, 5]


# ── the live connection ──────────────────────────────────────────────────────

def test_snapshot_and_frame_shapes():
    with connected() as page:
        snap = page.snapshot
        assert set(snap) == {"type", "config", "status", "candles", "bookHistory", "frame"}
        assert snap["config"] == {
            "ticksPerSecond": 10, "candleTicks": 5, "candleSeconds": 0.5, "speeds": [1, 5, 20],
            "modes": ["calm", "wild"], "bucket": 0.05, "whaleSize": 2000, "whaleMaxSize": 20000,
            "bigTradeSize": 100,
        }
        assert set(snap["status"]) == {"tick", "running", "speed", "mode", "wallReaction", "seed"}
        assert len(snap["candles"]) >= 3        # the warm-up filled the chart
        assert set(snap["candles"][0]) == {"time", "open", "high", "low", "close", "volume"}
        assert set(snap["bookHistory"][0]) == {"time", "bids", "asks"}

        frame = snap["frame"]
        assert set(frame) == {"type", "status", "price", "bestBid", "bestAsk", "closed", "candle",
                              "book", "trades", "bigTrades", "groups", "events", "player"}
        assert frame["closed"] == [] and frame["events"]
        assert frame["trades"][0] == {"id": 1, "tick": 1, "price": 100.0, "quantity": 1,
                                      "side": "buy", "buyer": "retail", "seller": "maker", "big": False}


def test_the_market_runs_and_nothing_is_missed():
    app = create_app(make_config(), engine_factory=FakeEngine)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        snapshot = ws.receive_json()
        times = [c["time"] for c in snapshot["candles"]]
        ids = [t["id"] for t in snapshot["frame"]["trades"]]
        ws.send_json({"type": "speed", "value": 20})
        while len(times) < 20:
            frame = ws.receive_json()
            times += [c["candle"]["time"] for c in frame["closed"]]
            ids += [t["id"] for t in frame["trades"]]
        assert times == [START_TIME + i * 0.5 for i in range(len(times))]
        assert ids == list(range(1, len(ids) + 1))


def test_pause_stops_time_and_commands_still_work():
    with connected() as page:
        tick = page.live.session.engine.tick
        time.sleep(0.3)
        assert page.live.session.engine.tick == tick
        page.ws.send_json({"type": "order", "side": "buy", "orderType": "limit", "quantity": 3, "price": 99})
        assert page.ws.receive_json()["type"] == "frame"
        assert page.live.session.engine.calls == [("order", "buy", "limit", 3, 99.0)]
        page.ws.send_json({"type": "play"})
        receive(page.ws, lambda m: m["status"]["tick"] > tick)


def test_reset_gives_a_new_market():
    with connected() as page:
        page.ws.send_json({"type": "reset", "mode": "calm", "seed": 7})
        snap = receive(page.ws, lambda m: m["type"] == "snapshot")
        assert (snap["status"]["mode"], snap["status"]["seed"], snap["status"]["tick"]) == ("calm", 7, 15)
        assert snap["status"]["running"] is False       # a reset does not press play
        page.ws.send_json({"type": "reset", "mode": "calm", "seed": None})
        snap = receive(page.ws, lambda m: m["type"] == "snapshot")
        assert isinstance(snap["status"]["seed"], int) and snap["status"]["seed"] != 7


def test_wall_reaction_survives_a_reset():
    with connected() as page:
        page.ws.send_json({"type": "wallReaction", "enabled": False})
        assert page.ws.receive_json()["status"]["wallReaction"] is False
        page.ws.send_json({"type": "reset", "mode": "wild", "seed": 1})
        receive(page.ws, lambda m: m["type"] == "snapshot")
        assert page.live.session.engine.wall_reaction is False


def test_bad_input_only_bothers_the_sender():
    with connected() as page, page.http.websocket_connect("/ws") as other:
        other.receive_json()
        page.ws.send_text("nonsense")
        assert is_error(page.ws.receive_json())
        page.ws.send_bytes(b"\x00\xff")
        assert is_error(page.ws.receive_json())
        page.ws.send_json({"type": "order", "side": "buy", "orderType": "market", "quantity": 101})
        assert page.ws.receive_json() == {"type": "error", "message": "You cannot afford that."}
        page.ws.send_json({"type": "news", "direction": "good"})     # the fake engine crashes on this
        assert "still running" in page.ws.receive_json()["message"]
        # The next thing the other browser hears is the result of a valid command, not an error.
        page.ws.send_json({"type": "speed", "value": 5})
        assert other.receive_json()["status"]["speed"] == 5


def test_a_command_with_a_ref_gets_an_answer():
    with connected() as page:
        order = {"type": "order", "side": "buy", "orderType": "market"}
        page.ws.send_json({**order, "quantity": 5, "ref": 1})
        assert receive(page.ws, lambda m: m["type"] == "done") == {"type": "done", "ref": 1}
        page.ws.send_json({**order, "quantity": 101, "ref": 2})
        assert receive(page.ws, is_error) == {"type": "error", "message": "You cannot afford that.", "ref": 2}
        page.ws.send_json({"type": "nonsense", "ref": 3})
        assert receive(page.ws, is_error)["ref"] == 3


@pytest.mark.parametrize("text", [None, "", "[1]", "{", '{"ref": true}', '{"ref": "1"}', '{"ref": -1}', "[" * 1500])
def test_a_bad_ref_is_ignored(text):
    assert read_ref(text) is None


def test_a_reload_keeps_your_old_trades():
    events = [{"id": i, "kind": "player" if i == 2 else "news"} for i in range(1, 101)]
    assert [e["id"] for e in newest_events(events, 3)] == [2, 98, 99, 100]
    assert newest_events(events[:2], 3) == events[:2]


def test_an_engine_crash_is_reported_and_a_reset_recovers(caplog):
    with connected() as page:
        page.live.session.engine.fail_on_step = True
        page.ws.send_json({"type": "play"})
        assert "internal error" in receive(page.ws, is_error)["message"]
        assert "engine bug" in caplog.text
        page.ws.send_json({"type": "reset", "mode": "wild", "seed": 1})
        receive(page.ws, lambda m: m["type"] == "snapshot")
        page.ws.send_json({"type": "play"})
        receive(page.ws, lambda m: m["type"] == "frame" and m["status"]["tick"] > 15)


# ── safety and the page itself ───────────────────────────────────────────────

@pytest.mark.parametrize("origin, allowed", [
    (None, True), ("http://127.0.0.1:8000", True), ("http://localhost:8000", True),
    ("http://localhost:3000", False), ("https://localhost:8000", False), ("http://evil.com:8000", False),
    ("http://127.0.0.1.evil.com:8000", False), ("null", False), ("", False), ("http://localhost:abc", False),
])
def test_only_our_own_page_may_connect(origin, allowed):
    assert is_local_origin(origin, 8000) is allowed


def test_a_foreign_page_is_refused():
    app = create_app(make_config(), engine_factory=FakeEngine)
    with TestClient(app) as http:
        with pytest.raises(WebSocketDisconnect):
            with http.websocket_connect("/ws", headers={"origin": "http://evil.com"}):
                pass
        with http.websocket_connect("/ws", headers={"origin": "http://127.0.0.1:8000"}) as ws:
            assert ws.receive_json()["type"] == "snapshot"


def test_static_page(tmp_path):
    (tmp_path / "index.html").write_text("<h1>hi</h1>")
    (tmp_path / "app.js").write_text("1")
    app = create_app(make_config(), engine_factory=FakeEngine, web_folder=tmp_path)
    with TestClient(app) as http:
        page = http.get("/")
        assert page.status_code == 200 and "hi" in page.text
        assert page.headers["cache-control"] == "no-store"
        assert http.get("/app.js").headers["content-type"].startswith("text/javascript")
        assert http.get("/nope.js").status_code == 404
        assert http.get("/..%2fmain.py").status_code == 404


def test_a_busy_port_is_noticed():
    first = reserve_port("127.0.0.1", 0)
    try:
        assert reserve_port("127.0.0.1", first.getsockname()[1]) is None
    finally:
        first.close()


# ── the real market behind the real server ───────────────────────────────────

def test_with_the_real_engine():
    import simulation.config as real
    from simulation.engine import SimulationEngine
    settings = {name: getattr(real, name) for name in dir(real) if name.isupper()}
    cfg = SimpleNamespace(**{**settings, "WARMUP_CANDLES": 2})
    with TestClient(create_app(cfg, engine_factory=SimulationEngine, mode="calm", seed=3)) as http:
        with http.websocket_connect("/ws") as ws:
            snap = ws.receive_json()
            assert snap["status"]["mode"] == "calm" and snap["status"]["seed"] == 3
            assert len(snap["candles"]) == len(snap["bookHistory"]) == 2
            groups = {g["group"] for g in snap["frame"]["groups"]}
            assert groups == {"maker", "retail", "trend", "informed", "whale", "player"}
            assert {t["buyer"] for t in snap["frame"]["trades"]} <= groups
            ws.send_json({"type": "pause"})
            ws.send_json({"type": "order", "side": "buy", "orderType": "market", "quantity": 5})
            receive(ws, lambda m: m["type"] == "frame" and m["player"]["position"] == 5)
            ws.send_json({"type": "whale", "kind": "market", "side": "sell", "size": 2000})
            receive(ws, lambda m: any(e["kind"] == "market" for e in m["events"]))
            ws.send_json({"type": "order", "side": "buy", "orderType": "market", "quantity": 5})
            ws.send_json({"type": "closePosition", "ref": 1})
            assert receive(ws, lambda m: m.get("ref") == 1)["type"] == "done"
            receive(ws, lambda m: m["type"] == "frame" and m["player"]["position"] == 0)
