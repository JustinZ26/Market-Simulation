import sys
sys.path.insert(0, ".")

import pytest
from core import OrderBook, Side


# ── helpers ──────────────────────────────────────────────────────────────────

def fresh_book():
    return OrderBook(initial_price=100.0, candle_size=5)


# ── basic matching ────────────────────────────────────────────────────────────

def test_market_buy_hits_ask():
    book = fresh_book()
    book.limit_sell("seller", 10, price=100.50)
    trades = book.market_buy("buyer", 5)

    assert len(trades) == 1
    assert trades[0].price    == 100.50
    assert trades[0].quantity == 5
    assert trades[0].buyer_id  == "buyer"
    assert trades[0].seller_id == "seller"


def test_market_sell_hits_bid():
    book = fresh_book()
    book.limit_buy("buyer", 10, price=99.50)
    trades = book.market_sell("seller", 5)

    assert len(trades) == 1
    assert trades[0].price    == 99.50
    assert trades[0].quantity == 5


def test_limit_order_rests_when_no_match():
    book = fresh_book()
    trades = book.limit_buy("buyer", 5, price=99.00)

    assert trades == []          # no match
    assert book.best_bid == 99.00


def test_limit_order_crosses_immediately():
    book = fresh_book()
    book.limit_sell("seller", 10, price=99.00)
    # limit buy at 100 should immediately match the 99 ask
    trades = book.limit_buy("buyer", 5, price=100.00)

    assert len(trades) == 1
    assert trades[0].price == 99.00   # fills at the resting ask price


def test_partial_fill_leaves_remainder():
    book = fresh_book()
    book.limit_sell("seller", 3, price=100.00)
    trades = book.market_buy("buyer", 10)

    assert len(trades) == 1
    assert trades[0].quantity == 3    # only 3 available
    assert book.best_ask is None      # ask fully consumed


# ── price helpers ─────────────────────────────────────────────────────────────

def test_best_bid_and_ask():
    book = fresh_book()
    book.limit_buy("b1", 5, price=99.00)
    book.limit_buy("b2", 5, price=98.00)
    book.limit_sell("s1", 5, price=101.00)
    book.limit_sell("s2", 5, price=102.00)

    assert book.best_bid == 99.00    # highest bid wins
    assert book.best_ask == 101.00   # lowest ask wins


def test_mid_price():
    book = fresh_book()
    book.limit_buy("b", 5, price=99.00)
    book.limit_sell("s", 5, price=101.00)

    assert book.mid_price == 100.00


def test_spread():
    book = fresh_book()
    book.limit_buy("b", 5, price=99.50)
    book.limit_sell("s", 5, price=100.50)

    assert abs(book.spread - 1.00) < 1e-9


# ── OHLC ─────────────────────────────────────────────────────────────────────

def test_ohlc_records_trades():
    book = fresh_book()
    book.limit_sell("s", 20, price=100.00)

    book.tick(); book.market_buy("b", 1)
    book.tick(); book.market_buy("b", 1)

    assert len(book.ohlc.price_history) == 2
    assert book.ohlc.last_price == 100.00


def test_candle_closes_after_window():
    book = fresh_book()                 # candle_size=5
    book.limit_sell("s", 100, price=100.00)

    for _ in range(5):
        book.tick()
        book.market_buy("b", 1)
        assert book.ohlc.candles == []      # tick 5 is not over yet, more trades may come
    book.end_tick()

    assert len(book.ohlc.candles) == 1
    c = book.ohlc.candles[0]
    assert c.open  == 100.00
    assert c.close == 100.00
    assert c.high  == 100.00
    assert c.low   == 100.00
    assert c.volume == 5


# ── tick clock ───────────────────────────────────────────────────────────────

def test_tick_advances_clock():
    book = fresh_book()
    assert book.current_tick == 0
    book.tick()
    assert book.current_tick == 1
    book.tick()
    assert book.current_tick == 2


# ── edge cases ────────────────────────────────────────────────────────────────

def test_market_buy_empty_book_returns_no_trades():
    book = fresh_book()
    trades = book.market_buy("buyer", 5)
    assert trades == []


def test_multiple_asks_consumed_in_order():
    book = fresh_book()
    book.limit_sell("s1", 3, price=100.00)
    book.limit_sell("s2", 3, price=101.00)   # worse price — filled second
    trades = book.market_buy("buyer", 6)

    assert len(trades) == 2
    assert trades[0].price == 100.00          # cheapest ask first
    assert trades[1].price == 101.00


def test_bad_orders_are_refused():
    book = fresh_book()
    with pytest.raises(ValueError):
        book.limit_buy("b", 0, price=100.00)
    with pytest.raises(ValueError):
        book.limit_buy("b", 5, price=0)


# ── queue position ────────────────────────────────────────────────────────────

def test_same_price_oldest_order_fills_first():
    book = fresh_book()
    book.limit_sell("first", 3, price=100.00)
    book.limit_sell("second", 3, price=100.00)
    trades = book.market_buy("buyer", 4)

    assert [(t.seller_id, t.quantity) for t in trades] == [("first", 3), ("second", 1)]


# ── cancel and expiry ─────────────────────────────────────────────────────────

def test_cancel_removes_only_that_order():
    book = fresh_book()
    order, _ = book.place_limit("b", Side.BID, 5, 99.00)
    book.limit_buy("b", 7, price=99.00)

    assert book.cancel(order.id) is True
    assert book.cancel(order.id) is False       # already gone
    assert book.depth()["bids"] == [(99.00, 7)]


def test_cancel_all_of_one_actor():
    book = fresh_book()
    book.limit_buy("a", 5, price=99.00)
    book.limit_sell("a", 5, price=101.00)
    book.limit_buy("b", 2, price=98.00)

    assert book.cancel_all("a") == 2
    assert book.orders_of("a") == []
    assert book.depth() == {"bids": [(98.00, 2)], "asks": []}


def test_order_expires_after_its_life():
    book = fresh_book()
    book.tick()
    book.limit_buy("b", 5, price=99.00, life=3)
    book.tick(); book.tick()
    assert book.best_bid == 99.00
    book.tick()
    assert book.best_bid is None


# ── icebergs ──────────────────────────────────────────────────────────────────

def test_iceberg_shows_only_a_slice():
    book = fresh_book()
    book.place_limit("whale", Side.ASK, 100, 100.00, display=10)
    assert book.depth()["asks"] == [(100.00, 10)]


def test_iceberg_refill_goes_to_the_back_of_the_queue():
    book = fresh_book()
    book.place_limit("whale", Side.ASK, 25, 100.00, display=10)
    book.limit_sell("small", 5, price=100.00)
    trades = book.market_buy("buyer", 100)

    assert [(t.seller_id, t.quantity) for t in trades] == [
        ("whale", 10), ("small", 5), ("whale", 10), ("whale", 5)]
    assert book.best_ask is None


# ── no trading with yourself ──────────────────────────────────────────────────

def test_self_trade_cancels_own_resting_order():
    book = fresh_book()
    book.limit_sell("a", 5, price=100.00)
    book.limit_sell("b", 5, price=100.50)
    trades = book.market_buy("a", 5)

    assert [(t.seller_id, t.price) for t in trades] == [("b", 100.50)]
    assert book.orders_of("a") == []


# ── trade log ─────────────────────────────────────────────────────────────────

def test_trades_have_ids_and_the_taker_side():
    book = fresh_book()
    book.limit_sell("s", 5, price=100.00)
    book.limit_buy("b", 5, price=99.00)
    book.market_buy("x", 1)
    book.market_sell("x", 1)

    assert [(t.id, t.taker_side) for t in book.trade_log] == [(1, "buy"), (2, "sell")]
    assert [t.id for t in book.trades_since(1)] == [2]
    assert book.trades_since(2) == []


def test_logs_are_bounded_and_ids_keep_counting():
    book = OrderBook(candle_size=2, max_trades=100, max_prices=50, max_candles=20)
    for _ in range(1000):
        book.tick()
        book.limit_sell("s", 1, price=100.00)
        book.market_buy("b", 1)
        book.end_tick()

    assert len(book.trade_log) <= 125
    assert len(book.ohlc.price_history) <= 63
    assert len(book.ohlc.candles) <= 25
    assert book.trade_count == 1000
    assert [t.id for t in book.trades_since(997)] == [998, 999, 1000]


# ── candles follow the clock ──────────────────────────────────────────────────

def test_quiet_window_gives_a_flat_candle():
    book = fresh_book()
    book.limit_sell("s", 100, price=101.00)
    book.tick(); book.market_buy("b", 1)
    for _ in range(9):
        book.tick()
    book.end_tick()

    assert [c.tick for c in book.ohlc.candles] == [1, 6]
    quiet = book.ohlc.candles[1]
    assert (quiet.open, quiet.high, quiet.low, quiet.close, quiet.volume) == (101, 101, 101, 101, 0)


def test_all_trades_of_the_last_tick_stay_in_the_same_candle():
    book = fresh_book()
    book.limit_sell("s", 100, price=100.00)
    for _ in range(5):
        book.tick()
    book.market_buy("b", 1)
    book.market_buy("b", 2)
    book.end_tick()
    assert book.ohlc.candles[0].volume == 3


def test_current_candle_is_readable():
    book = fresh_book()
    assert book.ohlc.current is None
    book.limit_sell("s", 100, price=100.50)
    book.tick()
    assert (book.ohlc.current.open, book.ohlc.current.volume) == (100.0, 0)
    book.market_buy("b", 2)
    assert (book.ohlc.current.open, book.ohlc.current.volume) == (100.50, 2)


def test_trade_while_paused_belongs_to_the_next_tick():
    book = fresh_book()
    book.limit_sell("s", 100, price=100.00)
    for _ in range(5):
        book.tick()
    book.end_tick()
    trade = book.market_buy("b", 4)[0]

    assert trade.timestamp == 6
    assert book.ohlc.candles[0].volume == 0
    assert (book.ohlc.current.tick, book.ohlc.current.volume) == (6, 4)


# ── far away prices ───────────────────────────────────────────────────────────

def protected_book():
    return OrderBook(initial_price=100.0, candle_size=5, max_distance=0.10)


def test_market_order_stops_at_the_distance_limit():
    book = protected_book()
    for price in (105.0, 110.0, 110.01, 900.0):
        book.limit_sell("s", 10, price=price)
    trades = book.market_buy("b", 40)
    assert [t.price for t in trades] == [105.0, 110.0]  # measured from the price before the order
    assert book.orders_of("b") == []

    book = protected_book()
    for price in (90.0, 89.99, 1.0):
        book.limit_buy("b", 10, price=price)
    assert [t.price for t in book.market_sell("s", 30)] == [90.0]


def test_no_climbing_step_by_step_while_paused():
    book = protected_book()
    for price in (105.0, 110.0, 115.0, 121.0):
        book.limit_sell("s", 10, price=price)
    trades = [t.price for _ in range(4) for t in book.market_buy("b", 10)]
    assert trades == [105.0, 110.0]
    book.tick()                                 # still the same moment: paused trades belong to this tick
    assert book.market_buy("b", 10) == []
    book.end_tick()
    book.tick()
    assert [t.price for t in book.market_buy("b", 20)] == [115.0, 121.0]


def test_limit_orders_cannot_trade_outside_the_range():
    book = protected_book()
    book.limit_sell("s", 10, price=105.0)
    for order in (book.limit_buy, book.limit_sell):
        with pytest.raises(ValueError, match="right now"):
            order("b", 10, price=110.01 if order == book.limit_buy else 89.99)
    assert book.trade_count == 0
    book.limit_buy("b", 5, price=110.0)
    book.limit_buy("b", 10, price=1.0)          # waiting far away on the harmless side is fine
    book.limit_sell("s", 10, price=900.0)
    assert book.trade_count == 1


def test_an_unwanted_cheap_offer_does_not_block_buying():
    """The last trade is at 110, but then somebody offers 91 and nobody takes it before the tick ends."""
    book = protected_book()
    book.tick()
    book.limit_sell("s", 1, price=110.0)
    book.market_buy("b", 1)
    book.limit_sell("s", 10, price=91.0)
    book.end_tick()
    assert book.lowest_price <= 91.0
    assert [t.price for t in book.market_buy("b", 1)] == [91.0]


def test_a_tiny_price_can_still_move():
    book = OrderBook(initial_price=0.01, candle_size=5, max_distance=0.10)
    book.limit_sell("s", 1, price=0.02)
    assert [t.price for t in book.market_buy("b", 1)] == [0.02]


def test_mid_price_ignores_absurd_quotes():
    book = protected_book()
    book.limit_buy("b", 10, price=99.0)
    book.limit_sell("s", 10, price=900.0)
    assert book.mid_price == 100.0
    book.limit_sell("s", 10, price=103.0)
    assert book.mid_price == 101.0
