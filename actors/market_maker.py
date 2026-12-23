import math

from actors.base_actor import BaseActor
from core.order import Side
from core.orderbook import OrderBook


class MarketMaker(BaseActor):
    """
    Market Maker: the liquidity provider.

    Strategy:
    - Always offer to buy a bit below and sell a bit above its idea of the price,
      on several levels, and earn the difference (the spread).
    - Replace old quotes all the time, so they never go stale.
    - Learn from trades: if everybody buys from me, the price is probably too low,
      so move my price up. This is how other people's orders move the market.
    - "Inventory skew": with too many shares, quote a bit lower to get rid of them
      (and higher when short).
    """

    group = "maker"
    # makers have to keep quoting in every situation, so they may borrow both
    _allow_short = True
    _allow_debt = True

    def __init__(
        self,
        actor_id: str,
        orderbook: OrderBook,
        initial_cash: float = 50_000.0,
        spread: float = 0.10,       # half-spread on each side
        order_size: int = 10,       # shares at the best price
        max_inventory: int = 50,    # the quotes lean the most from here on
        levels: int = 1,            # price levels on each side
        level_step: float = 0.05,   # price distance between the first levels
        size_growth: float = 0.0,   # deeper levels are bigger by this share each
        impact: float = 0.0,        # price change per share traded against us
        lean: float = 1.0,          # biggest skew, counted in half-spreads
        fast_levels: int = 3,       # levels replaced every tick
        slow_refresh: int = 10,     # the other levels are replaced every so many ticks
        follow: float = 0.25,       # how fast we follow the market price (0-1)
        **kwargs,
    ):
        super().__init__(actor_id, orderbook, initial_cash, **kwargs)
        self.spread = spread
        self.order_size = order_size
        self.max_inventory = max_inventory
        self.impact = impact
        self.lean = lean
        self.slow_refresh = slow_refresh
        self.follow = follow

        # (distance, size) per level. The gaps grow with depth, so a few levels
        # cover the area close to the price and also reach far away from it.
        ladder = [(level_step * i * (1 + i / 4), order_size * (1 + size_growth * i))
                  for i in range(levels)]
        self._fast_ladder = ladder[:fast_levels]
        self._slow_ladder = ladder[fast_levels:]
        self._fast_ids: list[int] = []
        self._slow_ids: list[int] = []
        self._slow_center = 0.0
        self._next_slow = 0

        self.fair = orderbook.mid_price     # what we think the price should be
        self._net_bought = 0                # shares bought minus sold since the last act()

    def on_fill(self, order, price, quantity):
        super().on_fill(order, price, quantity)
        self._net_bought += quantity if order.side is Side.BID else -quantity

    def act(self):
        book = self.orderbook
        self.fair *= math.exp(-self.impact * self._net_bought)
        self._net_bought = 0
        self.fair += self.follow * (book.mid_price - self.fair)

        pressure = max(-1.0, min(1.0, self.inventory / self.max_inventory))
        center = self.fair - pressure * self.lean * self.spread
        half = self.spread * self.rng.uniform(0.7, 1.5)

        self._cancel(self._fast_ids)
        tick = book.current_tick
        slow_moved = abs(center - self._slow_center) > self.spread * 2
        if self._slow_ladder and (tick >= self._next_slow or slow_moved):
            self._cancel(self._slow_ids)
            self._quote(self._slow_ladder, center, half, self._slow_ids)
            self._slow_center = center
            self._next_slow = tick + self.slow_refresh
        self._quote(self._fast_ladder, center, half, self._fast_ids)

    def _cancel(self, ids: list[int]):
        for order_id in ids:
            self.orderbook.cancel(order_id)
        ids.clear()

    def _quote(self, ladder, center: float, half: float, ids: list[int]):
        book = self.orderbook
        # never cross the market: a maker waits for others to come
        highest_bid, lowest_ask = book.highest_price, book.lowest_price
        if book.best_ask is not None:
            highest_bid = min(highest_bid, book.best_ask - 0.01)
        if book.best_bid is not None:
            lowest_ask = max(lowest_ask, book.best_bid + 0.01)
        for distance, size in ladder:
            size = max(1, int(size * self.rng.uniform(0.6, 1.4)))
            bid = self._to_cents(min(center - half - distance, highest_bid))
            ask = self._to_cents(max(center + half + distance, lowest_ask))
            if bid < ask:
                ids.append(book.place_limit(self.actor_id, Side.BID, size, bid)[0].id)
                ids.append(book.place_limit(self.actor_id, Side.ASK, size, ask)[0].id)
