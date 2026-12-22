"""One market from start to reset: the engine plus the candle and book history the page needs."""

from collections import deque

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

    # --- moving the market ---------------------------------------------------

    def step(self):
        """One tick. Must be called tick by tick, or the book at a candle close is lost."""
        self.engine.step()
        self._record_closed_candles()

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
        groups = {actor.actor_id: actor.group for actor in self.engine.actors}
        return [{
            "id": t.id, "tick": t.timestamp, "price": t.price, "quantity": t.quantity,
            "side": t.taker_side,
            "buyer": groups.get(t.buyer_id, t.buyer_id),
            "seller": groups.get(t.seller_id, t.seller_id),
        } for t in trades]


def candle_json(candle, time):
    return {
        "time": time, "open": candle.open, "high": candle.high,
        "low": candle.low, "close": candle.close, "volume": candle.volume,
    }
