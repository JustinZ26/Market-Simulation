import sys
from types import SimpleNamespace
sys.path.insert(0, ".")

import pytest
import simulation.config as cfg
from core import Side
from simulation.engine import SimulationEngine


@pytest.fixture(scope="module")
def played():
    """One wild market with a bit of everything, shared by the read-only tests."""
    engine = SimulationEngine(seed=11, mode="wild")
    engine.run(1000)
    mid = engine.book.mid_price
    engine.whale_action("wall", "sell", 5000, round(mid * 1.004, 2))
    engine.whale_action("iceberg", "buy", 3000, round(mid * 0.999, 2))
    engine.whale_action("split", "buy", 2000)
    engine.whale_action("market", "sell", 4000)
    engine.player_order("buy", "market", 50)
    engine.run(4000)
    return engine


# ── money and shares ──────────────────────────────────────────────────────────

def test_no_shares_or_cash_appear_or_vanish(played):
    fresh = SimulationEngine(seed=11, mode="wild")
    assert sum(a.inventory for a in played.actors) == sum(a.inventory for a in fresh.actors)
    assert sum(a.cash for a in played.actors) == pytest.approx(sum(a.cash for a in fresh.actors), abs=0.01)


def test_everybody_together_earns_what_the_shares_gained(played):
    shares = sum(a.inventory for a in played.actors)
    gained = shares * (played.book.last_price - cfg.INITIAL_PRICE)
    assert sum(g["pnl"] for g in played.group_stats()) == pytest.approx(gained, abs=0.1)


def test_only_allowed_groups_go_short(played):
    engine = SimulationEngine(seed=2, mode="wild")
    lowest = 0
    for _ in range(5000):
        engine.step()
        for actor in engine.actors:
            if actor.group == "retail":
                assert actor.inventory >= 0 and actor.cash >= 0
            elif actor.group == "informed":
                lowest = min(lowest, actor.inventory)
    assert lowest < 0       # informed traders did use shorting


def test_nobody_trades_with_himself(played):
    assert all(t.buyer_id != t.seller_id for t in played.trade_log())


# ── time and candles ──────────────────────────────────────────────────────────

def test_one_candle_per_window():
    engine = SimulationEngine(seed=1)
    engine.run(5000)
    candles = engine.candles()
    assert engine.tick == 5000
    assert len(candles) == 5000 // cfg.CANDLE_SIZE
    assert [c.tick for c in candles] == list(range(1, 5001, cfg.CANDLE_SIZE))
    assert all(c.low <= min(c.open, c.close) and c.high >= max(c.open, c.close) for c in candles)


def test_candle_volume_matches_the_trades():
    engine = SimulationEngine(seed=1)
    engine.run(500)
    size = cfg.CANDLE_SIZE
    for i, candle in enumerate(engine.candles()):
        inside = [t for t in engine.trade_log() if i * size < t.timestamp <= (i + 1) * size]
        assert candle.volume == sum(t.quantity for t in inside)


# ── settings and repeatability ────────────────────────────────────────────────

def closes(engine):
    return [c.close for c in engine.candles()]


def test_same_seed_same_market():
    a, b = SimulationEngine(seed=7), SimulationEngine(seed=7)
    for _ in range(1000):       # taking turns shows that they do not disturb each other
        a.step(); b.step()
    assert closes(a) == closes(b)
    assert [e["text"] for e in a.events_since(0)] == [e["text"] for e in b.events_since(0)]

    c = SimulationEngine(seed=8)
    c.run(1000)
    assert closes(a) != closes(c)


def test_seed_comes_from_config_or_is_random():
    assert SimulationEngine(config=SimpleNamespace(RANDOM_SEED=42)).seed == 42
    engine = SimulationEngine(config=SimpleNamespace(RANDOM_SEED=None))
    assert isinstance(engine.seed, int)


def test_modes_do_not_change_the_config_module():
    before = {k: v for k, v in vars(cfg).items() if k.isupper()}
    calm, wild = SimulationEngine(mode="calm"), SimulationEngine(mode="wild")
    assert (calm.mode, wild.mode) == ("calm", "wild")
    assert calm.config.VALUE_VOLATILITY < wild.config.VALUE_VOLATILITY
    assert {k: v for k, v in vars(cfg).items() if k.isupper()} == before
    assert SimulationEngine().mode == cfg.MARKET_MODE
    with pytest.raises(ValueError):
        SimulationEngine(mode="sleepy")


def test_wild_moves_more_than_calm():
    def spread_of_returns(mode):
        moves = []
        for seed in (1, 2, 3):
            engine = SimulationEngine(seed=seed, mode=mode)
            engine.run(5000)
            prices = closes(engine)
            moves += [(b / a - 1) ** 2 for a, b in zip(prices, prices[1:])]
        return (sum(moves) / len(moves)) ** 0.5

    assert spread_of_returns("wild") > 2 * spread_of_returns("calm")


# ── commands and events ───────────────────────────────────────────────────────

def test_news_moves_the_value_and_then_the_price():
    for direction, sign in (("good", 1), ("bad", -1)):
        moves = []
        for seed in range(1, 7):        # averaged, because other things happen as well
            engine = SimulationEngine(seed=seed, mode="wild")
            engine.run(300)
            price, value = engine.book.mid_price, engine.true_value
            engine.trigger_news(direction)
            assert (engine.true_value - value) * sign > 0
            assert engine.events_since(0)[-1]["kind"] == "news"
            engine.run(100)
            moves.append((engine.book.mid_price / price - 1) * sign)
        assert sum(moves) / len(moves) > 0.007      # about half a news jump or more
    with pytest.raises(ValueError):
        engine.trigger_news("boring")


def test_wall_reaction_switch():
    engine = SimulationEngine(seed=4)
    assert engine.wall_reaction is True
    engine.set_wall_reaction(False)
    assert engine.wall_reaction is False


def test_wall_reaction_puts_orders_in_front_of_the_wall():
    def retail_shares_in_front(enabled):
        engine = SimulationEngine(seed=6, mode="wild")
        engine.run(500)
        engine.set_wall_reaction(enabled)
        price = round(engine.book.mid_price * 1.008, 2)
        engine.whale_action("wall", "sell", 10_000, price)
        most = 0
        for _ in range(200):
            engine.step()
            orders = engine.book.level_orders(Side.ASK, round(price - 0.01, 2))
            most = max(most, sum(o.quantity for o in orders if o.actor_id.startswith("retail")))
        return most

    assert retail_shares_in_front(True) > 3 * retail_shares_in_front(False)


def test_events_have_the_agreed_shape(played):
    events = played.events_since(0)
    assert [e["id"] for e in events] == list(range(1, len(events) + 1))
    kinds = {"wall", "spoof", "cancel", "market", "iceberg", "split", "news", "breakout", "player"}
    for e in events:
        assert set(e) == {"id", "tick", "kind", "side", "price", "size", "text"}
        assert e["kind"] in kinds and e["text"]
    assert played.events_since(events[-1]["id"]) == []
    assert played.events_since(events[-3]["id"]) == events[-2:]


def test_group_stats(played):
    stats = {g["group"]: g for g in played.group_stats()}
    assert list(stats) == ["maker", "retail", "trend", "informed", "whale", "player"]
    assert stats["player"]["position"] == 50
    window = cfg.GROUP_VOLUME_WINDOW
    recent = [t for t in played.trade_log() if t.timestamp > played.tick - window]
    assert sum(g["bought"] for g in stats.values()) == sum(t.quantity for t in recent)
    assert sum(g["sold"] for g in stats.values()) == sum(t.quantity for t in recent)


# ── long running ──────────────────────────────────────────────────────────────

def test_memory_stays_bounded():
    config = SimpleNamespace(MAX_TRADES=500, MAX_PRICES=500, MAX_CANDLES=50, MAX_EVENTS=10)
    engine = SimulationEngine(config=config, seed=9, mode="wild")
    most_orders = 0
    for _ in range(10_000):
        engine.step()
        most_orders = max(most_orders, len(engine.book._orders))
    assert most_orders < 1000       # the old market had 28,000 after 5,000 ticks
    assert len(engine.trade_log()) <= 625
    assert len(engine.price_history()) <= 625
    assert len(engine.candles()) <= 63
    assert len(engine._events) <= 13


@pytest.mark.parametrize("side", ["buy", "sell"])
def test_market_survives_a_crazy_whale(side):
    engine = SimulationEngine(seed=1, mode="wild")
    engine.config.WHALE_BUTTON_MAX_POSITION = 10**9     # no limit: the engine must cope with anything
    engine.run(10)
    for _ in range(30):
        engine.whale_action("market", side, cfg.WHALE_MAX_SIZE)
        engine.run(20)
        assert engine.book.last_price > 0
    trades = engine.book.trade_count
    engine.run(500)
    assert engine.book.trade_count > trades     # still alive
    assert engine.book.spread < engine.book.last_price * 0.02


@pytest.mark.parametrize("mode, seed", [("calm", 5), ("wild", 3), ("wild", 7)])
@pytest.mark.parametrize("side", ["buy", "sell"])
@pytest.mark.parametrize("clicks, size", [(8, 20_000), (40, 2_000)])
def test_price_comes_back_after_many_whale_orders(mode, seed, side, clicks, size):
    engine = SimulationEngine(seed=seed, mode=mode)
    engine.run(600)
    for _ in range(clicks):
        engine.whale_action("market", side, size)
        engine.run(15)
    pushed = engine.book.last_price / engine.true_value - 1
    assert (pushed if side == "buy" else -pushed) > 0.03     # whales still move the market

    engine.run(9000)
    assert engine.book.last_price == pytest.approx(engine.true_value, rel=0.03)
    assert engine._button_whales[side].inventory == 0
