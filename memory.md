# Memory

Notes for the next session: what is open, what we know, and what was decided. Written on 2026-12-23. Remove an item when it is done.

## Where things stand

- [PR 1](https://github.com/JustinZ26/trading_sim/pull/1) (plan steps 2 to 9 and the whale fix) is merged into `main`.
- The whale limit (branch `whale-limit`): each button whale can have at most 200,000 shares (`WHALE_BUTTON_MAX_POSITION`), open orders included. This fixed the price that stayed wrong after extreme whale selling. If you read this on `main`, it is merged.
- **Next step: "trading fixes" below.** The user has seen the plan and agrees with the idea, but has not said "build it" yet. Ask for a short yes, then start from an updated `main` on a new branch `trading-fixes`.
- Independent reviews of both pull requests said "ready to merge". The open points are below. None of them is critical.

## To fix

### 1. Trading fixes (next step, planned)

**Absurd prices.** Limit orders far from the price are normal in real life, so they stay allowed (now up to 10x the last price, `_check_price` in `simulation/engine.py`). The unrealistic part is what happens around them. Tested in a wild market: a player sell order at 9x the price, then one 20,000 whale market buy. The price jumped to about 905 and the player's $10,000 became about $18,000. Two causes:

1. A market order pays any price. A 20,000 order often empties one side of the book (it filled about 12,000 on average), then takes the far order.
2. `mid_price` in `core/orderbook.py` uses the far quote. With buyers at 100 and one seller at 905 the middle is about 500, and the traders believe it.

Plan, one distance of 10% in `config.py` for both:
- Price protection: a market order trades at most 10% away from the last price, the rest is dropped. In 48 normal 20,000 orders the furthest trade was 8.5% away.
- `mid_price` ignores quotes further than that from the last price. If a side is missing, it uses the last price.

Both are needed: with only the first, the price still doubled on 2 of 3 seeds. With both, a throwaway test on 6 wild seeds gave no free profit and no spike, and markets without the absurd order gave the same results. Calm markets and repeated clicks are not tested yet.

**"Close position" is refused** while a limit order is waiting. Reproduced: put all money in shares, place a limit sell for all of them 5% higher, press Close position. It says the short position would be too big (`place_order` in `actors/player_actor.py`, button in `web/js/trading.js`). Plan: closing first cancels the waiting orders on the closing side, then closes, as one command on the server.

**Error message with an internal name:** an empty "Shares" box gives "'quantity' must be between 1 and 1,000,000." (`server/commands.py`). Plan: "Enter a number of shares between 1 and 1,000,000."

**Trade marker one candle too early** when you trade while paused exactly at the end of a candle. Confirmed: the event uses the current tick (`_emit` in `simulation/engine.py`), but the trade belongs to the next one (`_record_trade` in `core/orderbook.py`). Plan: use the same tick for both.

**Losing shorts are never closed by force.** Confirmed: a full short and nonstop maximum whale buys took the account from $10,000 to about -$4,000. Plan: add it to "Known limits" in `docs/PLAN.md`.

**Wrong example in `docs/ARCHITECTURE.md`:** the sample `error` text is not a message the code really sends.

**Two small notes from the review of the whale limit:**
- The refusal says "Wait until it has traded some back" (`_check_whale_limit` in `simulation/engine.py`). If waiting walls or icebergs use up the limit, room comes back when they end, not through trading back.
- No test covers a running order that has partly traded. The code is right, but add one: start a split order, run it halfway, then check that `committed(side)` is still the full size.

### 2. Margin call (suggested step after that, not approved)

A real broker closes a losing position by force before the account goes below zero. This fits the goal of a realistic market, but it needs its own rules, so it is a separate step.

### 3. Tests for the page

There are no automatic tests for `web/js`, and GitHub does not run any tests. `book-math.js`, `timeframes.js` and `store.js` would be easy to start with.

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
