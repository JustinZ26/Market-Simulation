import random
from abc import ABC, abstractmethod
from typing import Optional

from core.order import Order, Side
from core.orderbook import OrderBook


class BaseActor(ABC):
    """
    Abstract base class that every actor must inherit from.

    Rules:
    - Every actor gets a unique ID and a reference to the shared orderbook.
    - Every actor must implement act(), which is called once per tick.
    - Actors track their own position: cash and inventory (shares held).

    Cash and shares change in exactly one place: on_fill(). The order book calls
    it for every fill, no matter if this actor's order was waiting or arriving.
    """

    group = "other"         # trader group shown in the side panel
    _allow_short = False    # True = may sell shares it does not have
    _allow_debt = False     # True = may spend more cash than it has

    def __init__(self, actor_id: str, orderbook: OrderBook, initial_cash: float = 10_000.0,
                 initial_shares: int = 0, rng: Optional[random.Random] = None):
        self.actor_id    = actor_id
        self.orderbook   = orderbook
        self.cash        = initial_cash
        self.inventory   = initial_shares
        # the engine passes one shared random generator, so a seed repeats the whole market
        self.rng         = rng or random.Random()
        self.start_equity = initial_cash + initial_shares * orderbook.last_price
        self.trades_made = 0
        self.bought      = 0    # total shares bought and sold so far
        self.sold        = 0
        orderbook.register(actor_id, self)

    @abstractmethod
    def act(self):
        """
        Called once per simulation tick.
        The actor reads the orderbook state and decides what to do.
        Must be implemented by every subclass.
        """
        ...

    # ------------------------------------------------------------------
    # Bookkeeping
    # ------------------------------------------------------------------

    def on_fill(self, order: Order, price: float, quantity: int):
        """
        Called by the order book when (a part of) an order of this actor trades.
        Only update numbers here. Placing orders would disturb the running match.
        """
        if order.side is Side.BID:
            self.cash -= price * quantity
            self.inventory += quantity
            self.bought += quantity
        else:
            self.cash += price * quantity
            self.inventory -= quantity
            self.sold += quantity
        self.trades_made += 1

    @property
    def equity(self) -> float:
        """Cash plus what the shares are worth at the last price."""
        return self.cash + self.inventory * self.orderbook.last_price

    @property
    def pnl(self) -> float:
        return self.equity - self.start_equity

    def free_shares(self) -> int:
        """Shares that are not promised to a waiting sell order yet."""
        waiting = sum(o.quantity for o in self.orderbook.orders_of(self.actor_id)
                      if o.side is Side.ASK)
        return max(0, self.inventory - waiting)

    def free_cash(self) -> float:
        """Cash that is not promised to a waiting buy order yet."""
        waiting = sum(o.quantity * o.price for o in self.orderbook.orders_of(self.actor_id)
                      if o.side is Side.BID)
        return max(0.0, self.cash - waiting)

    # ------------------------------------------------------------------
    # Order wrappers. Use these, they check what the actor can afford.
    # ------------------------------------------------------------------

    def _buy_market(self, quantity: int):
        best = self.orderbook.best_ask
        if best is None:
            return []
        # 2% extra, because a market order can climb to higher prices
        quantity = self._affordable(quantity, best * 1.02)
        return self.orderbook.market_buy(self.actor_id, quantity) if quantity > 0 else []

    def _sell_market(self, quantity: int):
        quantity = self._sellable(quantity)
        return self.orderbook.market_sell(self.actor_id, quantity) if quantity > 0 else []

    def _buy_limit(self, quantity: int, price: float, life: Optional[int] = None):
        price = min(self._to_cents(price), self.orderbook.highest_price)
        quantity = self._affordable(quantity, price)
        if quantity <= 0:
            return []
        return self.orderbook.limit_buy(self.actor_id, quantity, price, life=life)

    def _sell_limit(self, quantity: int, price: float, life: Optional[int] = None):
        quantity = self._sellable(quantity)
        if quantity <= 0:
            return []
        price = max(self._to_cents(price), self.orderbook.lowest_price)
        return self.orderbook.limit_sell(self.actor_id, quantity, price, life=life)

    def _affordable(self, quantity: int, price: float) -> int:
        return quantity if self._allow_debt else min(quantity, int(self.free_cash() / price))

    def _sellable(self, quantity: int) -> int:
        return quantity if self._allow_short else min(quantity, self.free_shares())

    @staticmethod
    def _to_cents(price: float) -> float:
        return max(0.01, round(price, 2))

    # ------------------------------------------------------------------
    # Shared read helpers
    # ------------------------------------------------------------------

    @property
    def mid_price(self) -> float:
        return self.orderbook.mid_price

    @property
    def best_bid(self):
        return self.orderbook.best_bid

    @property
    def best_ask(self):
        return self.orderbook.best_ask

    def __repr__(self):
        return (
            f"{self.__class__.__name__}(id={self.actor_id} | "
            f"cash={self.cash:.2f} | inv={self.inventory})"
        )
