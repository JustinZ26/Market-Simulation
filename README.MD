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
│   ├── __init__.py
│   ├── engine.py           # The main loop — ticks, spawns actor actions
│   └── config.py           # All your tunable numbers in one place
│
├── analysis/
│   ├── __init__.py
│   └── visualizer.py       # Charts, OHLC plots (matplotlib later)
│
├── tests/
│   ├── test_orderbook.py
│   └── test_actors.py
│
├── main.py                 # Entry point — just runs the simulation
└── README.md


- base_actor.py — the contract
Every actor inherits from this. The most important thing it does is wrap the 4 orderbook methods (_buy_market, _sell_limit, etc.) so that cash and inventory update automatically every time a trade happens. Subclasses never have to think about bookkeeping.

- market_maker.py — stability
The interesting bit here is inventory skew — if the market maker has accumulated too many shares (kept buying but not selling), it quietly shifts both quotes downward to attract sellers. This is a real technique. Without it, market makers would slowly bleed to death on one-sided markets.

- retail_trader.py — noise
Three layers of realism: momentum bias (FOMO/panic), random spontaneous trading, and a mix of market vs limit orders controlled by the aggression parameter. High aggression = impatient, uses market orders. Low aggression = patient, posts limits.

- informed_trader.py — trend
Has a private fair_value that drifts over time (new information arriving). Sizes orders proportionally to the gap between market price and fair value — bigger gap = more conviction = bigger order. Uses only limit orders to stay quiet. This is what will drive the price trend in the full simulation.