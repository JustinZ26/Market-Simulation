# CLAUDE.md

Guidance for Claude when working in this repo.

## What this project is

A market simulator where different kinds of traders (actors) trade through a real order book, and the price comes only from their trades.

Goals, in priority order:

1. Show how the order book and liquidity walls form, and how they affect the price.
2. Learn how individual traders, especially whales, can move the whole market.
3. Later: a simple paper-trading game against the bots.

The market should behave like a real one. This is mostly a fun project, but make sure the user understands how it works and can explain it in their own words.

The full roadmap is in `docs/PLAN.md`. How the parts talk to each other is in `docs/ARCHITECTURE.md`. Read it before starting a step.

## Commands

Run everything from the repo root:

```powershell
python -m pip install -r requirements-dev.txt
python main.py
python -m pytest tests -q
node --test "tests/web/*.test.mjs"
```

`python main.py` serves the live page on http://127.0.0.1:8000 and runs until it is stopped. Use `--no-browser --port 8020` for testing. `--realism` rewrites `docs/realism/` and keeps all CPU cores busy for several minutes. `--batch` overwrites `chart.png`.

## How the code fits together

- `core/`: the exchange. `orderbook.py` matches orders, `candles.py` builds candles. It knows nothing about how traders think.
- `actors/`: the traders. They all inherit from `BaseActor` and only interact through the order book.
- `simulation/`: `engine.py` runs the tick loop, `true_value.py` is the hidden value and news, `signals.py` is what traders can see, `config.py` holds the settings.
- `server/`: runs one shared market in real time and talks to the page over a WebSocket.
- `web/`: the page, plain JavaScript modules without a build step. `web/vendor/` is the unmodified Lightweight Charts library.
- `analysis/`: the realism report and the old matplotlib chart.

Easy to get wrong:

- Actors place orders through the `BaseActor` wrappers (`_buy_limit`, `_sell_market`, ...), which check what they can afford. Cash and shares change only in `on_fill()`, which must never place orders.
- All randomness in the market comes from the engine's own generator (`rng`), never from the global `random`. Any extra or reordered call changes the whole run for a given seed.
- Read the book through `best_bid`, `best_ask` and `depth()`. `depth()` shows only the visible part of icebergs.
- `trade_log`, candles and events are trimmed to stay small. Use ids (`trades_since`, `events_since`), not list lengths.
- The server must call `step()` tick by tick, or the order book at a candle close is lost.
- `config.py` has calm and wild settings in `MODE_SETTINGS`. After tuning, check both modes on several seeds.

## How to work with the user

- **Explain simply, with the why.** After each step, say in plain English what changed, why, and the key idea behind it. Avoid jargon, or explain it when it is needed.
- **Get approval before each step.** Show a short plan for the step and wait for a yes. Then build the whole step and let the user review it before starting the next one.
- **Git:** use one branch per step, with small commits. Commit without asking, but never push or merge unless the user says so.

## Code rules

- **Settings stay in config.** Tunable numbers go in `simulation/config.py`, never hidden inside other files.
- **Keep docs updated.** When a step changes how things work, update `README.MD` and `docs/PLAN.md` in the same step.
