import heapq
from dataclasses import dataclass, field
from typing import Optional
from core.order import Order, Trade, Side, OrderType


# ---------------------------------------------------------------------------
# OHLC Candle
# ---------------------------------------------------------------------------

@dataclass
class Candle:
    """Represents one OHLC candle for a given tick window."""
    open: float
    high: float
    low: float
    close: float
    volume: int
    tick: int  # which tick this candle started on

    def __repr__(self):
        return (
            f"Candle(tick={self.tick} | O={self.open:.2f} H={self.high:.2f} "
            f"L={self.low:.2f} C={self.close:.2f} vol={self.volume})"
        )


class OHLCTracker:
    """
    Tracks price history and builds OHLC candles.
    candle_size = how many ticks make up one candle.
    """

    def __init__(self, candle_size: int = 10):
        self.candle_size = candle_size
        self.candles: list[Candle] = []
        self.price_history: list[float] = []  # every single trade price

        # current candle state
        self._open: Optional[float] = None
        self._high: Optional[float] = None
        self._low: Optional[float] = None
        self._close: Optional[float] = None
        self._volume: int = 0
        self._candle_start_tick: int = 0

    def record_trade(self, price: float, quantity: int, current_tick: int):
        """Call this every time a trade executes."""
        self.price_history.append(price)

        # start a new candle if needed
        if self._open is None:
            self._open = price
            self._high = price
            self._low = price
            self._candle_start_tick = current_tick

        self._high = max(self._high, price)
        self._low = min(self._low, price)
        self._close = price
        self._volume += quantity

        # close the candle when the window is complete
        if (current_tick - self._candle_start_tick + 1) >= self.candle_size:
            self._close_candle()

    def _close_candle(self):
        candle = Candle(
            open=self._open,
            high=self._high,
            low=self._low,
            close=self._close,
            volume=self._volume,
            tick=self._candle_start_tick,
        )
        self.candles.append(candle)

        # reset for next candle
        self._open = None
        self._high = None
        self._low = None
        self._close = None
        self._volume = 0

    @property
    def last_price(self) -> Optional[float]:
        if self.price_history:
            return self.price_history[-1]
        return None


# ---------------------------------------------------------------------------
# OrderBook
# ---------------------------------------------------------------------------

class OrderBook:
    """
    Core matching engine.

    Bids  → max-heap  (negate price so heapq, which is a min-heap, gives us
                        the highest bid first)
    Asks  → min-heap  (lowest ask first — natural min-heap behaviour)

    Each heap entry: (price, timestamp, order)
    Ties in price are broken by timestamp (earlier order wins).
    """

    def __init__(self, initial_price: float = 100.0, candle_size: int = 10):
        # (negated_price, timestamp, order) — max-heap via negation
        self._bids: list[tuple] = []
        # (price, timestamp, order) — min-heap
        self._asks: list[tuple] = []

        self.trade_log: list[Trade] = []
        self.ohlc = OHLCTracker(candle_size=candle_size)
        self.current_tick: int = 0
        self._last_price: float = initial_price
        self._seq: int = 0          # unique sequence counter — breaks heap ties

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    @property
    def best_bid(self) -> Optional[float]:
        """Highest price any buyer is willing to pay."""
        if self._bids:
            return -self._bids[0][0]   # un-negate
        return None

    @property
    def best_ask(self) -> Optional[float]:
        """Lowest price any seller is willing to accept."""
        if self._asks:
            return self._asks[0][0]
        return None

    @property
    def mid_price(self) -> float:
        """Middle of the spread. Falls back to last trade price."""
        if self.best_bid and self.best_ask:
            return (self.best_bid + self.best_ask) / 2
        return self._last_price

    @property
    def spread(self) -> Optional[float]:
        if self.best_bid and self.best_ask:
            return self.best_ask - self.best_bid
        return None

    def tick(self):
        """Advance the simulation clock by one tick."""
        self.current_tick += 1

    # ------------------------------------------------------------------
    # Order entry — the four public actions actors will call
    # ------------------------------------------------------------------

    def market_buy(self, actor_id: str, quantity: int) -> list[Trade]:
        """Buy immediately at the best available ask price(s)."""
        order = Order(
            actor_id=actor_id,
            side=Side.BID,
            order_type=OrderType.MARKET,
            quantity=quantity,
            timestamp=self.current_tick,
        )
        return self._fill_market_order(order)

    def market_sell(self, actor_id: str, quantity: int) -> list[Trade]:
        """Sell immediately at the best available bid price(s)."""
        order = Order(
            actor_id=actor_id,
            side=Side.ASK,
            order_type=OrderType.MARKET,
            quantity=quantity,
            timestamp=self.current_tick,
        )
        return self._fill_market_order(order)

    def limit_buy(self, actor_id: str, quantity: int, price: float) -> list[Trade]:
        """
        Place a buy limit order.
        Matches immediately against cheaper asks first;
        remainder rests in the book.
        """
        order = Order(
            actor_id=actor_id,
            side=Side.BID,
            order_type=OrderType.LIMIT,
            quantity=quantity,
            price=price,
            timestamp=self.current_tick,
        )
        return self._process_limit_order(order)

    def limit_sell(self, actor_id: str, quantity: int, price: float) -> list[Trade]:
        """
        Place a sell limit order.
        Matches immediately against higher bids first;
        remainder rests in the book.
        """
        order = Order(
            actor_id=actor_id,
            side=Side.ASK,
            order_type=OrderType.LIMIT,
            quantity=quantity,
            price=price,
            timestamp=self.current_tick,
        )
        return self._process_limit_order(order)

    # ------------------------------------------------------------------
    # Internal matching logic
    # ------------------------------------------------------------------

    def _fill_market_order(self, order: Order) -> list[Trade]:
        trades = []
        remaining = order.quantity

        if order.side == Side.BID:
            # buying → eat the asks
            while remaining > 0 and self._asks:
                ask_price, ask_ts, ask_order = self._asks[0]
                fill_qty = min(remaining, ask_order.quantity)
                trade = self._record_trade(order.actor_id, ask_order.actor_id,
                                           ask_price, fill_qty)
                trades.append(trade)
                remaining -= fill_qty
                ask_order.quantity -= fill_qty
                if ask_order.quantity == 0:
                    heapq.heappop(self._asks)

        else:
            # selling → eat the bids
            while remaining > 0 and self._bids:
                neg_price, bid_ts, bid_order = self._bids[0]
                bid_price = -neg_price
                fill_qty = min(remaining, bid_order.quantity)
                trade = self._record_trade(bid_order.actor_id, order.actor_id,
                                           bid_price, fill_qty)
                trades.append(trade)
                remaining -= fill_qty
                bid_order.quantity -= fill_qty
                if bid_order.quantity == 0:
                    heapq.heappop(self._bids)

        return trades

    def _process_limit_order(self, order: Order) -> list[Trade]:
        trades = []
        remaining = order.quantity

        if order.side == Side.BID:
            # try to match against asks that are <= our limit price
            while remaining > 0 and self._asks:
                ask_price, ask_ts, ask_order = self._asks[0]
                if ask_price > order.price:
                    break  # no match possible
                fill_qty = min(remaining, ask_order.quantity)
                trade = self._record_trade(order.actor_id, ask_order.actor_id,
                                           ask_price, fill_qty)
                trades.append(trade)
                remaining -= fill_qty
                ask_order.quantity -= fill_qty
                if ask_order.quantity == 0:
                    heapq.heappop(self._asks)
            if remaining > 0:
                order.quantity = remaining
                heapq.heappush(self._bids, (-order.price, self._seq, order))
                self._seq += 1

        else:  # ASK
            # try to match against bids that are >= our limit price
            while remaining > 0 and self._bids:
                neg_price, bid_ts, bid_order = self._bids[0]
                bid_price = -neg_price
                if bid_price < order.price:
                    break
                fill_qty = min(remaining, bid_order.quantity)
                trade = self._record_trade(bid_order.actor_id, order.actor_id,
                                           bid_price, fill_qty)
                trades.append(trade)
                remaining -= fill_qty
                bid_order.quantity -= fill_qty
                if bid_order.quantity == 0:
                    heapq.heappop(self._bids)
            if remaining > 0:
                order.quantity = remaining
                heapq.heappush(self._asks, (order.price, self._seq, order))
                self._seq += 1

        return trades

    def _record_trade(self, buyer_id: str, seller_id: str,
                      price: float, quantity: int) -> Trade:
        trade = Trade(
            buyer_id=buyer_id,
            seller_id=seller_id,
            price=price,
            quantity=quantity,
            timestamp=self.current_tick,
        )
        self.trade_log.append(trade)
        self.ohlc.record_trade(price, quantity, self.current_tick)
        self._last_price = price
        return trade

    # ------------------------------------------------------------------
    # Debug / display
    # ------------------------------------------------------------------

    def snapshot(self):
        """Print a human-readable view of the current book state."""
        print(f"\n{'='*45}")
        print(f"  OrderBook Snapshot  |  Tick {self.current_tick}")
        print(f"{'='*45}")
        print(f"  Best Bid : {self.best_bid}")
        print(f"  Best Ask : {self.best_ask}")
        print(f"  Mid Price: {self.mid_price:.2f}")
        print(f"  Spread   : {self.spread}")
        print(f"  Last Price: {self._last_price:.2f}")
        print(f"  Trades so far: {len(self.trade_log)}")
        if self.ohlc.candles:
            print(f"  Last Candle: {self.ohlc.candles[-1]}")
        print(f"{'='*45}\n")