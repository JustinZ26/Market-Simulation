# Architecture and contracts

How the parts talk to each other. If you change something here, change every side that uses it.

```
core/ + actors/ + simulation/   the market (plain Python, no web code)
            |  Python calls (section 1)
server/                         runs the market in real time, one shared market per server
            |  JSON over WebSocket (section 2)
web/                            the page: chart, order book view, controls, trading
```

## Time

- The market moves in ticks. `TICKS_PER_SECOND = 10` at 1x speed.
- A base candle is `CANDLE_SIZE = 50` ticks, so 5 simulated seconds. Larger timeframes (15s, 1m, 5m) are combined from base candles in the browser.
- Candle `i` covers ticks `i*50+1` to `(i+1)*50`. Every window produces exactly one candle. With no trades it is flat at the previous close with volume 0.

## 1. Engine interface (Python)

```python
engine = SimulationEngine(config=cfg, seed=None, mode=None)   # mode: "calm" | "wild", default config.MARKET_MODE
engine.step()                      # advance exactly one tick
engine.run(ticks=None, verbose=False)   # still works, uses step()
engine.tick                        # int
engine.mode                        # str
engine.true_value                  # float, the hidden shared value

engine.book.last_price             # float
engine.book.best_bid, .best_ask    # float | None
engine.book.depth()                # {"bids": [(price, qty)...best first], "asks": [...]}, visible quantity only
engine.book.ohlc.candles           # list[Candle], closed candles
engine.book.ohlc.current           # Candle | None, the unfinished candle
engine.book.trades_since(trade_id) # list[Trade] with id > trade_id, oldest first. Trade gains .id (from 1), .taker_side ("buy"/"sell")

engine.group_stats()               # list of dicts, see "groups" in section 2
engine.events_since(event_id)      # list of dicts, see "event" in section 2

engine.whale_action(kind, side, size, price=None)  # kind: "wall" | "spoof" | "market" | "iceberg" | "split"; side: "buy" | "sell"
engine.trigger_news(direction)     # "good" | "bad", makes true_value jump
engine.set_wall_reaction(enabled)  # bool, whether traders react to walls they see

engine.player_order(side, order_type, quantity, price=None)  # order_type: "market" | "limit"
engine.player_cancel(order_id)
engine.player_close()              # cancels waiting orders on the closing side, then a market order for the whole position
engine.player_state()              # dict, see "player" in section 2
```

Every trade is inside `engine.book.lowest_price` to `highest_price`: `MAX_PRICE_DISTANCE` (10%) around the price at the start of the tick. The range is set when a tick ends and does not change before the next one ends, so it stays the same while the market is paused. A market order drops what it cannot trade inside the range. A buy limit above the range or a sell limit below it raises `ValueError`, so actors must use the `BaseActor` wrappers, which move the price to the edge instead. Orders far away on the harmless side (buy low, sell high) are allowed. `engine.book.mid_price` ignores quotes outside the range and then uses the last price.

At the end of every tick `step()` calls `player.check_margin()`. If the player's equity is below `PLAYER_MARGIN_CALL` (30%) of the position's value, it cancels the player's orders and closes the position with market orders, over several ticks if needed. New orders are refused until that is done.

Commands raise `ValueError` with a short, user-friendly message when the input is not allowed.

## 2. WebSocket messages (JSON)

Endpoint: `ws://127.0.0.1:8000/ws`. The page is served from `/`.

### Server to browser

`snapshot`: sent on connect and after a reset. It replaces everything the page knows.

```json
{
  "type": "snapshot",
  "config": {
    "ticksPerSecond": 10, "candleTicks": 50, "candleSeconds": 5,
    "speeds": [1, 5, 20], "modes": ["calm", "wild"], "bucket": 0.05,
    "whaleSize": 2000, "whaleMaxSize": 20000, "bigTradeSize": 130
  },
  "status": {"...": "see status"},
  "candles": [{"time": 1700000000, "open": 100.0, "high": 100.2, "low": 99.9, "close": 100.1, "volume": 320}],
  "bookHistory": [{"time": 1700000000, "bids": [[99.95, 120]], "asks": [[100.05, 90]]}],
  "frame": {"...": "see frame"}
}
```

`frame`: sent about 10 times per second while running, and once after any command.

```json
{
  "type": "frame",
  "status": {"tick": 1234, "running": true, "speed": 1, "mode": "wild", "wallReaction": true, "seed": 42},
  "price": 100.12, "bestBid": 100.10, "bestAsk": 100.14,
  "closed": [{"candle": {"...": "candle"}, "book": {"...": "bookHistory entry"}}],
  "candle": {"...": "unfinished candle, or null"},
  "book": {"bids": [[100.10, 35]], "asks": [[100.15, 20]]},
  "trades": [{"id": 9, "tick": 1234, "price": 100.12, "quantity": 5, "side": "buy", "buyer": "retail", "seller": "maker", "big": false}],
  "bigTrades": [{"id": 4, "tick": 1234, "side": "buy", "size": 2000, "price": 100.31, "group": "whale"}],
  "groups": [{"group": "whale", "label": "Whales", "count": 2, "position": 1500, "pnl": -210.5, "bought": 400, "sold": 100}],
  "events": [{"id": 3, "tick": 1200, "kind": "wall", "side": "sell", "price": 105.0, "size": 2000, "text": "Whale placed a 2,000 sell wall at 105.00"}],
  "player": {
    "cash": 10000.0, "position": 0, "avgPrice": null, "equity": 10000.0,
    "unrealizedPnl": 0.0, "realizedPnl": 0.0, "startCash": 10000.0,
    "orders": [{"id": 77, "side": "buy", "price": 99.5, "quantity": 10, "remaining": 10}]
  }
}
```

- `time` is Unix seconds: a fixed start time plus the candle's start in simulated seconds. It always increases by `candleSeconds`.
- `book` and `bookHistory` are grouped into price steps of `config.bucket` (bids rounded down, asks rounded up), only levels near the price, best first. `bookHistory` is the book when that candle closed.
- `closed`, `trades` and `events` hold only what is new since the last frame. `trades` is limited to the newest 50 per frame, and the frame inside a snapshot carries recent trades and events to fill the panels, plus your older `player` events, so your trades stay on the chart after a page reload.
- `bigTrades` are orders that traded at least `BIG_TRADE_SIZE` shares at once. One order often trades with many small ones, so the server adds those trades up, and `price` is their average. `big` marks the single trades that belong to one. Like `trades`, only new ones are sent, and a snapshot carries all that are kept.
- Groups: `maker` (Market makers), `retail` (Retail), `trend` (Trend followers), `informed` (Informed traders), `whale` (Whales), `player` (You). `bought` and `sold` are shares over about the last 10 simulated seconds.
- Event kinds: `wall`, `spoof`, `cancel`, `market`, `iceberg`, `split`, `news`, `breakout`, `player`, `margin`.
- `margin` means the broker starts to close your position by force. Its `side` is null. The forced trades follow as normal `player` events.
- An event's `tick` is the tick its trade belongs to. While paused that is the next tick, so it can be one higher than `status.tick`.
- `price` is null when a split order starts, and `size` is null for news.
- The whales group counts 4: two act on their own, and two serve the whale buttons (one buys, one sells), so you can buy through your own sell wall. Each button whale can have at most `WHALE_BUTTON_MAX_POSITION` shares, open orders included. Above that, `whale_action` refuses with a `ValueError`.

`error`: `{"type": "error", "message": "You have no position to close."}`

`done`: `{"type": "done", "ref": 12}`. The command with that `ref` was carried out.

### Browser to server

```json
{"type": "play"}
{"type": "pause"}
{"type": "speed", "value": 5}
{"type": "reset", "mode": "wild", "seed": null}
{"type": "wallReaction", "enabled": true}
{"type": "whale", "kind": "wall", "side": "sell", "size": 5000, "price": 105.0}
{"type": "news", "direction": "good"}
{"type": "order", "side": "buy", "orderType": "limit", "quantity": 10, "price": 99.5}
{"type": "cancel", "id": 77}
{"type": "closePosition"}
```

Any command may also carry a `ref`, a whole number chosen by the page. The server then answers with a `done` or an `error` that has the same `ref`. The buttons use this to show whether a click really worked. Without a `ref` only errors are answered.

`price` is needed only for `wall`, `spoof`, `iceberg` and limit orders. A reset with `"seed": null` picks a random seed. Commands also work while paused: orders are placed immediately, and the page gets a new frame.
