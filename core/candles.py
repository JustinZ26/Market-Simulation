from dataclasses import dataclass
from typing import Optional


@dataclass(slots=True)
class Candle:
    """Represents one OHLC candle for a given tick window."""
    open: float
    high: float
    low: float
    close: float
    volume: int
    tick: int  # first tick of the window this candle covers

    def __repr__(self):
        return (
            f"Candle(tick={self.tick} | O={self.open:.2f} H={self.high:.2f} "
            f"L={self.low:.2f} C={self.close:.2f} vol={self.volume})"
        )


def trim(items: list, limit: int):
    """
    Drop the oldest items once a list is 25% over its limit.
    Doing it in big chunks is much cheaper than removing one item every time.
    """
    if len(items) > limit * 1.25:
        del items[:len(items) - limit]


class OHLCTracker:
    """
    Builds one candle for every window of `candle_size` ticks.

    Candle i covers ticks i*size+1 to (i+1)*size. The clock decides when a
    candle opens and closes, not the trades, so a quiet window still gives a
    (flat) candle and two candles never share a tick.
    """

    def __init__(self, candle_size: int = 10, initial_price: float = 100.0,
                 max_candles: int = 100_000, max_prices: int = 5_000):
        self.candle_size = candle_size
        self.max_candles = max_candles
        self.max_prices = max_prices
        self.candles: list[Candle] = []         # closed candles, oldest first
        self.current: Optional[Candle] = None   # the unfinished candle
        self.price_history: list[float] = []    # newest trade prices
        self._previous_close = initial_price

    def begin_tick(self, tick: int):
        """Make sure there is an open candle for this tick."""
        if self.current is None:
            p = self._previous_close
            start = (tick - 1) // self.candle_size * self.candle_size + 1
            self.current = Candle(p, p, p, p, 0, start)

    def record_trade(self, price: float, quantity: int, tick: int):
        """Call this every time a trade executes."""
        self.begin_tick(tick)
        self.price_history.append(price)
        trim(self.price_history, self.max_prices)

        candle = self.current
        if candle.volume == 0:      # first trade of the window sets the open
            candle.open = candle.high = candle.low = price
        elif price > candle.high:
            candle.high = price
        elif price < candle.low:
            candle.low = price
        candle.close = price
        candle.volume += quantity

    def end_tick(self, tick: int):
        """Close the candle if this was the last tick of its window."""
        if tick % self.candle_size == 0:
            self.begin_tick(tick)
            self._previous_close = self.current.close
            self.candles.append(self.current)
            trim(self.candles, self.max_candles)
            self.current = None

    @property
    def last_price(self) -> Optional[float]:
        return self.price_history[-1] if self.price_history else None
