import random
from actors.base_actor import BaseActor
from core.orderbook import OrderBook


class InformedTrader(BaseActor):
    """
    Informed Trader — the "smart money" that gives price direction.

    Strategy:
    - Has a private belief about what the asset is truly worth ("fair value").
    - Slowly accumulates a position when price is far from fair value.
    - Quietly uses limit orders to avoid tipping their hand (no big market orders).
    - Fair value drifts over time to simulate changing fundamentals.

    This is what creates TREND in the simulation. Without informed traders,
    price would just random walk forever and never go anywhere meaningful.

    Parameters:
        fair_value      — the informed trader's private estimate of true price
        conviction      — how aggressively they trade when there's a gap (0–1)
        value_drift     — how much fair_value shifts randomly each tick
                          (simulates new information arriving over time)
    """

    def __init__(
        self,
        actor_id: str,
        orderbook: OrderBook,
        initial_cash: float = 100_000.0,
        fair_value: float = 100.0,
        conviction: float = 0.4,
        value_drift: float = 0.05,
        max_order_size: int = 8,
        max_inventory: int = 200,   # hard cap — won't accumulate beyond this
        activity_rate: float = 0.5,
    ):
        super().__init__(actor_id, orderbook, initial_cash)
        self.fair_value    = fair_value
        self.conviction    = conviction
        self.value_drift   = value_drift
        self.max_order_size = max_order_size
        self.max_inventory = max_inventory
        self.activity_rate = activity_rate

    def act(self):
        # informed traders don't trade every tick — they're patient
        if random.random() > self.activity_rate:
            self._drift_fair_value()
            return

        mid = self.mid_price
        gap = self.fair_value - mid      # positive = underpriced, negative = overpriced

        # only trade if the gap is meaningful (> 0.1% of price)
        threshold = mid * 0.001
        if abs(gap) < threshold:
            self._drift_fair_value()
            return

        # size the order proportionally to how big the gap is
        scale = min(abs(gap) / mid * 20, 1.0)
        quantity = max(1, int(self.max_order_size * scale * self.conviction))

        if gap > 0 and self.cash > 0 and self.inventory < self.max_inventory:
            # underpriced → quietly buy with limit orders just above mid
            # never exceed max_inventory
            quantity = min(quantity, self.max_inventory - self.inventory)
            limit_price = round(mid + abs(gap) * 0.3, 2)
            self._buy_limit(quantity, limit_price)

        elif gap < 0 and self.inventory > 0:
            # overpriced → quietly sell with limit orders just below mid
            limit_price = round(mid - abs(gap) * 0.3, 2)
            self._sell_limit(quantity, limit_price)

        self._drift_fair_value()

    def _drift_fair_value(self):
        """
        Fair value shifts slightly each tick — simulates new information
        slowly changing the fundamental value of the asset.
        Uses a random walk with a tiny upward bias (like a growing company).
        """
        change = random.gauss(mu=0.01, sigma=self.value_drift)
        self.fair_value = round(self.fair_value + change, 4)