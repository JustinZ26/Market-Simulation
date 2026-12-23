from actors.base_actor import BaseActor
from core.orderbook import OrderBook


class InformedTrader(BaseActor):
    """
    Informed Trader: the "smart money" that gives the price its direction.

    Strategy:
    - All informed traders look at the same hidden true value, but each one
      reads it with a personal error (bias), so they do not fully agree.
    - The more wrong the price is, the bigger the position they want. That can
      be a short position when the price is too high.
    - When the price is wrong they are in a hurry and take what is offered, but
      never at a price worse than their own idea of the value.
    - When they close a position they are patient and wait for a good price.

    `true_value` is any object with a `.value`.
    """

    group = "informed"
    _allow_short = True

    def __init__(
        self,
        actor_id: str,
        orderbook: OrderBook,
        true_value,
        initial_cash: float = 100_000.0,
        bias_size: float = 0.0,             # normal size of the personal error
        shares_per_percent: int = 1500,     # position wanted when the price is 1% wrong
        max_order_size: int = 60,
        max_inventory: int = 4000,
        activity_rate: float = 0.5,
        rethink_chance: float = 0.0,        # chance per tick to form a new opinion
        **kwargs,
    ):
        super().__init__(actor_id, orderbook, initial_cash, **kwargs)
        self.true_value = true_value
        self.bias_size = bias_size
        self.bias = self.rng.gauss(0, bias_size)
        self.shares_per_percent = shares_per_percent
        self.max_order_size = max_order_size
        self.max_inventory = max_inventory
        self.activity_rate = activity_rate
        self.rethink_chance = rethink_chance

    def act(self):
        if self.rng.random() > self.activity_rate:
            return
        if self.rng.random() < self.rethink_chance / self.activity_rate:
            self.bias = self.rng.gauss(0, self.bias_size)
        self.orderbook.cancel_all(self.actor_id)    # old plans are outdated

        mid = self.mid_price
        value = self.true_value.value * (1 + self.bias)
        gap = value / mid - 1       # positive = too cheap, negative = too expensive
        target = int(gap * 100 * self.shares_per_percent)
        target = max(-self.max_inventory, min(self.max_inventory, target))

        change = target - self.inventory
        quantity = min(abs(change), self.rng.randint(1, self.max_order_size))
        if quantity == 0 or self.best_bid is None or self.best_ask is None:
            return

        if change > 0:
            # in a hurry: accept a slightly higher price, but never above our own value
            hurry = gap > 0
            price = min(value, self.best_ask * 1.0005) if hurry else self.best_bid
            self._buy_limit(quantity, price, life=20)
        else:
            hurry = gap < 0
            price = max(value, self.best_bid * 0.9995) if hurry else self.best_ask
            self._sell_limit(quantity, price, life=20)
