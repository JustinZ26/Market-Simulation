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
python -m pytest tests/ -v
```

`python main.py` opens a chart window, blocks until it is closed, and overwrites `chart.png`.

## How the code fits together

- `core/`: the exchange. `orderbook.py` matches orders and builds candles. It knows nothing about actors.
- `actors/`: the traders. They all inherit from `BaseActor` and only interact through the order book.
- `simulation/`: `engine.py` runs the tick loop, `config.py` holds the settings.
- `analysis/`: the matplotlib chart, to be replaced by the live web UI.

Easy to get wrong:

- Actors must place orders through the `BaseActor` wrappers (`_buy_limit`, `_sell_market`, ...). Calling the order book directly skips the cash and inventory updates.
- When someone else hits an actor's resting order, that actor's cash and inventory update only when `sync_passive_fills()` runs at the end of the tick.
- Bid prices are stored negated in the heap. Use `best_bid` instead of reading `_bids` directly.
- Runs are repeatable because of `RANDOM_SEED`. Any extra or reordered `random` call changes the whole run.

## How to work with the user

- **Explain simply, with the why.** After each step, say in plain English what changed, why, and the key idea behind it. Avoid jargon, or explain it when it is needed.
- **Get approval before each step.** Show a short plan for the step and wait for a yes. Then build the whole step and let the user review it before starting the next one.
- **Git:** use one branch per step, with small commits. Commit without asking, but never push or merge unless the user says so.

## Code rules

- **Settings stay in config.** Tunable numbers go in `simulation/config.py`, never hidden inside other files.
- **Keep docs updated.** When a step changes how things work, update `README.MD` and `docs/PLAN.md` in the same step.
