import math
from typing import Optional

from actors.base_actor import BaseActor
from core.orderbook import OrderBook
from simulation.signals import MarketSignals


class RetailTrader(BaseActor):
    """
    Retail Trader: the noise, the FOMO and the panic.

    Strategy:
    - Mostly random, small orders.
    - FOMO and panic: after a strong move the crowd leans the same way, trades
      more often and is less patient (more market orders).
    - Likes round prices for waiting orders. When many of them do this, a wall
      forms at that price without any whale.
    - May react to big walls it sees (can be switched off in the signals).
    - Only spends cash and shares it really has.
    """

    group = "retail"

    def __init__(
        self,
        actor_id: str,
        orderbook: OrderBook,
        initial_cash: float = 5_000.0,
        signals: Optional[MarketSignals] = None,
        activity_rate: float = 0.3,     # chance of doing anything on a tick
        aggression: float = 0.5,        # 0.0 = only limit orders, 1.0 = only market orders
        max_order_size: int = 5,
        fomo: float = 0.15,             # how much a strong move changes the buy chance (0-0.5)
        momentum_scale: float = 0.004,  # a move of this size feels strong
        order_life: int = 40,
        round_chance: float = 0.0,      # chance that a waiting order goes to a round price
        round_step: float = 0.5,
        round_size_boost: int = 4,
        round_life: int = 2500,
        max_round_orders: int = 2,
        wall_react_chance: float = 0.0,
        **kwargs,
    ):
        super().__init__(actor_id, orderbook, initial_cash, **kwargs)
        self.signals = signals or MarketSignals(orderbook)
        self.activity_rate = activity_rate
        self.aggression = aggression
        self.max_order_size = max_order_size
        self.fomo = fomo
        self.momentum_scale = momentum_scale
        self.order_life = order_life
        self.round_chance = round_chance
        self.round_step = round_step
        self.round_size_boost = round_size_boost
        self.round_life = round_life
        self.max_round_orders = max_round_orders
        self.wall_react_chance = wall_react_chance

    def act(self):
        # from -1 (crash) to +1 (rally), 0 = nothing is happening
        mood = math.tanh(self.signals.momentum / self.momentum_scale)
        excitement = abs(mood)

        # retail traders aren't always watching, but big moves get their attention
        chance = self.activity_rate * self.signals.activity * (1 + excitement)
        if self.rng.random() > chance:
            return

        quantity = self.rng.randint(1, self.max_order_size)
        if (self.signals.wall_reaction and self.rng.random() < self.wall_react_chance
                and self._react_to_wall(quantity)):
            return

        buy = self.rng.random() < 0.5 + self.fomo * mood
        if self.rng.random() < self.aggression * (1 + excitement / 2):
            self._trade_now(buy, quantity)
        elif self.rng.random() < self.round_chance:
            self._wait_at_round_price(buy, quantity)
        else:
            self._wait_near_price(buy, quantity)

    def _trade_now(self, buy: bool, quantity: int):
        if buy:
            self._buy_market(quantity)
        else:
            self._sell_market(quantity)

    def _wait_near_price(self, buy: bool, quantity: int):
        distance = self.momentum_scale * self.rng.uniform(0.05, 1.0)
        if buy:
            self._buy_limit(quantity, self.mid_price * (1 - distance), self.order_life)
        else:
            self._sell_limit(quantity, self.mid_price * (1 + distance), self.order_life)

    def _wait_at_round_price(self, buy: bool, quantity: int):
        """ "I will buy at 99.50, I will sell at 101": this is how crowd walls form."""
        long_orders = [o for o in self.orderbook.orders_of(self.actor_id)
                       if o.expires_at - o.timestamp > self.order_life]
        if len(long_orders) >= self.max_round_orders:
            return

        step = self.round_step
        steps_away = self.rng.choice((0, 0, 1))     # mostly the nearest round price
        if buy:
            number = math.floor((self.mid_price - 0.02) / step) - steps_away
        else:
            number = math.ceil((self.mid_price + 0.02) / step) + steps_away
        if number <= 0:
            return
        quantity *= self.rng.randint(1, self.round_size_boost)
        life = int(self.round_life * self.rng.uniform(0.5, 1.5))
        if buy:
            self._buy_limit(quantity, number * step, life)
        else:
            self._sell_limit(quantity, number * step, life)

    def _react_to_wall(self, quantity: int) -> bool:
        """Returns True if the trader did something because of a wall."""
        if self.signals.breakout:
            # the wall is gone: jump on the move
            self._trade_now(self.signals.breakout > 0, quantity)
            return True

        walls = [w for w in self.signals.walls.values() if w is not None]
        if not walls:
            return False
        wall = min(walls, key=lambda w: abs(w.price - self.mid_price))
        # A buy wall feels like a floor: buy just above it, so the wall protects us.
        # A sell wall feels like a ceiling: sell just below it, to be first in line.
        if wall.side == "buy":
            self._buy_limit(quantity, wall.price + 0.01, self.order_life)
        else:
            self._sell_limit(quantity, wall.price - 0.01, self.order_life)
        return True
