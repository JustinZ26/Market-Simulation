# from actors.base_actor import BaseActor
from actors.base_actor import BaseActor
from core.orderbook import OrderBook


class MarketMaker(BaseActor):
    """
    Market Maker — the liquidity provider.

    Strategy:
    - Every tick, post a bid just BELOW mid-price and an ask just ABOVE it.
    - Earn the spread on every round trip.
    - If inventory drifts too far in one direction (too many shares or too short),
      skew the quotes to nudge it back toward zero.

    This is called "inventory skew" — a real technique used by actual market makers.
    """

    def __init__(
        self,
        actor_id: str,
        orderbook: OrderBook,
        initial_cash: float = 50_000.0,
        spread: float = 0.10,       # half-spread on each side
        order_size: int = 10,       # shares per quote
        max_inventory: int = 50,    # skew kicks in beyond this
    ):
        super().__init__(actor_id, orderbook, initial_cash)
        self._allow_short = True    # market makers can post asks without holding inventory
        self.spread = spread
        self.order_size = order_size
        self.max_inventory = max_inventory

    def act(self):
        mid = self.mid_price
        if mid is None:
            return

        # --- inventory skew ---
        # if we're holding too many shares, push our quotes down slightly
        # to attract sellers and discourage buyers (and vice versa).
        skew = 0.0
        if abs(self.inventory) > self.max_inventory:
            # skew proportional to how far over the limit we are
            skew = (self.inventory / self.max_inventory) * self.spread

        bid_price = round(mid - self.spread - skew, 2)
        ask_price = round(mid + self.spread - skew, 2)

        # safety: never post a crossed market (bid >= ask)
        if bid_price >= ask_price:
            return

        self._buy_limit(self.order_size, bid_price)
        self._sell_limit(self.order_size, ask_price)