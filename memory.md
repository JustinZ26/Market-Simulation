# Memory

Notes for the next session: what is open, what we know, and what was decided. Written on 2026-12-23. Remove an item when it is done.

## Where things stand

- Branch `more-life` holds all the work so far (plan steps 2 to 9). `main` only has step 1.
- [PR 1](https://github.com/JustinZ26/trading_sim/pull/1) (`more-life` into `main`) is open and not merged. The whale problem that had to be fixed first is fixed on `more-life`.
- An independent review of the PR said "request changes" because many whale orders on one side broke the market. That is fixed: the button whales trade back to zero after a rest, and the informed traders can hold more. The smaller points below are still open.

## To fix

### 1. Smaller things from the review (not rechecked)

- **Absurd prices:** limit orders may be up to 10x the last price (`_check_price` in `simulation/engine.py`). A huge whale order can reach one, which makes a giant spike and gave the player about $8,000 of free profit. Allow a smaller distance, for example 20 to 50%.
- **Losing shorts are never closed by force,** so the account could go below zero. Fine for a simulation, but add it to "Known limits" in `docs/PLAN.md`.
- **No automatic tests for `web/js`,** and GitHub does not run any tests. `book-math.js`, `timeframes.js` and `store.js` would be easy to start with.
- **Wrong example in `docs/ARCHITECTURE.md`:** the sample error text is not a message the code really sends.

## Good to know

- A 2,000 share wall, the default size, is often not marked as a wall in wild mode, because the label compares it with the other orders on screen.
- Nobody has judged yet how the sounds sound. Volume and timing are in `SOUND` in `web/js/settings.js`.
- News is random: on average every 11 minutes in wild and every 21 minutes in calm, at 1x speed.
- The engine tests are the slow ones. Running the test files side by side saves time.

## Decided

- The realism report (`python main.py --realism`) waits until all features are done, then run it once. The report in `docs/realism/` is from before the whale fix.
- This is a simulation first, not a game. The whale report and challenges are only ideas for later.
- No extra labels on the chart for whale moves. The W badges and the Events tab are enough.
- No robot emoji in PR messages.
