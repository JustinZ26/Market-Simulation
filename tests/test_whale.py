import random
import sys
sys.path.insert(0, ".")

import pytest
from actors import WhaleTrader
from core import OrderBook
from simulation.engine import SimulationEngine


def whale_market(**options):
    """A small order book, one whale, and the list its events end up in."""
    book = OrderBook(initial_price=100.0, candle_size=5)
    book.limit_buy("a", 1000, price=99.90)
    book.limit_sell("b", 1000, price=100.10)
    events = []
    whale = WhaleTrader("whale", book, emit=lambda *e: events.append(e),
                        rng=random.Random(1), **options)
    book.tick()
    return book, whale, events


def play(book, whale, ticks):
    for _ in range(ticks):
        book.tick()
        whale.act()


# ── one behaviour at a time ───────────────────────────────────────────────────

def test_split_buys_everything_in_small_pieces():
    book, whale, events = whale_market(split_parts=20, split_gap=3)
    whale.start("split", "buy", 500)
    play(book, whale, 200)

    assert whale.inventory == 500 and whale.plans == []
    assert max(t.quantity for t in book.trade_log) < 60
    assert [e[0] for e in events] == ["split", "split"]     # started and finished


def test_iceberg_hides_its_size():
    book, whale, events = whale_market(iceberg_parts=20)
    whale.start("iceberg", "sell", 2000, 100.05)
    assert book.depth()["asks"][0] == (100.05, 100)

    book.market_buy("x", 2000)
    assert whale.inventory == -2000 and whale.plans == []
    assert [e[0] for e in events] == ["iceberg", "iceberg"]


def test_wall_stays_and_is_then_taken_away():
    book, whale, events = whale_market(wall_life=100)
    whale.start("wall", "sell", 5000, 101.00)
    play(book, whale, 50)
    assert (101.00, 5000) in book.depth()["asks"]
    play(book, whale, 100)
    assert (101.00, 5000) not in book.depth()["asks"]
    assert [e[0] for e in events] == ["wall", "cancel"]


def test_eaten_wall_gives_a_breakout_event():
    book, whale, events = whale_market()
    whale.start("wall", "sell", 3000, 101.00)
    book.market_buy("x", 4000)
    assert [e[0] for e in events] == ["wall", "breakout"]
    assert whale.plans == []


def test_spoof_runs_away_when_price_comes_close():
    book, whale, events = whale_market()
    whale.start("spoof", "sell", 5000, 101.00)
    play(book, whale, 5)
    assert (101.00, 5000) in book.depth()["asks"]

    book.market_buy("x", 1000)                  # the asks below the fake wall are gone
    book.limit_buy("a", 10, price=100.95)       # and buyers come close
    play(book, whale, 1)
    assert (101.00, 5000) not in book.depth()["asks"]
    assert [e[0] for e in events] == ["spoof", "cancel"]
    assert whale.inventory == 0


def test_spoof_is_cancelled_when_its_time_ends():
    book, whale, events = whale_market(spoof_life=20)
    whale.start("spoof", "buy", 5000, 99.00)
    play(book, whale, 50)
    assert book.orders_of("whale") == []
    assert events[-1][0] == "cancel"


def test_market_order_takes_what_is_there():
    book, whale, events = whale_market()
    whale.start("market", "buy", 1500)
    assert whale.inventory == 1000              # the book had no more
    assert book.orders_of("whale") == []        # and nothing is left waiting
    assert events[0][0] == "market"


def test_whale_with_enough_shares_stops_buying():
    book, whale, _ = whale_market(every={"split": 1}, max_position=500, order_size=300, split_parts=5)
    whale.start("split", "buy", 600)
    book.limit_sell("c", 100_000, price=100.10)
    highest = 0
    for _ in range(3000):
        play(book, whale, 1)
        highest = max(highest, whale.inventory)
    assert highest < 500 + 2 * 600      # may finish what was started, not go on forever


def test_whale_trades_back_to_zero_after_a_rest():
    book, whale, _ = whale_market(trade_back_rate=0.01, trade_back_min=2, rest_ticks=50)
    whale.start("market", "buy", 500)
    play(book, whale, 40)
    assert whale.inventory == 500       # still resting
    play(book, whale, 300)
    assert whale.inventory == 0


def test_whale_does_not_trade_back_while_it_is_busy():
    book, whale, _ = whale_market(trade_back_rate=0.01, rest_ticks=10, wall_life=1000)
    whale.start("market", "sell", 500)
    whale.start("wall", "sell", 3000, 101.00)
    play(book, whale, 200)
    assert whale.inventory == -500


# ── the buttons (through the engine) ──────────────────────────────────────────

@pytest.fixture
def engine():
    e = SimulationEngine(seed=5, mode="wild")
    e.run(200)
    return e


@pytest.mark.parametrize("kind, side, size, price", [
    ("wall", "up", 1000, 105.0),            # bad side
    ("wall", "sell", 0, 105.0),             # no size
    ("wall", "sell", -5, 105.0),
    ("wall", "sell", 20_001, 105.0),        # too big
    ("wall", "sell", 10.5, 105.0),          # half shares do not exist
    ("wall", "sell", 1000, None),           # price is needed
    ("wall", "sell", 1000, 50.0),           # would trade immediately
    ("spoof", "buy", 1000, 150.0),
    ("iceberg", "buy", 1000, 150.0),
    ("wall", "sell", 1000, float("nan")),
    ("dance", "sell", 1000, 105.0),
])
def test_impossible_whale_commands_are_refused(engine, kind, side, size, price):
    orders = len(engine.book._orders)
    with pytest.raises(ValueError):
        engine.whale_action(kind, side, size, price)
    assert len(engine.book._orders) == orders


@pytest.mark.parametrize("kind", ["wall", "spoof", "market", "iceberg", "split"])
@pytest.mark.parametrize("side", ["buy", "sell"])
def test_every_whale_button_works(engine, kind, side):
    last_id = engine.events_since(0)[-1]["id"] if engine.events_since(0) else 0
    price = round(engine.book.mid_price * (0.97 if side == "buy" else 1.03), 2)
    engine.whale_action(kind, side, 2000, price)
    event = engine.events_since(last_id)[0]
    assert (event["kind"], event["side"]) == (kind, side)
    engine.run(500)


def test_buying_through_your_own_sell_wall_eats_it(engine):
    """The buttons belong to two whales, so this is a real trade and not a cancel."""
    last_id = max((e["id"] for e in engine.events_since(0)), default=0)
    engine.whale_action("wall", "sell", 500, round(engine.book.best_ask + 0.05, 2))
    engine.whale_action("market", "buy", 5000)
    assert "breakout" in [e["kind"] for e in engine.events_since(last_id)]


def test_big_market_buy_moves_the_price_up():
    """Same seed with and without the whale: a jump at once, and a part of it stays."""
    left_over = []
    for seed in range(1, 7):
        quiet, pushed = (SimulationEngine(seed=seed, mode="wild") for _ in range(2))
        quiet.run(500); pushed.run(500)
        pushed.whale_action("market", "buy", 5000)
        assert pushed.book.last_price > quiet.book.last_price * 1.003
        quiet.run(10); pushed.run(10)
        left_over.append(pushed.book.last_price / quiet.book.last_price - 1)
    assert sum(left_over) / len(left_over) > 0.002


def test_sell_wall_holds_the_price_back():
    """Same seed and same good news, with and without a wall. Averaged, one run proves little."""
    def average_price(seed, wall):
        e = SimulationEngine(seed=seed, mode="wild")
        e.run(500)
        if wall:
            e.whale_action("wall", "sell", 15_000, round(e.book.mid_price * 1.003, 2))
        e.trigger_news("good")
        total = 0
        for _ in range(300):
            e.step()
            total += e.book.last_price
        return total / 300

    seeds = range(1, 7)
    free = sum(average_price(s, False) for s in seeds)
    blocked = sum(average_price(s, True) for s in seeds)
    assert blocked < free


# ── the limit of the button whales ────────────────────────────────────────────

def test_whale_limit_counts_running_orders(engine):
    limit, biggest = engine.config.WHALE_BUTTON_MAX_POSITION, engine.config.WHALE_MAX_SIZE
    for _ in range(limit // biggest):
        engine.whale_action("split", "sell", biggest)       # nothing has traded yet
    events = len(engine.events_since(0))
    far_away = round(engine.book.mid_price * 1.05, 2)
    for kind in ("wall", "spoof", "market", "iceberg", "split"):
        with pytest.raises(ValueError, match="selling whale can have at most"):
            engine.whale_action(kind, "sell", 1, far_away)
    assert len(engine.events_since(0)) == events            # a refused click does nothing
    engine.whale_action("split", "buy", biggest)            # the buying whale has its own limit


@pytest.mark.parametrize("side", ["buy", "sell"])
def test_whale_limit_has_room_again_after_trading_back(engine, side):
    engine.config.WHALE_BUTTON_MAX_POSITION = 1000
    engine.whale_action("market", side, 900)
    with pytest.raises(ValueError, match="Choose 100 or less"):
        engine.whale_action("market", side, 500)
    engine.run(engine.config.WHALE_REST_TICKS + 300)        # rest, then trade back 2 shares per tick
    engine.whale_action("market", side, 500)


def test_price_recovers_after_as_much_selling_as_possible():
    """Without the limit, 60 of these orders left the price more than 60% too high."""
    e = SimulationEngine(seed=1, mode="wild")
    e.run(500)
    refused = 0
    for _ in range(60):
        try:
            e.whale_action("split", "sell", e.config.WHALE_MAX_SIZE)
        except ValueError:
            refused += 1
        e.run(12)
    assert refused > 0
    e.run(6000)
    assert abs(e.book.last_price / e.true_value - 1) < 0.05


def test_committed_counts_a_half_done_split_order():
    book, whale, _ = whale_market(split_parts=20, split_gap=3)
    whale.start("split", "buy", 500)
    while whale.inventory < 250:
        play(book, whale, 1)
    assert 0 < whale.plans[0].left < 500
    assert whale.committed("buy") == 500


# ── impossible prices ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("side, factor", [("sell", 0.01), ("sell", 0.97), ("buy", 9.0), ("buy", 1.03)])
def test_no_wall_on_the_wrong_side_of_an_empty_book(engine, side, factor):
    book = engine.book
    for actor in engine.actors:         # nobody is left on the side the wall would trade with
        for order in book.orders_of(actor.actor_id):
            if order.side.name == ("BID" if side == "sell" else "ASK"):
                book.cancel(order.id)
    with pytest.raises(ValueError, match="right now|The price is"):
        engine.whale_action("wall", side, 1000, round(book.last_price * factor, 2))


def test_price_range_holds_under_the_wildest_clicking():
    """Every trade is inside the range, and no waiting order is where it would block the others."""
    e = SimulationEngine(seed=4, mode="wild")
    e.run(200)
    clicks = random.Random(1)
    for _ in range(400):
        low, high, last_id = e.book.lowest_price, e.book.highest_price, e.book.trade_count
        for _ in range(clicks.choice([0, 0, 1, 6])):
            price = round(e.book.last_price * clicks.uniform(0.7, 1.3), 2)
            try:
                e.whale_action(clicks.choice(["wall", "market", "market", "iceberg"]),
                               clicks.choice(["buy", "sell"]), 20_000, price)
            except ValueError:
                pass
        e.step()
        assert all(low <= t.price <= high for t in e.book.trades_since(last_id))
        assert e.book.best_ask is None or e.book.best_ask >= e.book.lowest_price
        assert e.book.best_bid is None or e.book.best_bid <= e.book.highest_price


@pytest.mark.parametrize("decoy", [0.01, 0.92])
@pytest.mark.parametrize("side", ["buy", "sell"])
def test_a_decoy_order_does_not_allow_a_wrong_side_wall(engine, side, decoy):
    """Empty one side, leave one tiny order far from the price, then try a wall just next to it."""
    book = engine.book
    empty = "ASK" if side == "buy" else "BID"
    for actor in engine.actors:
        for order in book.orders_of(actor.actor_id):
            if order.side.name == empty:
                book.cancel(order.id)
    last = book.last_price
    if side == "sell":
        engine.player_order("buy", "limit", 1, round(last * decoy, 2))
        wall = round(last * 0.93, 2)
    else:
        engine.player_order("sell", "limit", 1, round(last * (2 - decoy), 2))
        wall = round(last * 1.07, 2)
    with pytest.raises(ValueError, match="The price is"):
        engine.whale_action("wall", side, 20_000, wall)
