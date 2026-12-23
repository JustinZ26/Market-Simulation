# Project plan

## Vision

A live market you can watch in the browser. You see the order book form, watch whales and crowds push the price around, and later trade in it yourself.

Goals, in priority order:

1. Show how the order book and liquidity walls form, and how they affect the price.
2. Learn how individual traders, especially whales, can move the whole market.
3. Later: a simple paper-trading game against the bots.

Inspiration: [I made a Market Simulation to see if Patterns are Real](https://www.youtube.com/watch?v=oWheof70O9g) by Krafer.

## Steps

Steps 2 to 7 were built together, and are reviewed at the end.

| Step | What we build | Done when | Status |
|---|---|---|---|
| 1. Cleanup | Project setup and tidying | Tests pass and the repo looks clean | Done |
| 2. Market fix | Order expiry, shorting, candle fixes, calm/wild settings | Price moves naturally | Built, in review |
| 3. Live chart | Candles, timeframes, play/pause, speed | You can watch it in the browser | Built, in review |
| 4. Order book view | Side bars and wall lines behind the candles | You can see walls form and break | Built, in review |
| 5. Whales and crowds | Whale behaviours, whale buttons, FOMO traders, side panel | You can see who moved the price | Built, in review |
| 6. Realism report | Comparison with real price data | We have numbers to show | Built, in review |
| 7. Trading game | Buy/sell, balance, profit and loss | You can trade against the bots | Built, in review |
| 8. Feedback and order book | Buttons that show what happened, order book list, your trades on the chart | Every click gets an answer and you can read the book | Built, in review |
| 9. More life | Circles for big trades, price flash, optional sound | You notice big moments without searching for them | Built, in review |
| 10. Trading fixes | Price protection for market orders, a Close position button that always works, clearer messages | A waiting order far away can no longer make the price jump | Built, in review |
| 11. Price range | No trade more than 10% away from the price at the start of the tick | Impossible prices can no longer make free money | Built, in review |
| 12. Margin call | A losing position is closed by force | A lost short no longer takes the account below zero | Built, in review |
| 13. Page tests | Tests for the page's calculations, and GitHub runs all tests | A mistake shows up on the pull request | Built, in review |

## Known limits

- You can still earn money by pushing the price with a whale and trading on it. Only the impossible prices are gone, see the 10% rule under Decisions.
- A margin call closes a losing position before your account reaches zero, but only if somebody trades with you. If nobody sells while the price keeps rising, the account could still go below zero.
- In a wild market, strong news breaks a 5,000 wall within seconds. The wall slows the price but does not hold it.
- A whale's effect on the price does not last. Informed traders push the price back, and after 30 seconds of rest the button whales slowly trade back to zero. After very many clicks in one direction the price can fall by more than half or double first, and it usually takes about 8 minutes at 1x speed to get back within 3% of the true value.
- The wild market moves much more per minute than real Bitcoin. This is on purpose, so there is something to watch. See the [realism report](realism/README.md).
- Everyone who opens the page shares one market. Hosting it online would need one market per visitor.

## Ideas for later

- A short GIF of the live chart in the README
- Volume profile: trades that already happened at each price
- Host it online
- Whale report: what your last whale move did to the market
- Challenges, only if this becomes more of a game

## Decisions so far

**Interface**
- It runs locally in the browser first. Hosting it online may come later.
- At 1x speed a candle takes about 5 seconds, with 1x/5x/20x speed buttons and TradingView-style timeframes.
- The main screen has the chart, the order book bars, and a side panel with recent trades and what each trader group is doing.
- Bars at the side show orders that are still waiting: longer means more. A volume profile (trades that already happened) may come later as an option.
- It is a simulation first, not a game.
- After a click works, that button waits a moment, so a double click cannot act twice. News waits longest, because every news event adds up.
- A big trade is one order that trades 130 shares or more. We measured 8 markets: about 2 to 6 per minute, so a circle stays special.
- "Unusually fast" is compared with the last 60 candles, so the price flash works in calm and wild markets.
- Sound starts off, and the page remembers your choice.

**Market**
- Calm and wild markets are two groups of settings that you can switch between.
- Traders reacting to walls can be turned on and off, so both cases can be compared.
- Whales act on their own and can also be triggered by buttons.
- The button whales trade back to zero after a rest, about half of what is left every 2 to 3 minutes. Without this, many clicks on one side filled up the informed traders, and the price ran away for good.
- Each button whale can have at most 200,000 shares, bought or sold short, open orders included. In a real market nobody can borrow endless shares either. Without the limit, 60 of the biggest sell orders pushed the price to 0.01 and it stayed wrong. With 100,000, 200,000 or 300,000 it recovered in every market we tested. 200,000 still allows a dramatic crash.
- No trade of any kind can be more than 10% away from the price at the start of the tick, and whale walls more than 0.5% on the wrong side of the last price are refused. Real exchanges have similar protection. The range does not follow the trades, because then you could climb it step by step while the market is paused. So a paused market moves at most 10%, however often you click. Before this, a whale sell wall at 1.00 in an empty book turned $10,000 into more than $110,000. Traders also ignore quotes further away than that when they judge the price. Without both, one sell order at 9x the price plus one big whale buy turned $10,000 into about $81,000.
- Whale behaviours: split orders, icebergs, visible walls, and fake walls that get cancelled (spoofing).
- Walls should also form without whales, when small orders gather at round prices.

**Realism**
- The goal is to behave like a real market, not to copy a real chart or predict prices.
- We check for: mostly small moves with rare huge ones, calm and wild periods in clusters, more volume on big moves, and a next move that is hard to guess.

**Trading game**
- A position is closed by force (a margin call) when your account is worth less than 30% of it. Real brokers use about the same number for short positions. With one full short from 100 this happens at about 154, so there is still money left. Once it starts it finishes, even if the price comes back.
- The player is another actor, and their orders go through the same order book.
