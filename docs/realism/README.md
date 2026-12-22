# Does the market behave like a real one?

Made by `python main.py --realism`. Every number and verdict below is calculated, not typed.

| Habit of real markets | Real Bitcoin | Calm | Wild | Rule for a pass |
|---|---|---|---|---|
| Normal size of a 1-minute move | 0.093% (PASS 7/7) | 0.217% (PASS 4/4) | 1.099% (FAIL 0/4) | within 10x of real (0.0093% to 0.927%) |
| Rare huge moves (excess kurtosis) | 7.5 (PASS 7/7) | 2.9 (PASS 4/4) | 2.5 (PASS 4/4) | above 1 |
| Next move is hard to guess (lag-1 autocorrelation) | -0.039 (PASS 6/7) | -0.048 (PASS 4/4) | 0.011 (PASS 4/4) | between -0.1 and 0.1 |
| Wild minutes come in groups (absolute moves, lags 1-10) | 0.099 (PASS 7/7) | 0.045 (FAIL 1/4) | 0.046 (FAIL 2/4) | above 0.05 |
| Big moves come with volume (correlation) | 0.428 (PASS 7/7) | 0.509 (PASS 4/4) | 0.507 (PASS 4/4) | above 0.2 |

Each number is the median of the runs. `PASS 3/4` means that the median passes, and that 3 of the 4 runs pass on their own.

![Charts](realism.png)

## In words

- **Calm** passes 4 of 5 checks. It fails: Wild minutes come in groups (absolute moves, lags 1-10).
- **Wild** passes 3 of 5 checks. It fails: Normal size of a 1-minute move; Wild minutes come in groups (absolute moves, lags 1-10).
- A normal minute in the calm market moves 2.3x as much as in real Bitcoin.
- A normal minute in the wild market moves 11.8x as much as in real Bitcoin.

## How it was measured

- Simulation: 4 runs per mode (seeds 1, 2, 3, 4), each 1440 simulated minutes. The 5-second candles are joined to 1-minute candles.
- Real data, cut into pieces of the same length:
  - Binance BTCUSDT 1-minute candles, public market data
  - Source: https://data-api.binance.vision/api/v3/klines
  - Period: 2026-12-15 00:00 to 2026-12-22 00:00 UTC, 10080 candles
- Whales act on their own and nobody trades by hand.

## What this does not prove

- It compares a few habits. It does not mean that the simulation can predict real prices.
- It is one market and one week. Another week would give somewhat different real numbers.
- The pass rules are chosen by us. They are loose on purpose: they check that a habit is there, not that it is equally strong.
