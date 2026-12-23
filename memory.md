# Memory

Notes for the next session: what is open, what we know, and what was decided. Written on 2026-12-23. Remove an item when it is done.

## Where things stand

- [PR 1](https://github.com/JustinZ26/trading_sim/pull/1) (plan steps 2 to 9 and the whale fix) is merged into `main`.
- The whale limit (branch `whale-limit`): each button whale can have at most 200,000 shares (`WHALE_BUTTON_MAX_POSITION`), open orders included. This fixed the price that stayed wrong after extreme whale selling. If you read this on `main`, it is merged.
- The trading fixes (branch `trading-fixes`) are in [PR 3](https://github.com/JustinZ26/trading_sim/pull/3), waiting for the user's review. If you read this on `main`, they are merged.
- **Next step:** not chosen yet. The margin call below is a suggestion.
- Independent reviews of both pull requests said "ready to merge". The open points are below. None of them is critical.

## To fix

### Free money from an impossibly good price (known, left open on purpose)

The user chose "small fixes only" for now. How it works: see the first point under "Known limits" in `docs/PLAN.md`. It existed before the trading fixes. Reproduced on 4 markets: a whale sell wall at 1.00 gave $88,000 to $160,000, a buy wall at 9x the price about $85,000. Cause: `_start_waiting_order` in `actors/whale_trader.py` compares only with the best opposite quote, so an empty side allows any price. Related tricks with limit orders ended between $6,300 and $17,600.

Suggested fix, not approved: no trade of any kind more than 10% from the price at the start of the tick, and refuse walls on the wrong side of the price. A band that moves with every trade is not enough, because you can climb it step by step while paused.

### 1. Margin call (suggested next step, not approved)

A real broker closes a losing position by force before the account goes below zero. Here that never happens: a full short and nonstop maximum whale buys took the account from $10,000 to about -$4,000. This fits the goal of a realistic market, but it needs its own rules, so it is a separate step.

### 2. Tests for the page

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
