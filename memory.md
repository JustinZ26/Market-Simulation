# Memory

Notes for the next session: what is open, what we know, and what was decided. Written on 2026-12-23. Remove an item when it is done.

## Where things stand

- Branch `more-life` holds all the work so far (plan steps 2 to 9). `main` only has step 1.
- [PR 1](https://github.com/JustinZ26/trading_sim/pull/1) (`more-life` into `main`) is open and not merged. The plan is to fix problem 1 on `more-life` first, then merge.
- An independent review of the PR said "request changes" because of problem 1. Nothing from that review is fixed yet.

## To fix

### 1. Too many whale orders on one side break the market (fix before merging)

**What happens:** after many whale sells, the price keeps falling even when nobody clicks anymore. Many buys push it up in the same way. The only known way out is Reset, which also wipes the trading account.

**Why:** only the 6 informed traders pull the price back to the true value. Each one stops at 10,000 shares (`INFORMED_MAX_INVENTORY`), so 60,000 together. The two whales behind the buttons have no limit and never trade back. Once the informed traders are full, nobody pulls the price back. The market makers then hold too many shares and keep moving their prices the same way (`MM_LEAN`).

**Reproduced:** market sells of 20,000 shares, 15 ticks apart, then 9,000 ticks without clicks.

| Market | Clicks | Start | End | True value |
|---|---|---|---|---|
| calm, seed 5 | 2 | 100.1 | 99.6 (fine) | 100.0 |
| calm, seed 5 | 8 | 100.1 | 65.6, still falling | 100.0 |
| wild, seed 3 | 8 | 99.8 | 64.8, falling | 98.1 |
| wild, seed 7 | 8 | 99.3 | 92.5, informed traders just full | 106.4 |

The reviewer also broke it with the default size of 2,000, after about 30 to 40 clicks on the same side (not rechecked).

**Ideas for the fix:**
1. Raise `INFORMED_MAX_INVENTORY`. With 100,000 the three 8-click markets no longer collapsed, but they stayed about 4 to 7% below the true value. So this alone is not enough.
2. Let the button whales slowly trade back to zero. Not tested yet.
3. `test_market_survives_a_crazy_whale` in `tests/test_engine.py` passes while this happens, because it only checks that trading goes on. Make it check that the price comes back near `engine.true_value`, in calm and wild.

**Afterwards:** check both modes on several seeds, run `python main.py --realism` again because the traders changed (takes several minutes), and correct `docs/PLAN.md` ("A whale's effect on the price fades quickly") if it is still not true.

### 2. Smaller things from the review (not rechecked)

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

- This is a simulation first, not a game. The whale report and challenges are only ideas for later.
- No extra labels on the chart for whale moves. The W badges and the Events tab are enough.
- No robot emoji in PR messages.
