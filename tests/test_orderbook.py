import sys
sys.path.insert(0, ".")

import pytest
from core import OrderBook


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