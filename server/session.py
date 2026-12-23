"""One market from start to reset: the engine plus the candle and book history the page needs."""

from collections import defaultdict, deque

from server.book_view import bucket_book

# 2023-11-14 22:00 UTC. A round hour, so 1m and 5m candles start on round times.
START_TIME = 1_699_999_200

TRADES_PER_FRAME = 50
TRADES_IN_SNAPSHOT = 50
EVENTS_IN_SNAPSHOT = 50


class MarketSession:
    def __init__(self, engine, seed, cfg):
        self.engine = engine
        self.seed = seed
        self.cfg = cfg
        self.candle_seconds = cfg.CANDLE_SIZE / cfg.TICKS_PER_SECOND

        # Newest closed candles, each with the book as it was at that moment.
        self.history = deque(maxlen=max(cfg.MAX_CANDLES_SENT, cfg.MAX_BOOK_HISTORY))
        self.closed_total = 0        # how many candles have closed since the start
        self._last_closed = None

        # Orders that traded a lot at once: (key, what the page gets), oldest first.
        self._big_trades = deque(maxlen=cfg.MAX_BIG_TRADES)
        self._big_count = 0
        self._last_checked_trade = 0
        self._groups = {actor.actor_id: actor.group for actor in engine.actors}

    # --- moving the market ---------------------------------------------------

    def step(self):
        """One tick. Must be called tick by tick, or the book at a candle close is lost."""
        self.engine.step()
        self._record_closed_candles()
        self._record_big_trades()

    def _record_big_trades(self):
        """
        A big order usually trades with many small ones, so no single trade looks big.
        That is why trades of one actor on one side in the same tick are added up first.
        """
        trades = self.engine.book.trades_since(self._last_checked_trade)
        if not trades:
            return
        self._last_checked_trade = trades[-1].id
        orders = defaultdict(list)
        for trade in trades:
            orders[order_key(trade)].append(trade)
        for key, parts in orders.items():
            size = sum(t.quantity for t in parts)
            if size < self.cfg.BIG_TRADE_SIZE:
                continue
            tick, taker, side = key
            self._big_count += 1
            self._big_trades.append((key, {
                "id": self._big_count, "tick": tick, "side": side, "size": size,
                "price": round(sum(t.quantity * t.price for t in parts) / size, 4),
                "group": self._groups.get(taker, taker),
            }))

    def _record_closed_candles(self):
        # Compare with the last candle we saw rather than the list length,
        # so this keeps working if the engine drops old candles to save memory.
        new = []
        for candle in reversed(self.engine.book.ohlc.candles):
            if candle is self._last_closed:
                break
            new.append(candle)
        if not new:
            return
        self._last_closed = new[0]
        book = bucket_book(self.engine.book, self.cfg)
        for candle in reversed(new):
            time = self._candle_time(self.closed_total)
            self.history.append({"candle": candle_json(candle, time), "book": {"time": time, **book}})
            self.closed_total += 1

    def _candle_time(self, index):
        time = START_TIME + index * self.candle_seconds
        return int(time) if time == int(time) else time

    # --- what the page sees --------------------------------------------------

    def closed_since(self, count):
        """Entries for candles after the first `count`, or None if some are no longer kept."""
        missing = self.closed_total - count
        if missing > len(self.history):
            return None
        return list(self.history)[len(self.history) - missing:]

    def big_trades_since(self, trade_id):
        self._record_big_trades()    # a button can cause one while the market is paused
        return [trade for _, trade in self._big_trades if trade["id"] > trade_id]

    def shared_frame(self):
        """The parts of a frame that are the same for every browser."""
        book = self.engine.book
        current = book.ohlc.current
        return {
            "price": book.last_price,
            "bestBid": book.best_bid,
            "bestAsk": book.best_ask,
            "candle": candle_json(current, self._candle_time(self.closed_total)) if current else None,
            "book": bucket_book(book, self.cfg),
            "groups": self.engine.group_stats(),
            "player": self.engine.player_state(),
        }

    def trades_json(self, trades):
        groups = self._groups
        big = {key for key, _ in self._big_trades}
        return [{
            "id": t.id, "tick": t.timestamp, "price": t.price, "quantity": t.quantity,
            "side": t.taker_side,
            "buyer": groups.get(t.buyer_id, t.buyer_id),
            "seller": groups.get(t.seller_id, t.seller_id),
            "big": order_key(t) in big,
        } for t in trades]


def order_key(trade):
    taker = trade.buyer_id if trade.taker_side == "buy" else trade.seller_id
    return trade.timestamp, taker, trade.taker_side


def candle_json(candle, time):
    return {
        "time": time, "open": candle.open, "high": candle.high,
        "low": candle.low, "close": candle.close, "volume": candle.volume,
    }
