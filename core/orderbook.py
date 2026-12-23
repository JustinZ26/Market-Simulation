import math
from bisect import bisect_left, insort
from collections import OrderedDict
from typing import Optional

from core.candles import Candle, OHLCTracker, trim
from core.order import Order, Trade, Side, OrderType


class PriceLevel:
    """All orders waiting at one price. The oldest order is first in line."""
    __slots__ = ("orders", "visible")

    def __init__(self):
        self.orders: OrderedDict[int, Order] = OrderedDict()
        self.visible = 0    # total size others can see, kept up to date


class BookSide:
    """The waiting buy orders, or the waiting sell orders."""

    def __init__(self, side: Side):
        self.side = side
        self.levels: dict[float, PriceLevel] = {}
        self.prices: list[float] = []   # sorted low to high, only prices with orders

    @property
    def best(self) -> Optional[float]:
        if not self.prices:
            return None
        return self.prices[-1] if self.side is Side.BID else self.prices[0]

    def add(self, order: Order):
        level = self.levels.get(order.price)
        if level is None:
            level = self.levels[order.price] = PriceLevel()
            insort(self.prices, order.price)
        level.orders[order.id] = order
        level.visible += order.visible

    def remove(self, order: Order):
        level = self.levels[order.price]
        del level.orders[order.id]
        level.visible -= order.visible
        if not level.orders:
            del self.levels[order.price]
            del self.prices[bisect_left(self.prices, order.price)]

    def depth(self) -> list[tuple[float, int]]:
        prices = reversed(self.prices) if self.side is Side.BID else self.prices
        return [(p, self.levels[p].visible) for p in prices]


class OrderBook:
    """
    Core matching engine.

    Best price goes first. At the same price, the oldest order goes first.
    The book knows nothing about how traders think. It only tells the owner
    of an order when that order was (partly) filled, see register().
    """

    def __init__(self, initial_price: float = 100.0, candle_size: int = 10,
                 max_trades: int = 20_000, max_prices: int = 5_000,
                 max_candles: int = 100_000, max_distance: Optional[float] = None):
        """
        max_distance: how far any trade may be from the price at the start of the tick, as a
        fraction. Quotes further away do not count for mid_price. None = no limit.
        """
        self._bids = BookSide(Side.BID)
        self._asks = BookSide(Side.ASK)
        self._orders: dict[int, Order] = {}                 # every waiting order by id
        self._by_actor: dict[str, dict[int, Order]] = {}    # the same orders per owner
        self._expiring: dict[int, list[int]] = {}           # tick -> order ids that end there
        self._owners: dict[str, object] = {}

        self.max_trades = max_trades
        self.max_distance = max_distance
        self.trade_log: list[Trade] = []    # newest trades only, see trades_since()
        self.trade_count = 0                # all trades ever, also the last trade id
        self.ohlc = OHLCTracker(candle_size, initial_price, max_candles, max_prices)
        self.current_tick: int = 0
        self._tick_open = False
        self._last_price: float = initial_price
        self._next_order_id = 1
        self.lowest_price = 0.0         # trades must stay inside this range until the tick ends
        self.highest_price = math.inf
        self._set_price_range()

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    @property
    def last_price(self) -> float:
        """Price of the newest trade (the start price before the first trade)."""
        return self._last_price

    @property
    def best_bid(self) -> Optional[float]:
        """Highest price any buyer is willing to pay."""
        return self._bids.best

    @property
    def best_ask(self) -> Optional[float]:
        """Lowest price any seller is willing to accept."""
        return self._asks.best

    @property
    def mid_price(self) -> float:
        """
        Middle of the spread. Falls back to the last trade price if a side is empty,
        or if its best quote is so far away that it says nothing about the price.
        """
        bid, ask = self._bids.best, self._asks.best
        if (bid is not None and ask is not None
                and bid >= self.lowest_price and ask <= self.highest_price):
            return (bid + ask) / 2
        return self._last_price

    def market_limit(self, side: Side) -> float:
        """The worst price an order on this side can trade at right now."""
        return self.highest_price if side is Side.BID else self.lowest_price

    def _set_price_range(self):
        """
        Decide how far the price may move until the end of the next tick. The range does not
        follow the trades, or someone could climb it step by step while the market is paused.
        """
        if self.max_distance is None:
            return
        # The last trade can be old news: if somebody sells for less than that and nobody
        # wants it, the price is really lower. Without this, such an order could end up
        # outside the range and block all buying.
        price = self._last_price
        if self.best_ask is not None:
            price = min(price, self.best_ask)
        if self.best_bid is not None:
            price = max(price, self.best_bid)
        # whole cents, and always at least one cent of room
        low = math.ceil(round(price * (1 - self.max_distance) * 100, 6)) / 100
        high = math.floor(round(price * (1 + self.max_distance) * 100, 6)) / 100
        self.lowest_price = max(0.01, min(low, round(price - 0.01, 2)))
        self.highest_price = max(high, round(price + 0.01, 2))

    @property
    def trade_tick(self) -> int:
        """The tick a trade belongs to right now. Between two ticks (market paused) it is the next one."""
        return self.current_tick if self._tick_open else self.current_tick + 1

    @property
    def spread(self) -> Optional[float]:
        bid, ask = self._bids.best, self._asks.best
        if bid is not None and ask is not None:
            return ask - bid
        return None

    def depth(self) -> dict:
        """Visible shares per price, best price first. Hidden iceberg size is not included."""
        return {"bids": self._bids.depth(), "asks": self._asks.depth()}

    def level_orders(self, side: Side, price: float) -> list[Order]:
        """The orders waiting at one price, first in line first."""
        level = self._side(side).levels.get(price)
        return list(level.orders.values()) if level else []

    def get_order(self, order_id: int) -> Optional[Order]:
        """A waiting order, or None if it was filled, cancelled or expired."""
        return self._orders.get(order_id)

    def orders_of(self, actor_id: str) -> list[Order]:
        """All waiting orders of one actor, oldest first."""
        return list(self._by_actor.get(actor_id, {}).values())

    def trades_since(self, trade_id: int) -> list[Trade]:
        """Trades newer than trade_id, oldest first (as far back as the log goes)."""
        new = self.trade_count - trade_id
        if new <= 0:
            return []
        return self.trade_log[-new:]

    def register(self, actor_id: str, owner):
        """owner.on_fill(order, price, quantity) is called for every fill of this actor."""
        self._owners[actor_id] = owner

    # ------------------------------------------------------------------
    # Clock
    # ------------------------------------------------------------------

    def tick(self):
        """Start the next tick: remove expired orders and open a candle if needed."""
        if self._tick_open:
            self.end_tick()
        self.current_tick += 1
        self._tick_open = True
        for order_id in self._expiring.pop(self.current_tick, ()):
            self.cancel(order_id)
        self.ohlc.begin_tick(self.current_tick)

    def end_tick(self):
        """Finish the tick. This closes the candle when its window is complete."""
        if self._tick_open:
            self._tick_open = False
            self._set_price_range()
            self.ohlc.end_tick(self.current_tick)

    # ------------------------------------------------------------------
    # Order entry
    # ------------------------------------------------------------------

    def market_buy(self, actor_id: str, quantity: int) -> list[Trade]:
        """Buy immediately at the best available ask price(s)."""
        return self.place_market(actor_id, Side.BID, quantity)

    def market_sell(self, actor_id: str, quantity: int) -> list[Trade]:
        """Sell immediately at the best available bid price(s)."""
        return self.place_market(actor_id, Side.ASK, quantity)

    def limit_buy(self, actor_id: str, quantity: int, price: float, **options) -> list[Trade]:
        """Buy at `price` or cheaper. What is not filled now waits in the book."""
        return self.place_limit(actor_id, Side.BID, quantity, price, **options)[1]

    def limit_sell(self, actor_id: str, quantity: int, price: float, **options) -> list[Trade]:
        """Sell at `price` or higher. What is not filled now waits in the book."""
        return self.place_limit(actor_id, Side.ASK, quantity, price, **options)[1]

    def place_market(self, actor_id: str, side: Side, quantity: int) -> list[Trade]:
        """
        Fill what is possible right now inside the price range of this tick. The rest is
        dropped, never left waiting.
        """
        self._check_quantity(quantity)
        order = Order(actor_id, side, OrderType.MARKET, quantity,
                      timestamp=self.current_tick, id=self._new_id())
        return self._match(order)

    def place_limit(self, actor_id: str, side: Side, quantity: int, price: float,
                    life: Optional[int] = None,
                    display: Optional[int] = None) -> tuple[Order, list[Trade]]:
        """
        life    : ticks until the order expires, None = waits until cancelled
        display : makes it an iceberg, only this many shares are shown at a time
        Returns the order (look at .quantity for what is left) and its instant trades.
        """
        self._check_quantity(quantity)
        price = round(price, 2)
        if not price > 0:
            raise ValueError("The price must be above zero.")
        # Such an order could trade outside the range, or wait there and block everybody.
        if side is Side.BID and price > self.highest_price:
            raise ValueError(f"A buy order can be at most {self.highest_price:.2f} right now, "
                             f"because that is as far as the price can move in one moment.")
        if side is Side.ASK and price < self.lowest_price:
            raise ValueError(f"A sell order must be at least {self.lowest_price:.2f} right now, "
                             f"because that is as far as the price can move in one moment.")
        if display is not None:
            self._check_quantity(display)

        order = Order(actor_id, side, OrderType.LIMIT, quantity, price,
                      timestamp=self.current_tick, id=self._new_id(), display=display)
        trades = self._match(order)
        if order.quantity > 0:
            order.visible = self._slice(order)
            self._side(side).add(order)
            self._orders[order.id] = order
            self._by_actor.setdefault(actor_id, {})[order.id] = order
            if life is not None:
                order.expires_at = self.current_tick + max(1, life)
                self._expiring.setdefault(order.expires_at, []).append(order.id)
        return order, trades

    def cancel(self, order_id: int) -> bool:
        """Remove a waiting order. Returns False if it is already gone."""
        order = self._orders.pop(order_id, None)
        if order is None:
            return False
        del self._by_actor[order.actor_id][order_id]
        self._side(order.side).remove(order)
        return True

    def cancel_all(self, actor_id: str) -> int:
        """Remove all waiting orders of one actor. Returns how many there were."""
        orders = self.orders_of(actor_id)
        for order in orders:
            self.cancel(order.id)
        return len(orders)

    # ------------------------------------------------------------------
    # Internal matching logic
    # ------------------------------------------------------------------

    def _match(self, order: Order) -> list[Trade]:
        """Trade an incoming order against the other side until it is done or too expensive."""
        trades = []
        buying = order.side is Side.BID
        other = self._asks if buying else self._bids
        worst = order.price if order.order_type is OrderType.LIMIT else self.market_limit(order.side)

        while order.quantity > 0 and other.prices:
            price = other.best
            if price > worst if buying else price < worst:
                break
            level = other.levels[price]
            resting = next(iter(level.orders.values()))

            if resting.actor_id == order.actor_id:
                # nobody may trade with themselves, so the older order is removed
                self.cancel(resting.id)
                continue

            quantity = min(order.quantity, resting.visible)
            order.quantity -= quantity
            resting.quantity -= quantity
            resting.visible -= quantity
            level.visible -= quantity

            if resting.quantity == 0:
                self.cancel(resting.id)
            elif resting.visible == 0:
                # iceberg: show the next slice, but it has to queue again at the back
                resting.visible = self._slice(resting)
                level.visible += resting.visible
                level.orders.move_to_end(resting.id)

            trades.append(self._record_trade(order, resting, price, quantity))
        return trades

    def _record_trade(self, taker: Order, maker: Order, price: float, quantity: int) -> Trade:
        buyer, seller = (taker, maker) if taker.side is Side.BID else (maker, taker)
        tick = self.trade_tick
        self.trade_count += 1
        trade = Trade(buyer.actor_id, seller.actor_id, price, quantity, tick,
                      self.trade_count, "buy" if buyer is taker else "sell")
        self.trade_log.append(trade)
        trim(self.trade_log, self.max_trades)
        self._last_price = price
        self.ohlc.record_trade(price, quantity, tick)

        # tell both owners, so their cash and shares are right immediately
        for order in (taker, maker):
            owner = self._owners.get(order.actor_id)
            if owner is not None:
                owner.on_fill(order, price, quantity)
        return trade

    def _side(self, side: Side) -> BookSide:
        return self._bids if side is Side.BID else self._asks

    def _new_id(self) -> int:
        self._next_order_id += 1
        return self._next_order_id - 1

    @staticmethod
    def _slice(order: Order) -> int:
        return min(order.quantity, order.display) if order.display else order.quantity

    @staticmethod
    def _check_quantity(quantity: int):
        if not quantity > 0:
            raise ValueError("The quantity must be above zero.")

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
        print(f"  Trades so far: {self.trade_count}")
        if self.ohlc.candles:
            print(f"  Last Candle: {self.ohlc.candles[-1]}")
        print(f"{'='*45}\n")
