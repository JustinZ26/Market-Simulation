# Memory

Notes for the next session: what is open, what we know, and what was decided. Written on 2026-12-23. Remove an item when it is done.

## Where things stand

- [PR 1](https://github.com/JustinZ26/trading_sim/pull/1) (plan steps 2 to 9 and the whale fix) is merged into `main`.
- Branch `whale-limit`: each button whale can have at most 200,000 shares (`WHALE_BUTTON_MAX_POSITION`), open orders included. This fixes the price that stayed wrong after extreme whale selling. Waiting for the user's review, not pushed.
- A second independent review said "ready to merge" and found the open points below. None of them is critical.

## To fix

### Smaller things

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
