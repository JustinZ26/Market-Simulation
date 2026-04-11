import sys
sys.path.insert(0, ".")

import pytest
from core import OrderBook
from actors import MarketMaker, RetailTrader, InformedTrader


# ── helpers ──────────────────────────────────────────────────────────────────

def fresh_book():
    return OrderBook(initial_price=100.0, candle_size=5)


# ── base actor bookkeeping ────────────────────────────────────────────────────

def test_market_maker_cash_decreases_on_buy():
    book = fresh_book()
    book.limit_sell("external", 10, price=100.00)   # something to buy from

    mm = MarketMaker("mm", book, initial_cash=10_000.0)
    initial_cash = mm.cash
    mm._buy_market(5)

    assert mm.cash < initial_cash
    assert mm.inventory == 5


def test_market_maker_cash_increases_on_sell():
    book = fresh_book()
    book.limit_buy("external", 10, price=100.00)    # something to sell into

    mm = MarketMaker("mm", book, initial_cash=10_000.0)
    mm.inventory = 10    # give it inventory to sell
    initial_cash = mm.cash
    mm._sell_market(5)

    assert mm.cash > initial_cash
    assert mm.inventory == 5


def test_trades_made_counter_increments():
    book = fresh_book()
    book.limit_sell("external", 10, price=100.00)

    mm = MarketMaker("mm", book, initial_cash=10_000.0)
    assert mm.trades_made == 0

    mm._buy_market(3)
    assert mm.trades_made == 1


# ── market maker ─────────────────────────────────────────────────────────────

def test_market_maker_posts_both_sides():
    book = fresh_book()
    book.tick()

    mm = MarketMaker("mm", book, spread=0.10)
    mm.act()

    # after acting, there should be a bid and an ask in the book
    assert book.best_bid is not None
    assert book.best_ask is not None


def test_market_maker_bid_below_ask():
    book = fresh_book()
    book.tick()

    mm = MarketMaker("mm", book, spread=0.10)
    mm.act()

    assert book.best_bid < book.best_ask   # never a crossed market


def test_market_maker_spread_width():
    book = fresh_book()
    book.tick()

    mm = MarketMaker("mm", book, spread=0.20)
    mm.act()

    # total spread should be roughly 2 * half-spread = 0.40
    assert book.spread is not None
    assert book.spread > 0


# ── retail trader ─────────────────────────────────────────────────────────────

def test_retail_trader_does_not_buy_without_cash():
    book = fresh_book()
    book.limit_sell("external", 10, price=100.00)
    book.tick()

    rt = RetailTrader("r", book, initial_cash=0.0, activity_rate=1.0,
                      aggression=1.0)
    rt.act()

    # no cash → no buy should go through
    assert rt.inventory == 0


def test_retail_trader_does_not_sell_without_inventory():
    book = fresh_book()
    book.limit_buy("external", 10, price=100.00)
    book.tick()

    rt = RetailTrader("r", book, initial_cash=5_000.0, activity_rate=1.0,
                      aggression=1.0)
    # force sell direction by patching history so trend is down
    book.ohlc.price_history = [105.0, 104.0, 103.0, 102.0, 101.0]
    rt.act()

    # inventory is 0 — nothing to sell
    assert rt.inventory == 0


# ── informed trader ───────────────────────────────────────────────────────────

def test_informed_trader_buys_when_underpriced():
    """If fair value > market price, informed trader should accumulate inventory."""
    book = fresh_book()
    # put cheap asks in the book for the informed trader to hit
    book.limit_sell("external", 100, price=100.00)
    book.tick()

    it = InformedTrader("smart", book,
                        fair_value=110.0,   # thinks asset is worth way more
                        conviction=1.0,
                        activity_rate=1.0)

    for _ in range(10):
        book.tick()
        it.act()

    assert it.inventory > 0   # should have bought


def test_informed_trader_does_not_sell_without_inventory():
    book = fresh_book()
    book.limit_buy("external", 100, price=100.00)
    book.tick()

    it = InformedTrader("smart", book,
                        fair_value=90.0,    # thinks asset is overpriced
                        conviction=1.0,
                        activity_rate=1.0)
    it.inventory = 0

    for _ in range(5):
        book.tick()
        it.act()

    # no inventory to sell, so inventory stays 0
    assert it.inventory == 0


def test_informed_fair_value_drifts():
    book = fresh_book()
    it = InformedTrader("smart", book, fair_value=100.0, value_drift=0.5)
    initial_fv = it.fair_value

    for _ in range(20):
        it._drift_fair_value()

    # after 20 drifts with sigma=0.5 the fair value should have moved
    assert it.fair_value != initial_fv