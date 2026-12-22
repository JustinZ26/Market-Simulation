# Project plan

## Vision

A live market you can watch in the browser. You see the order book form, watch whales and crowds push the price around, and later trade in it yourself.

Goals, in priority order:

1. Show how the order book and liquidity walls form, and how they affect the price.
2. Learn how individual traders, especially whales, can move the whole market.
3. Later: a simple paper-trading game against the bots.

Inspiration: [I made a Market Simulation to see if Patterns are Real](https://www.youtube.com/watch?v=oWheof70O9g) by Krafer.

## Steps

Each step is reviewed before the next one starts.

| Step | What we build | Done when | Status |
|---|---|---|---|
| 1. Cleanup | Project setup and tidying | Tests pass and the repo looks clean | In review |
| 2. Market fix | Order expiry, shorting, candle fixes, calm/wild settings | Price moves naturally | Not started |
| 3. Live chart | Candles, timeframes, play/pause, speed | You can watch it in the browser | Not started |
| 4. Order book view | Side bars and wall lines behind the candles | You can see walls form and break | Not started |
| 5. Whales and crowds | Whale behaviours, whale buttons, FOMO traders, side panel | You can see who moved the price | Not started |
| 6. Realism report | Comparison with real price data | We have numbers to show | Not started |
| 7. Trading game | Buy/sell, balance, profit and loss | You can trade against the bots | Not started |

## Known problems to fix in step 2

- **Orders never expire.** After 5,000 ticks about 28,000 old orders sit in the book and block the price.
- **Informed traders stop trading.** They all reach their 200-share limit, and they cannot short.
- **Candles overlap.** A candle closes on the first trade of its last tick, so the rest of that tick starts the next candle. 5,000 ticks give 541 candles instead of about 500.
- **Retail traders can oversell.** Several waiting sell orders can add up to more shares than they own.
- **Actors can trade with themselves.**

An early in-memory test (3 seeds, 5,000 ticks each) compared the current market with a changed one: quotes replaced every tick, other orders expiring after 20 ticks, one shared hidden "true value", and informed traders allowed to short. The price range went from about 99.9–100.7 to about 96.5–106.6. The numbers still need tuning.

## Decisions so far

**Interface**
- It runs locally in the browser first. Hosting it online may come later.
- At 1x speed a candle takes about 5 seconds, with 1x/5x/20x speed buttons and TradingView-style timeframes.
- The main screen has the chart, the order book bars, and a side panel with recent trades and what each trader group is doing.
- Bars at the side show orders that are still waiting: longer means more. A volume profile (trades that already happened) may come later as an option.

**Market**
- Calm and wild markets are two groups of settings that you can switch between.
- Traders reacting to walls can be turned on and off, so both cases can be compared.
- Whales act on their own and can also be triggered by buttons.
- Whale behaviours: split orders, icebergs, visible walls, and fake walls that get cancelled (spoofing).
- Walls should also form without whales, when small orders gather at round prices.

**Realism**
- The goal is to behave like a real market, not to copy a real chart or predict prices.
- We check for: mostly small moves with rare huge ones, calm and wild periods in clusters, more volume on big moves, and a next move that is hard to guess.

**Trading game**
- The player is another actor, and their orders go through the same order book.
