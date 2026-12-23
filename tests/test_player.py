import sys
sys.path.insert(0, ".")

import pytest
from actors import PlayerActor
from core import OrderBook
from simulation.engine import SimulationEngine


@pytest.fixture
def market():
    """The player with 10,000 and a simple book: buyers at 99, sellers at 100."""
    book = OrderBook(initial_price=100.0, candle_size=5)
    book.limit_buy("a", 1000, price=99.00)
    book.limit_sell("b", 1000, price=100.00)
    return book, PlayerActor("player", book, 10_000.0)


def move_price(book, price):
    """Let two strangers trade at this price."""
    book.cancel_all("a"); book.cancel_all("b")
    book.limit_sell("b", 1000, price=price)
    book.market_buy("c", 1)
    book.limit_buy("a", 1000, price=price - 0.01)


def check_money(player):
    state = player.state()
    assert state["equity"] == pytest.approx(player.cash + player.inventory * player.orderbook.last_price, abs=0.02)
    assert state["equity"] == pytest.approx(10_000 + state["realizedPnl"] + state["unrealizedPnl"], abs=0.02)


def test_long_profit(market):
    book, player = market
    player.place_order("buy", "market", 50)
    move_price(book, 110.0)
    state = player.state()
    assert (state["position"], state["avgPrice"], state["unrealizedPnl"]) == (50, 100.0, 500.0)
    assert state["cash"] == 5_000.0

    player.place_order("sell", "market", 20)
    state = player.state()
    assert state["position"] == 30
    assert state["avgPrice"] == 100.0                   # selling a part keeps the average
    assert state["realizedPnl"] == pytest.approx(20 * 9.99)
    check_money(player)


def test_short_profit(market):
    book, player = market
    player.place_order("sell", "market", 50)
    assert player.state()["position"] == -50
    move_price(book, 90.0)
    player.place_order("buy", "market", 50)
    state = player.state()
    assert (state["position"], state["avgPrice"], state["unrealizedPnl"]) == (0, None, 0.0)
    assert state["realizedPnl"] == pytest.approx(50 * 9.0)
    check_money(player)


def test_average_price_mixes_and_flips(market):
    book, player = market
    player.place_order("buy", "market", 10)
    move_price(book, 102.0)
    player.place_order("buy", "market", 10)
    assert player.state()["avgPrice"] == 101.0

    player.place_order("sell", "market", 30)            # from 20 long to 10 short
    state = player.state()
    assert (state["position"], state["avgPrice"]) == (-10, 101.99)
    assert state["realizedPnl"] == pytest.approx(20 * 0.99)
    check_money(player)


def test_cannot_buy_more_than_the_equity(market):
    book, player = market
    with pytest.raises(ValueError, match="too big"):
        player.place_order("buy", "market", 101)
    player.place_order("buy", "market", 100)
    with pytest.raises(ValueError):
        player.place_order("buy", "limit", 1, 50.0)


def test_cannot_short_more_than_the_equity(market):
    book, player = market
    with pytest.raises(ValueError, match="short"):
        player.place_order("sell", "limit", 101, 100.5)
    player.place_order("sell", "market", 100)


def test_open_orders_count_too(market):
    book, player = market
    player.place_order("buy", "limit", 60, 98.0)
    with pytest.raises(ValueError, match="open orders"):
        player.place_order("buy", "limit", 60, 98.0)
    player.cancel_order(player.state()["orders"][0]["id"])
    player.place_order("buy", "limit", 60, 98.0)


def test_closing_is_always_allowed(market):
    """After a big loss the position can be worth more than the equity, but you must be able to leave."""
    book, player = market
    player.place_order("sell", "market", 100)
    move_price(book, 160.0)
    with pytest.raises(ValueError):
        player.place_order("sell", "market", 1)
    player.place_order("buy", "market", 100)
    assert player.inventory == 0
    check_money(player)


def test_market_order_never_waits(market):
    book, player = market
    book.cancel_all("b")
    book.limit_sell("b", 5, price=100.00)
    player.place_order("buy", "market", 20)
    assert player.inventory == 5
    assert player.state()["orders"] == []
    with pytest.raises(ValueError):
        player.place_order("buy", "market", 1)      # nobody is selling any more


def test_limit_order_waits_and_shows_what_is_left(market):
    book, player = market
    player.place_order("buy", "limit", 10, 99.50)
    book.market_sell("x", 4)
    order = player.state()["orders"][0]
    assert (order["side"], order["price"], order["quantity"], order["remaining"]) == ("buy", 99.50, 10, 6)


def test_player_through_the_engine():
    engine = SimulationEngine(seed=3)
    engine.run(100)
    last_id = max((e["id"] for e in engine.events_since(0)), default=0)
    engine.player_order("buy", "market", 40)
    engine.player_order("sell", "limit", 40, round(engine.book.best_ask * 1.2, 2))
    events = [e for e in engine.events_since(last_id) if e["kind"] == "player"]
    assert [(e["side"], e["size"]) for e in events] == [("buy", 40)]

    order_id = engine.player_state()["orders"][0]["id"]
    engine.run(3000)
    assert engine.player_state()["orders"][0]["id"] == order_id     # waits until cancelled
    engine.player_cancel(order_id)
    assert engine.player_state()["orders"] == []
    with pytest.raises(ValueError):
        engine.player_cancel(order_id)
    check_money(engine.player)


@pytest.mark.parametrize("args", [
    ("up", "market", 1, None), ("buy", "stop", 1, None), ("buy", "market", 0, None),
    ("buy", "market", 1.5, None), ("buy", "limit", 1, None), ("buy", "limit", 1, -5),
    ("buy", "market", "7", None), ("buy", "market", True, None),
])
def test_bad_player_orders_are_refused(args):
    with pytest.raises(ValueError):
        SimulationEngine(seed=3).player_order(*args)


def test_player_cannot_cancel_someone_elses_order():
    engine = SimulationEngine(seed=3)
    engine.run(20)
    with pytest.raises(ValueError):
        engine.player_cancel(engine.book.orders_of("mm_1")[0].id)


@pytest.mark.parametrize("side, back, price", [("buy", "sell", 105.0), ("sell", "buy", 95.0)])
def test_close_position_with_a_waiting_order(market, side, back, price):
    book, player = market
    player.place_order(side, "market", 100)
    player.place_order(back, "limit", 100, price)
    player.close_position()
    assert player.inventory == 0
    assert player.state()["orders"] == []
    check_money(player)
    with pytest.raises(ValueError, match="no position"):
        player.close_position()


def test_close_position_keeps_orders_when_nobody_trades(market):
    book, player = market
    player.place_order("buy", "market", 10)
    player.place_order("sell", "limit", 10, 120.0)
    book.cancel_all("a")
    with pytest.raises(ValueError, match="nobody"):
        player.close_position()
    assert len(player.state()["orders"]) == 1


def test_no_free_money_from_an_absurd_order():
    for seed in (1, 2):
        engine = SimulationEngine(seed=seed, mode="wild")
        engine.run(300)
        engine.player_order("buy", "market", 90)
        before = engine.book.last_price
        engine.player_order("sell", "limit", 90, round(before * 9, 2))
        engine.whale_action("market", "buy", 20_000)
        highest = 0
        for _ in range(100):
            engine.step()
            highest = max(highest, engine.book.last_price)
        assert highest < before * 1.2
        assert engine.player.inventory == 90


def test_trade_marker_is_in_the_candle_of_the_trade():
    engine = SimulationEngine(seed=3)
    engine.run(engine.config.CANDLE_SIZE * 2)       # paused exactly at the end of a candle
    engine.player_order("buy", "market", 5)
    assert engine.events_since(0)[-1]["tick"] == engine.trade_log()[-1].timestamp == engine.tick + 1


def test_own_orders_are_nobody_to_trade_with(market):
    book, player = market
    player.place_order("buy", "market", 50)
    book.cancel_all("a")
    player.place_order("buy", "limit", 5, 95.0)
    player.place_order("sell", "limit", 50, 105.0)
    with pytest.raises(ValueError, match="nobody"):
        player.close_position()
    assert player.inventory == 50
    assert len(player.state()["orders"]) == 2       # nothing was cancelled


@pytest.mark.parametrize("side, far", [("buy", 900.0), ("sell", 1.0)])
def test_only_prices_within_reach_count_for_a_market_order(side, far):
    book = OrderBook(initial_price=100.0, candle_size=5, max_distance=0.10)
    player = PlayerActor("player", book, 10_000.0)
    other = book.limit_sell if side == "buy" else book.limit_buy
    other("b", 1000, price=far)
    with pytest.raises(ValueError, match="nobody"):
        player.place_order(side, "market", 50)
    other("b", 5, price=100.0)
    player.place_order(side, "market", 50)          # the far price would make this look too expensive
    assert abs(player.inventory) == 5


def test_a_partial_close_says_why():
    events = []
    book = OrderBook(initial_price=100.0, candle_size=5, max_distance=0.10)
    player = PlayerActor("player", book, 10_000.0, emit=lambda *e: events.append(e))
    book.limit_sell("b", 50, price=100.0)
    player.place_order("buy", "market", 50)
    book.limit_buy("a", 3, price=99.0)
    book.limit_buy("a", 100, price=80.0)
    player.close_position()
    assert player.inventory == 47
    assert "wanted" not in events[0][-1]
    assert events[-1][-1].startswith("You sold 3 at 99.00 (wanted 50")


@pytest.mark.parametrize("side, back, wall", [("buy", "sell", 1.0), ("sell", "buy", 9.0)])
def test_no_free_money_from_an_empty_book(side, back, wall):
    """Paused: empty one side with whale clicks, place a wall at a silly price, trade with it."""
    engine = SimulationEngine(seed=1, mode="wild")
    engine.run(300)
    price = wall if back == "sell" else round(engine.book.last_price * wall, 2)
    for _ in range(9):
        try:
            engine.whale_action("market", back, 20_000)
        except ValueError:
            break
    with pytest.raises(ValueError):
        engine.whale_action("wall", back, 20_000, price)
    try:
        engine.player_order(side, "market", 80)
    except ValueError:
        pass
    engine.run(100)
    assert engine.player_state()["equity"] < 13_000


# ── margin call ───────────────────────────────────────────────────────────────

def short_player(level=0.30):
    """The player is 100 short from 100.00 with 20,000 in cash."""
    events = []
    book = OrderBook(initial_price=100.0, candle_size=5)
    player = PlayerActor("player", book, 10_000.0, margin_call_level=level,
                         emit=lambda *e: events.append(e))
    book.limit_buy("a", 1000, price=100.0)
    player.place_order("sell", "market", 100)
    events.clear()
    return book, player, events


def test_margin_call_closes_a_lost_short():
    book, player, events = short_player()
    move_price(book, 153.0)
    player.place_order("buy", "limit", 10, 90.0)
    player.check_margin()
    assert player.inventory == -100 and events == []    # 4,700 left for 15,300 is still enough

    move_price(book, 154.0)
    player.check_margin()
    assert player.inventory == 0
    assert player.state()["orders"] == []
    assert player.cash == pytest.approx(4_600)
    assert [e[0] for e in events] == ["margin", "player"]
    check_money(player)
    player.place_order("sell", "market", 10)            # trading is allowed again


def test_margin_call_continues_when_too_few_are_selling():
    book, player, events = short_player()
    move_price(book, 154.0)
    book.cancel_all("b")
    book.limit_sell("b", 30, price=154.0)
    player.check_margin()
    assert player.inventory == -70
    with pytest.raises(ValueError, match="Margin call"):
        player.place_order("sell", "market", 1)
    player.check_margin()                               # nobody there at all
    book.cancel_all("a")
    book.limit_sell("b", 100, price=120.0)              # the price came back, but it still finishes
    player.check_margin()
    assert player.inventory == 0
    assert [e[0] for e in events] == ["margin", "player", "player"]


def test_a_long_position_without_debt_gets_no_margin_call(market):
    book, player = market
    player.margin_call_level = 0.30
    player.place_order("buy", "market", 100)
    move_price(book, 2.0)
    player.check_margin()
    assert player.inventory == 100


@pytest.mark.parametrize("mode", ["calm", "wild"])
def test_a_short_never_loses_more_than_everything(mode):
    """The whale buys as much as it can for as long as the player is short."""
    engine = SimulationEngine(seed=2, mode=mode)
    engine.run(200)
    engine.player_order("sell", "market", 95)
    for _ in range(300):
        try:
            engine.whale_action("market", "buy", 20_000)
        except ValueError:
            pass
        engine.step()
        if engine.player.inventory == 0:
            break
    assert engine.player.inventory == 0
    assert 0 < engine.player.cash < 7_000
    assert "margin" in [e["kind"] for e in engine.events_since(0)]


def test_a_finished_margin_call_does_not_touch_the_next_position():
    """Paused: the call filled only partly, the player closes the rest and opens something new."""
    book, player, events = short_player()
    move_price(book, 154.0)
    book.cancel_all("b")
    book.limit_sell("b", 30, price=154.0)
    player.check_margin()
    assert player.inventory == -70
    book.limit_sell("b", 1000, price=154.0)
    player.close_position()
    player.place_order("buy", "market", 3)
    player.check_margin()
    assert player.inventory == 3
