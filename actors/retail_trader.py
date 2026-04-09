import random
from actors.base_actor import BaseActor
from core.orderbook import OrderBook


class RetailTrader(BaseActor):
    """
    Retail Trader — the noise and chaos.

    Strategy:
    - Acts somewhat randomly, but with a few realistic biases:
        1. Momentum bias: tends to buy after price has been rising, sell after falling.
        2. Random spontaneous trades: sometimes just buys or sells for no reason.
        3. Panic selling: if sitting on a big loss, might dump the position.
    - Uses both market orders (impatient) and limit orders (patient).
    - Has a limited order size — retail traders don't move markets alone,
      but collectively they create the noise that makes price realistic.

    Parameters:
        activity_rate  — probability of doing anything at all on a given tick (0–1)
        momentum_window — how many past prices to look back at for trend detection
        aggression      — 0.0 = always uses limit orders, 1.0 = always market orders
    """

    def __init__(
        self,
        actor_id: str,
        orderbook: OrderBook,
        initial_cash: float = 5_000.0,
        activity_rate: float = 0.3,
        momentum_window: int = 5,
        aggression: float = 0.5,
        max_order_size: int = 5,
    ):
        super().__init__(actor_id, orderbook, initial_cash)
        self.activity_rate = activity_rate
        self.momentum_window = momentum_window
        self.aggression = aggression
        self.max_order_size = max_order_size

    def act(self):
        # skip this tick randomly — retail traders aren't always watching
        if random.random() > self.activity_rate:
            return

        quantity = random.randint(1, self.max_order_size)
        direction = self._decide_direction()

        if direction == "buy" and self.cash > 0:
            self._place_order("buy", quantity)
        elif direction == "sell" and self.inventory > 0:
            self._place_order("sell", quantity)

    def _decide_direction(self) -> str:
        """
        Look at recent price history and decide whether to buy or sell.
        - If price has been trending up  → lean toward buying  (FOMO)
        - If price has been trending down → lean toward selling (panic)
        - Otherwise → pure coin flip
        """
        history = self.orderbook.ohlc.price_history

        if len(history) >= self.momentum_window:
            recent = history[-self.momentum_window:]
            trend = recent[-1] - recent[0]     # positive = up, negative = down

            if trend > 0:
                # uptrend: 65% chance to buy
                return "buy" if random.random() < 0.65 else "sell"
            elif trend < 0:
                # downtrend: 65% chance to sell
                return "sell" if random.random() < 0.65 else "buy"

        # no trend data yet — pure random
        return random.choice(["buy", "sell"])

    def _place_order(self, direction: str, quantity: int):
        """Use market or limit order depending on aggression level."""
        use_market = random.random() < self.aggression
        mid = self.mid_price

        if direction == "buy":
            if use_market:
                self._buy_market(quantity)
            else:
                # limit buy slightly below mid — patient, waiting for a dip
                limit_price = round(mid * (1 - random.uniform(0.001, 0.005)), 2)
                self._buy_limit(quantity, limit_price)
        else:
            if use_market:
                self._sell_market(quantity)
            else:
                # limit sell slightly above mid — patient, waiting for a pop
                limit_price = round(mid * (1 + random.uniform(0.001, 0.005)), 2)
                self._sell_limit(quantity, limit_price)