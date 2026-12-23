from typing import Optional

from actors.base_actor import BaseActor
from core.orderbook import OrderBook
from simulation.signals import MarketSignals


class TrendFollower(BaseActor):
    """
    Trend Follower: "the trend is your friend".

    Strategy:
    - Price rose clearly over the last while: hold shares.
    - Price fell clearly: go short (sell shares it does not have, buy back later).
    - No clear trend: close the position.
    - Always uses market orders, because it does not want to miss the move.

    They make moves go further than they should, and reverse harder when
    everybody closes at the same time.
    """

    group = "trend"
    _allow_short = True

    def __init__(
        self,
        actor_id: str,
        orderbook: OrderBook,
        initial_cash: float = 200_000.0,
        signals: Optional[MarketSignals] = None,
        activity_rate: float = 0.1,
        threshold: float = 0.005,       # ignore moves smaller than this
        position_size: int = 150,       # biggest position, long or short
        max_order_size: int = 30,
        wall_react_chance: float = 0.0,
        **kwargs,
    ):
        super().__init__(actor_id, orderbook, initial_cash, **kwargs)
        self.signals = signals or MarketSignals(orderbook)
        self.activity_rate = activity_rate
        # everyone has a slightly different idea of what a trend is
        self.threshold = threshold * self.rng.uniform(0.6, 1.6)
        self.position_size = position_size
        self.max_order_size = max_order_size
        self.wall_react_chance = wall_react_chance

    def act(self):
        if self.rng.random() > self.activity_rate * self.signals.activity:
            return
        change = self._wanted_position() - self.inventory
        if change == 0:
            return
        quantity = min(abs(change), self.rng.randint(1, self.max_order_size))
        if change > 0:
            self._buy_market(quantity)
        else:
            self._sell_market(quantity)

    def _wanted_position(self) -> int:
        signals = self.signals
        reacts = signals.wall_reaction and self.rng.random() < self.wall_react_chance
        if reacts and signals.breakout:
            return signals.breakout * self.position_size    # chase the break

        if abs(signals.trend) < self.threshold:
            return 0
        direction = 1 if signals.trend > 0 else -1
        if reacts and signals.walls["sell" if direction > 0 else "buy"]:
            return 0    # a wall blocks the way, better take the money and wait
        return direction * self.position_size
