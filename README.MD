# trading_sim — Market Simulation Project

A Python trading market simulator with a real orderbook matching engine, three types of market actors, and a full analysis dashboard. Built from scratch as a learning project.

Next goal: a live, TradingView-style view of the market and its order book. See the [project plan](docs/PLAN.md) for the roadmap and known problems.

---

## Project Structure

```
trading_sim/
│
├── core/
│   ├── __init__.py
│   ├── orderbook.py        # OrderBook class, OHLC tracker
│   └── order.py            # Order dataclass (price, qty, side, type, actor_id)
│
├── actors/
│   ├── __init__.py
│   ├── base_actor.py       # Abstract base class all actors inherit from
│   ├── market_maker.py
│   ├── retail_trader.py
│   └── informed_trader.py
│
├── simulation/
│   ├── engine.py           # The main loop — ticks, spawns actor actions
│   └── config.py           # All your tunable numbers in one place
│
├── analysis/
│   └── visualizer.py       # Charts, OHLC plots (matplotlib)
│
├── tests/
│   ├── test_orderbook.py
│   └── test_actors.py
│
├── docs/
│   └── PLAN.md             # Roadmap, known problems, decisions
│
├── main.py                 # Entry point — just runs the simulation
├── requirements.txt        # What you need to run it
├── requirements-dev.txt    # The above, plus pytest for the tests
├── CLAUDE.md               # Instructions for Claude Code
├── LICENSE                 # MIT
└── README.MD
```

---

## ⚠️ Important — How to Run Correctly

**Always run from the `trading_sim/` root folder, and always run `main.py` — never run any other file directly.**

```bash
# Step 1 — navigate to the project root (wherever you saved it)
cd path/to/trading_sim

# Step 2 — install what it needs (only the first time)
python -m pip install -r requirements.txt

# Step 3 — run the entry point
python main.py
```

**Why you can't run other files directly:** files like `market_maker.py` import from `actors.base_actor`, which assumes Python's working directory is the project root. If you run `market_maker.py` directly, Python looks for `actors/` starting from inside `actors/` itself, finds nothing, and crashes with `ModuleNotFoundError: No module named 'actors'`. Only `main.py` is the entry point — everything else is a building block.

**In VS Code:** right-click `main.py` in the file explorer → "Run Python File in Terminal". Do not use the run button while any other file is open.

```bash
# Run all tests (also from the trading_sim root folder)
python -m pip install -r requirements-dev.txt   # only the first time
python -m pytest tests/ -v
```

After the simulation finishes, `main.py` automatically opens the dashboard chart in a window and saves it as `chart.png` in the same folder.

---

## Architecture — How It All Connects

The project follows three core principles:

**OOP (Object-Oriented Programming)** — everything is a class with one clear job. The `OrderBook` doesn't know about actors. Actors don't know about each other. They only interact through the orderbook. This is called loose coupling.

**Dataclasses for plain data** — `Order` and `Trade` use `@dataclass` so there's no boilerplate and they self-document.

**Config-driven** — all tunable numbers live in `config.py`. You never dig into actor code just to tune the simulation.

**Single Responsibility Principle** — each file has one job only. `orderbook.py` matches orders and stores OHLC. `engine.py` runs the tick loop. `market_maker.py` handles market maker logic. Nothing else.

---

## Core Layer (`core/`)

### `order.py`

Defines the two fundamental data types:

- **`Order`** — a request to buy or sell. Fields: `actor_id`, `side` (BID/ASK), `order_type` (MARKET/LIMIT), `quantity`, `price`, `timestamp`.
- **`Trade`** — a completed match between a buyer and seller. Fields: `buyer_id`, `seller_id`, `price`, `quantity`, `timestamp`.
- **`Side`** — enum: `BID` (want to buy) or `ASK` (want to sell).
- **`OrderType`** — enum: `MARKET` (execute immediately at best price) or `LIMIT` (only execute at a specific price or better).

Using `Enum` for Side and OrderType means Python will catch typos immediately — you can never accidentally pass the string `"Bid"` instead of `Side.BID`.

### `orderbook.py`

The core matching engine. Two internal data structures:

- **Bids** stored as a max-heap (highest price gets matched first). Since Python's `heapq` is a min-heap, bid prices are negated to simulate a max-heap.
- **Asks** stored as a min-heap (lowest price gets matched first — natural behaviour).

Each heap entry is `(price, seq, order)` where `seq` is a monotonically increasing counter. This breaks ties when two orders have the same price — without it, Python would try to compare `Order` objects and crash.

**The four public order methods actors call:**

| Method | What it does |
|---|---|
| `market_buy(actor_id, qty)` | Buy immediately at the best available ask price(s) |
| `market_sell(actor_id, qty)` | Sell immediately at the best available bid price(s) |
| `limit_buy(actor_id, qty, price)` | Buy at this price or better — rests in book if no match |
| `limit_sell(actor_id, qty, price)` | Sell at this price or better — rests in book if no match |

**Key properties:**

| Property | What it returns |
|---|---|
| `best_bid` | Highest price any buyer is willing to pay |
| `best_ask` | Lowest price any seller is willing to accept |
| `mid_price` | Average of best bid and ask. Falls back to last trade price |
| `spread` | Distance between best ask and best bid |

**`OHLCTracker`** — lives inside the orderbook, called automatically every time a trade executes. Builds candles of a configurable size (e.g. every 10 ticks = one candle). Each `Candle` has open, high, low, close, volume, and the tick it started on.

**`book.snapshot()`** — prints a human-readable view of current book state for debugging.

---

## Actors Layer (`actors/`)

The three actor types create the emergent market behaviour. Their conflicting goals — market makers want stability, retail creates noise, informed traders create trend — produce realistic price action.

### `base_actor.py` — the contract

Every actor inherits from `BaseActor`. It has two jobs:

**1. Active fill tracking** — wraps the four orderbook methods (`_buy_market`, `_sell_market`, `_buy_limit`, `_sell_limit`) so cash and inventory update automatically when an actor places an order. Guards prevent impossible actions: `_buy_*` blocks if `cash <= 0`, `_sell_*` blocks if `inventory <= 0` (except market makers, see below).

**2. Passive fill tracking** — when actor A's resting limit order gets hit by actor B, that's a passive fill for actor A. The engine calls `sync_passive_fills()` on every actor at the end of each tick, which scans new trades in the log and updates cash/inventory for any actor that appeared as the passive side. Without this, market makers would show 0 trades even though their quotes are being hit constantly.

`_allow_short = True` can be set by subclasses (market makers use this) to allow posting ask quotes even when inventory is zero or negative. This is correct behaviour — market makers legitimately go short when they've sold more than they've bought.

Each actor tracks:
- `cash` — money available
- `inventory` — shares held (can go negative for market makers = short position)
- `trades_made` — lifetime fill counter (counts both active and passive fills)

### `market_maker.py` — stability

Posts both a bid and an ask around the mid-price every tick, earning the spread on every round trip. Provides the liquidity that makes the market function.

Key technique: **inventory skew**. If the market maker has accumulated too many shares (kept buying but not selling), it quietly shifts both quotes downward to attract sellers. Formula: `skew = (inventory / max_inventory) * spread`. This is a real technique used by actual market makers. Without it, market makers would slowly bleed to death on one-sided markets.

Parameters you can tune in `config.py`:

| Parameter | Default | Effect |
|---|---|---|
| `MM_SPREAD` | `0.10` | Half-spread posted on each side |
| `MM_ORDER_SIZE` | `10` | Shares per quote |
| `MM_MAX_INVENTORY` | `50` | Inventory level at which skew kicks in |

### `retail_trader.py` — noise

Doesn't act every tick (`activity_rate` controls this). When it does act, three layers of behaviour:

1. **Momentum bias** — looks at recent price history. If price has been going up, 65% chance to buy (FOMO). If going down, 65% chance to sell (panic). Pure coin flip if no clear trend.
2. **Random spontaneous trading** — sometimes just buys or sells regardless of trend.
3. **Aggression** — controls the mix of market vs limit orders. `aggression=1.0` = always impatient market orders. `aggression=0.0` = always patient limit orders resting near mid.

Parameters:

| Parameter | Default | Effect |
|---|---|---|
| `RETAIL_ACTIVITY_RATE` | `0.35` | Probability of acting each tick |
| `RETAIL_AGGRESSION` | `0.5` | 0 = all limits, 1 = all market orders |
| `RETAIL_MOMENTUM_WINDOW` | `5` | How many past prices to check for trend |

### `informed_trader.py` — trend

Has a private `fair_value` — its belief about what the asset is truly worth. This is what creates **trend** in the simulation. Without informed traders, price just random walks forever.

Behaviour: if market price is below fair value (underpriced), quietly buy with limit orders. If above (overpriced), quietly sell. Uses only limit orders to avoid revealing its hand.

Order sizing is proportional to the gap — bigger gap = more conviction = bigger order. `scale = min(abs(gap) / mid * 20, 1.0)`.

`fair_value` drifts slightly every tick (`_drift_fair_value`) using a random walk with a tiny upward bias — simulating new information arriving over time. This is what creates slow, realistic price drift.

Parameters:

| Parameter | Default | Effect |
|---|---|---|
| `INFORMED_FAIR_VALUES` | `[102, 98, 103.5, 97]` | Starting fair value per trader — mix of bulls and bears |
| `INFORMED_CONVICTION` | `0.4` | Scales order size aggressiveness |
| `INFORMED_VALUE_DRIFT` | `0.05` | How much fair_value shifts per tick (sigma of random walk) |
| `INFORMED_MAX_INVENTORY` | `200` | Hard cap on shares held — prevents runaway accumulation |

---

## Simulation Layer (`simulation/`)

### `config.py`

**The only file you need to touch to run experiments.** All numbers are here — actor counts, initial cash, spread sizes, tick count, random seed. Changing `INFORMED_FAIR_VALUES` to all-high numbers (e.g. `[115, 112, 110, 108]`) will produce a strong upward trend. Setting `RANDOM_SEED = None` gives a different market every run.

### `engine.py`

Three key decisions in the main loop:

1. **Shuffles actor order every tick** — if market makers always went first, they'd always get the best fills. Random shuffle means no actor has a structural advantage from turn order, which is critical for fair simulation.
2. **Separates `run()` from results** — after the sim finishes you can still call `engine.price_history()`, `engine.candles()`, `engine.actor_summary()`. The engine doesn't throw its data away.
3. **Verbose mode** — pass `verbose=True` to `run()` to print price and trade count every 50 ticks.

Results methods:

| Method | Returns |
|---|---|
| `engine.price_history()` | List of every trade price |
| `engine.candles()` | List of completed OHLC candles |
| `engine.trade_log()` | List of every Trade object |
| `engine.actor_summary()` | List of dicts with each actor's final cash, inventory, trade count |

---

## Analysis Layer (`analysis/`)

### `visualizer.py`

`plot_dashboard(book, actors, save_path=None, show=True)` — generates a 4-panel dark-themed dashboard:

| Panel | What it shows |
|---|---|
| OHLC candlestick | Teal = bullish candle, red = bearish. Dashed yellow line = close price trail |
| Volume per candle | Same teal/red colouring — lets you check if big moves had volume behind them |
| Cumulative trades | How activity accelerated or slowed over time |
| Actor inventory | Final share holdings by actor. Yellow = market makers, pink = informed, blue = retail |

---

## Tests (`tests/`)

**Run with:** `python -m pytest tests/ -v`

Tests are not optional. When you change matching logic in `orderbook.py`, tests tell you immediately what broke instead of making you discover it from a weird chart.

**24 tests across two files:**

`test_orderbook.py` covers: market buy hits ask, market sell hits bid, limit order rests when no match, limit order crosses immediately, partial fill leaves remainder, best bid/ask priority, mid price, spread, OHLC recording, candle closing after window, tick clock, empty book edge case, multiple asks consumed in price order.

`test_actors.py` covers: cash decreases on buy, cash increases on sell, trade counter increments, market maker posts both sides, market maker never crosses market, retail trader can't buy without cash, retail trader can't sell without inventory, informed trader buys when underpriced, informed trader doesn't sell without inventory, fair value drifts over time.

---

## Key Design Decisions & Gotchas

**Passive fills and `sync_passive_fills()`** — a tricky problem: when a retail trader's market buy hits a market maker's resting ask, the trade is logged in the orderbook. But who updates the market maker's cash and inventory? The market maker didn't call any order method — it just had a quote sitting there. The solution is `sync_passive_fills()`, called by the engine after all actors act each tick. It scans new trades and finds any where this actor was the seller or buyer on the passive (resting) side, then updates accordingly. Without this, market makers would earn 0 from their quotes.

**Heap tie-breaking** — when two orders have the same price AND timestamp, Python's `heapq` tries to compare the `Order` objects and crashes with `TypeError: '<' not supported`. Fixed with a `_seq` counter on the orderbook — a monotonically increasing integer that guarantees uniqueness.

**Why actors don't call the orderbook directly** — `BaseActor` wraps all four order methods. If actors called `book.market_buy()` directly, their cash and inventory would never update. The wrappers intercept every trade and handle bookkeeping automatically.

**Why bids are negated** — Python's `heapq` is a min-heap (smallest item first). For bids we want the highest price first. Storing `-price` makes the highest bid become the "smallest" number, so it naturally surfaces to the top.

**Informed traders use only limit orders** — by design. A large market order would immediately move the price and reveal that a big informed player is active. Real smart money is patient and quiet.

**Market makers can go slightly negative inventory** — this is intentional. A market maker that has sold more than it bought has a short position (`inventory < 0`). The inventory skew will then push quotes upward to attract buyers and close the short.

---

## Experiment Ideas

Change these values in `config.py` and observe what happens:

- Set `INFORMED_FAIR_VALUES = [115, 112, 110, 108]` → strong upward price trend
- Set `INFORMED_FAIR_VALUES = [85, 88, 90, 92]` → strong downward price trend
- Set `RETAIL_AGGRESSION = 1.0` → retail always uses market orders, more volatile price
- Set `NUM_MARKET_MAKERS = 0` → no liquidity, watch the spread explode
- Set `RANDOM_SEED = None` → different market every run
- Set `SIM_TICKS = 20_000` → longer run, trends have more time to develop

---

## License

[MIT](LICENSE)
