# Memory

Notes for the next session: what is open, what we know, and what was decided. Written on 2026-12-23. Remove an item when it is done.

## Where things stand

- [PR 1](https://github.com/JustinZ26/trading_sim/pull/1) (`more-life` into `main`, plan steps 2 to 9 and the whale fix) was approved for merging by the user on 2026-12-23. Start new work from an updated `main`, on a new branch.
- The whale fix: the button whales trade back to zero after 30 seconds of rest (`WHALE_TRADE_BACK_RATE`), and informed traders can hold 100,000 shares each. This covers heavy clicking, but not the extreme in problem 1.
- A second independent review said "ready to merge" and found the open points below. None of them is critical.

## To fix

### 1. Extreme whale selling still leaves the price wrong (suggested next step)

**What happens:** wild market, seed 1, split sells of 20,000 shares, 12 ticks apart (as fast as the button allows at 1x). Rechecked by us:

| Split sells | Lowest price | Distance from true value 20,000 ticks (33 minutes) later |
|---|---|---|
| 20 | 22.84 | about 1%, fine |
| 40 | 1.17 | 14% too high |
| 60 | 0.01 | 85% too high |

The reviewer also saw 11 to 13% too high after 100 market sells. 60 market sells, 40 market buys and 60 split buys recovered.

**Why (likely, from the final positions):** the whale gets back to about zero, but the market makers keep the shares they bought near the bottom (138,000 after 40 orders, 400,000 after 60). Nothing makes them sell. The informed traders are short by about the same amount, and that holds the price too high.

**What is not realistic:** the whale has no limit. 40 orders are 800,000 shares, but the market starts with only 12,000 (40 retail traders with 300 each). In a real market nobody could borrow that many to short.

**Ideas, none tested:**
1. A limit on how many shares a button whale can hold or short, with a friendly message when it is reached. This is the simplest and our suggestion. Running split orders must count too.
2. Market makers that slowly sell off a very large position.
3. A trading pause when the price falls too fast, like on real exchanges.

**Also:** the comment in `simulation/engine.py` ("so many clicks cannot break the market") and "Known limits" in `docs/PLAN.md` ("this takes several minutes") promise too much. Correct them in the same step.

### 2. Smaller things

- **"Close position" can be refused** while a limit order is waiting (`place_order` in `actors/player_actor.py`, button in `web/js/trading.js`). Example: put all money in shares, place a limit sell for all of them, then press Close position. It says the short position would be too big. Cancelling the waiting order first avoids it. Reproduced by the reviewer.
- **Absurd prices:** limit orders may be up to 10x the last price (`_check_price` in `simulation/engine.py`). A huge whale order can reach one, which makes a giant spike and gave the player about $8,000 of free profit. Allow a smaller distance, for example 20 to 50%. From the first review, not rechecked.
- **Losing shorts are never closed by force,** so the account could go below zero. The reviewer got from $10,000 to $278 with a short of 95 shares and 20 maximum whale buys. Fine for a simulation, but add it to "Known limits" in `docs/PLAN.md`.
- **Error message with an internal name:** an empty "Shares" box gives "'quantity' must be between 1 and 1,000,000." (`server/commands.py`).
- **Trade marker one candle too early** when you trade while paused exactly at the end of a candle. Events use the current tick (`simulation/engine.py`), paused trades the next one (`core/orderbook.py`). Seen in the code only, not tested.
- **No automatic tests for `web/js`,** and GitHub does not run any tests. `book-math.js`, `timeframes.js` and `store.js` would be easy to start with.
- **Wrong example in `docs/ARCHITECTURE.md`:** the sample error text is not a message the code really sends.

## Good to know

- A 2,000 share wall, the default size, is often not marked as a wall in wild mode, because the label compares it with the other orders on screen.
- Nobody has judged yet how the sounds sound. Volume and timing are in `SOUND` in `web/js/settings.js`.
- News is random: on average every 11 minutes in wild and every 21 minutes in calm, at 1x speed.
- The engine tests are the slow ones. Running the test files side by side saves time.

## Decided

- The realism report (`python main.py --realism`) waits until all features are done, then run it once. The report in `docs/realism/` is from before the whale fix. Markets without whale clicks behaved exactly the same after the fix in every seed we compared.
- This is a simulation first, not a game. The whale report and challenges are only ideas for later.
- No extra labels on the chart for whale moves. The W badges and the Events tab are enough.
- No robot emoji in PR messages.
