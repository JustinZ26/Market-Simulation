# Memory

Notes for the next session: what is open, what we know, and what was decided. Written on 2026-12-23. Remove an item when it is done.

## Where things stand

- [PR 1](https://github.com/JustinZ26/trading_sim/pull/1) (plan steps 2 to 9 and the whale fix) is merged into `main`.
- The whale limit (branch `whale-limit`): each button whale can have at most 200,000 shares (`WHALE_BUTTON_MAX_POSITION`), open orders included. This fixed the price that stayed wrong after extreme whale selling. If you read this on `main`, it is merged.
- The trading fixes ([PR 3](https://github.com/JustinZ26/trading_sim/pull/3)) are merged.
- The price range, the margin call and the page tests (branch `page-tests`) are in [PR 4](https://github.com/JustinZ26/trading_sim/pull/4). Two independent reviews found a margin call bug and a way around the wrong-side wall check. Both are fixed. If you read this on `main`, they are merged.
- **Next step:** not chosen yet. There are ideas in `docs/PLAN.md`.

## To fix

Nothing known. The limits we accept are in `docs/PLAN.md` under "Known limits".

## Good to know

- If the page reconnects at the moment of a margin call, the pop-up is not shown. The Events list still shows it.
- A 2,000 share wall, the default size, is often not marked as a wall in wild mode, because the label compares it with the other orders on screen.
- Nobody has judged yet how the sounds sound. Volume and timing are in `SOUND` in `web/js/settings.js`.
- News is random: on average every 11 minutes in wild and every 21 minutes in calm, at 1x speed.
- The engine tests are the slow ones. Running the test files side by side saves time.
- GitHub runs all tests for every pull request (`.github/workflows/tests.yml`).
- The page tests cover `book-math.js`, `timeframes.js` and `store.js`. The parts that draw or handle clicks have no automatic tests.

## Decided

- The realism report (`python main.py --realism`) waits until all features are done, then run it once. The report in `docs/realism/` is from before the whale fix. Markets without whale clicks behaved exactly the same after the fix in every seed we compared.
- This is a simulation first, not a game. The whale report and challenges are only ideas for later.
- No extra labels on the chart for whale moves. The W badges and the Events tab are enough.
- No robot emoji in PR messages.
