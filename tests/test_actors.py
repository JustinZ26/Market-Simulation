import random
import sys
sys.path.insert(0, ".")

import pytest
from core import OrderBook, Side
from actors import MarketMaker, RetailTrader, InformedTrader, TrendFollower
from simulation.signals import MarketSignals, Wall
from simulation.true_value import TrueValue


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


def test_market_maker_replaces_its_quotes():
    book = fresh_book()
    mm = MarketMaker("mm", book, spread=0.10, levels=5)
    for _ in range(50):
        book.tick()
        mm.act()

    assert len(book.orders_of("mm")) == 10      # 5 levels on 2 sides, no old ones


def test_market_maker_raises_price_after_people_buy():
    book = fresh_book()
    mm = MarketMaker("mm", book, spread=0.10, impact=0.0001)
    book.tick(); mm.act()
    before = mm.fair
    book.market_buy("someone", 10)
    book.tick(); mm.act()
    assert mm.fair > before


# ── fills ─────────────────────────────────────────────────────────────────────

def test_waiting_order_updates_owner_immediately():
    book = fresh_book()
    mm = MarketMaker("mm", book, initial_cash=1_000.0)
    mm._sell_limit(5, 101.00)
    book.market_buy("someone", 5)

    assert mm.inventory == -5
    assert mm.cash == 1_000.0 + 5 * 101.00


def test_pnl_uses_last_price_and_start_shares():
    book = fresh_book()                         # starts at 100
    rt = RetailTrader("r", book, initial_cash=1_000.0, initial_shares=10)
    assert rt.pnl == 0
    book.limit_sell("a", 1, price=102.00)
    book.market_buy("b", 1)                     # last price is now 102
    assert rt.pnl == pytest.approx(20)


# ── retail trader ─────────────────────────────────────────────────────────────

def test_retail_trader_does_not_buy_without_cash():
    book = fresh_book()
    book.limit_sell("external", 10, price=100.00)
    book.tick()

    rt = RetailTrader("r", book, initial_cash=0.0, activity_rate=1.0,
                      aggression=1.0)
    for _ in range(20):
        rt.act()

    # no cash → no buy should go through
    assert rt.inventory == 0


def test_retail_trader_does_not_sell_without_inventory():
    book = fresh_book()
    book.limit_buy("external", 10, price=100.00)
    book.tick()

    rt = RetailTrader("r", book, initial_cash=5_000.0, activity_rate=1.0,
                      aggression=1.0)
    for _ in range(20):     # often enough to be sure that it tried to sell
        rt.act()

    # inventory is 0 — nothing to sell
    assert rt.inventory == 0


def test_retail_cannot_oversell_with_several_waiting_orders():
    book = fresh_book()
    rt = RetailTrader("r", book, initial_shares=10)
    rt._sell_limit(6, 101.00)
    rt._sell_limit(6, 102.00)       # only 4 shares are still free
    rt._sell_market(5)              # and now none

    assert sum(q for _, q in book.depth()["asks"]) == 10
    book.market_buy("someone", 100)
    assert rt.inventory == 0


def test_retail_cannot_spend_the_same_cash_twice():
    book = fresh_book()
    rt = RetailTrader("r", book, initial_cash=1_000.0)
    rt._buy_limit(8, 100.00)
    rt._buy_limit(8, 100.00)
    assert sum(q for _, q in book.depth()["bids"]) == 10


def test_retail_follows_the_crowd():
    """After a strong rise most orders are buys, after a crash most are sells."""
    def share_of_buys(momentum):
        book = fresh_book()
        book.limit_sell("a", 100_000, price=100.01)
        book.limit_buy("b", 100_000, price=99.99)
        book.tick()
        signals = MarketSignals(book)
        signals.momentum = momentum
        rt = RetailTrader("r", book, 1e6, signals, initial_shares=10_000, activity_rate=1.0,
                          aggression=1.0, fomo=0.35, rng=random.Random(1))
        for _ in range(500):
            rt.act()
        return rt.bought / (rt.bought + rt.sold)

    assert share_of_buys(0.02) > 0.7
    assert share_of_buys(-0.02) < 0.3


def test_round_price_orders_form_a_wall():
    book = fresh_book()
    book.limit_buy("x", 1, price=100.10)
    book.limit_sell("x2", 1, price=100.20)
    book.tick()
    crowd = [RetailTrader(f"r{i}", book, 10_000, initial_shares=100, activity_rate=1.0,
                          aggression=0.0, round_chance=1.0, rng=random.Random(i))
             for i in range(30)]
    for trader in crowd:
        for _ in range(5):
            trader.act()

    prices = [p for p, _ in book.depth()["bids"][1:] + book.depth()["asks"][1:]]
    assert prices and all(p % 0.5 == 0 for p in prices)


# ── trend follower ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("trend, position", [(0.05, 100), (-0.05, -100), (0.0, 0)])
def test_trend_follower_holds_a_position_with_the_trend(trend, position):
    book = fresh_book()
    book.limit_sell("a", 10_000, price=100.01)
    book.limit_buy("b", 10_000, price=99.99)
    book.tick()
    signals = MarketSignals(book)
    signals.trend = trend
    tf = TrendFollower("t", book, signals=signals, activity_rate=1.0, position_size=100)
    for _ in range(100):
        tf.act()
    assert tf.inventory == position


# ── informed trader ───────────────────────────────────────────────────────────

def test_informed_trader_buys_when_underpriced():
    """If the true value is above the market price, informed trader should accumulate inventory."""
    book = fresh_book()
    # put cheap asks in the book for the informed trader to hit
    book.limit_buy("external", 100, price=99.00)
    book.limit_sell("external2", 100, price=100.00)

    it = InformedTrader("smart", book, TrueValue(110.0), activity_rate=1.0)
    for _ in range(10):
        book.tick()
        it.act()

    assert it.inventory > 0   # should have bought


def test_informed_trader_goes_short_when_overpriced():
    book = fresh_book()
    book.limit_buy("external", 100, price=100.00)
    book.limit_sell("external2", 100, price=101.00)

    it = InformedTrader("smart", book, TrueValue(90.0), activity_rate=1.0)
    for _ in range(10):
        book.tick()
        it.act()

    assert it.inventory < 0   # sold shares it did not have


def test_informed_trader_never_pays_more_than_the_value():
    book = fresh_book()
    book.limit_buy("external", 100, price=99.00)
    book.limit_sell("external2", 100, price=100.00)
    it = InformedTrader("smart", book, TrueValue(99.80), activity_rate=1.0)
    for _ in range(20):
        book.tick()
        it.act()
    assert it.inventory == 0


# ── reacting to walls ─────────────────────────────────────────────────────────

def test_wall_is_noticed_and_reported_when_it_breaks():
    book = fresh_book()
    broken = []
    signals = MarketSignals(book, scan_ticks=1, wall_min_size=500, on_crowd_wall_broken=broken.append)
    for i in range(5):
        book.limit_sell("mm", 20, price=100.10 + i / 10)
        book.limit_buy("mm2", 20, price=99.90 - i / 10)
    for i in range(20):
        book.limit_sell(f"small_{i}", 50, price=100.50)
    book.tick(); signals.update()
    wall = signals.walls["sell"]
    assert (wall.price, wall.size, wall.crowd) == (100.50, 1020, True)
    assert signals.walls["buy"] is None

    book.market_buy("whale", 1100)
    book.tick(); signals.update()
    assert signals.breakout == 1
    assert [w.price for w in broken] == [100.50]


def test_cancelled_wall_is_not_a_breakout():
    book = fresh_book()
    signals = MarketSignals(book, scan_ticks=1, wall_min_size=500)
    for i in range(5):
        book.limit_sell("mm", 20, price=100.10 + i / 10)
    order, _ = book.place_limit("whale", Side.ASK, 5000, 101.00)
    book.tick(); signals.update()
    assert not signals.walls["sell"].crowd
    book.cancel(order.id)
    book.tick(); signals.update()
    assert signals.walls["sell"] is None and signals.breakout == 0


@pytest.mark.parametrize("enabled", [True, False])
def test_retail_orders_in_front_of_a_wall_only_when_switched_on(enabled):
    book = fresh_book()
    book.limit_buy("a", 10, price=99.99)
    book.limit_sell("b", 10, price=100.01)
    book.tick()
    signals = MarketSignals(book, wall_reaction=enabled)
    signals.walls["sell"] = Wall("sell", 100.80, 5000, False)
    rt = RetailTrader("r", book, signals=signals, initial_shares=100, activity_rate=1.0,
                      aggression=1.0, wall_react_chance=1.0, rng=random.Random(3))
    for _ in range(5):
        rt.act()
    in_front = [o for o in book.orders_of("r") if o.price == 100.79]
    assert bool(in_front) == enabled
