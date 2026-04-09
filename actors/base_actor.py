from abc import ABC, abstractmethod
from core.orderbook import OrderBook


class BaseActor(ABC):
    """
    Abstract base class that every actor must inherit from.

    Rules:
    - Every actor gets a unique ID and a reference to the shared orderbook.
    - Every actor must implement act(), which is called once per tick.
    - Actors track their own position: cash and inventory (shares held).
    """

    def __init__(self, actor_id: str, orderbook: OrderBook, initial_cash: float = 10_000.0):
        self.actor_id = actor_id
        self.orderbook = orderbook
        self.cash = initial_cash
        self.inventory = 0          # number of shares currently held (can go negative = short)
        self.trades_made = 0        # lifetime trade count for this actor

    @abstractmethod
    def act(self):
        """
        Called once per simulation tick.
        The actor reads the orderbook state and decides what to do.
        Must be implemented by every subclass.
        """
        ...

    # ------------------------------------------------------------------
    # Convenience wrappers — actors call these instead of the raw book
    # methods so inventory and cash stay accurate automatically.
    # ------------------------------------------------------------------

    def _buy_market(self, quantity: int):
        trades = self.orderbook.market_buy(self.actor_id, quantity)
        for t in trades:
            self.cash -= t.price * t.quantity
            self.inventory += t.quantity
            self.trades_made += 1
        return trades

    def _sell_market(self, quantity: int):
        trades = self.orderbook.market_sell(self.actor_id, quantity)
        for t in trades:
            self.cash += t.price * t.quantity
            self.inventory -= t.quantity
            self.trades_made += 1
        return trades

    def _buy_limit(self, quantity: int, price: float):
        trades = self.orderbook.limit_buy(self.actor_id, quantity, price)
        for t in trades:
            self.cash -= t.price * t.quantity
            self.inventory += t.quantity
            self.trades_made += 1
        return trades

    def _sell_limit(self, quantity: int, price: float):
        trades = self.orderbook.limit_sell(self.actor_id, quantity, price)
        for t in trades:
            self.cash += t.price * t.quantity
            self.inventory -= t.quantity
            self.trades_made += 1
        return trades

    # ------------------------------------------------------------------
    # Shared read helpers — safe ways to look at the book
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