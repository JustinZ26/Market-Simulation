from abc import ABC, abstractmethod
from core.orderbook import OrderBook


class BaseActor(ABC):
    """
    Abstract base class that every actor must inherit from.

    Rules:
    - Every actor gets a unique ID and a reference to the shared orderbook.
    - Every actor must implement act(), which is called once per tick.
    - Actors track their own position: cash and inventory (shares held).

    Two kinds of fills:
    - Active fill  — this actor placed the order that triggered the match.
                     Handled inside the _buy/_sell wrappers below.
    - Passive fill — someone ELSE's order hit a resting limit order THIS actor
                     previously placed. The engine calls sync_passive_fills()
                     once per tick to catch these.
    """

    def __init__(self, actor_id: str, orderbook: OrderBook, initial_cash: float = 10_000.0):
        self.actor_id    = actor_id
        self.orderbook   = orderbook
        self.cash        = initial_cash
        self.inventory   = 0
        self.trades_made = 0
        self._last_seen_trade_idx = 0   # up to here we've already processed
        self._active_trade_indices = set()  # indices of trades placed actively this tick
        self._allow_short = False   # subclasses can set True to allow posting asks without inventory

    @abstractmethod
    def act(self):
        """
        Called once per simulation tick.
        The actor reads the orderbook state and decides what to do.
        Must be implemented by every subclass.
        """
        ...

    # ------------------------------------------------------------------
    # Passive fill sync — called by the engine every tick AFTER all actors act.
    # Scans new entries in the trade log and updates cash/inventory for any
    # trade where this actor was the passive (resting) side.
    # ------------------------------------------------------------------

    def sync_passive_fills(self):
        """
        Called by the engine at end of each tick.
        Scans newly added trades and updates cash/inventory for any
        where this actor was the passive (resting) side.
        """
        trade_log = self.orderbook.trade_log
        for idx in range(self._last_seen_trade_idx, len(trade_log)):
            if idx in self._active_trade_indices:
                continue   # already counted when we placed the active order
            trade = trade_log[idx]
            if trade.seller_id == self.actor_id:
                self.cash      += trade.price * trade.quantity
                self.inventory -= trade.quantity
                self.trades_made += 1
            elif trade.buyer_id == self.actor_id:
                self.cash      -= trade.price * trade.quantity
                self.inventory += trade.quantity
                self.trades_made += 1
        self._last_seen_trade_idx = len(trade_log)
        self._active_trade_indices.clear()

    def _record_active(self, trades):
        """Mark trades as active so sync_passive_fills skips them."""
        log = self.orderbook.trade_log
        n = len(log)
        # the trades just added are at the tail of the log
        for i, _ in enumerate(trades):
            self._active_trade_indices.add(n - len(trades) + i)

    # ------------------------------------------------------------------
    # Active order wrappers
    # ------------------------------------------------------------------

    def _buy_market(self, quantity: int):
        if self.cash <= 0:
            return []
        trades = self.orderbook.market_buy(self.actor_id, quantity)
        self._record_active(trades)
        for t in trades:
            self.cash      -= t.price * t.quantity
            self.inventory += t.quantity
            self.trades_made += 1
        return trades

    def _sell_market(self, quantity: int):
        qty = min(quantity, max(self.inventory, 0))
        if qty <= 0:
            return []
        trades = self.orderbook.market_sell(self.actor_id, qty)
        self._record_active(trades)
        for t in trades:
            self.cash      += t.price * t.quantity
            self.inventory -= t.quantity
            self.trades_made += 1
        return trades

    def _buy_limit(self, quantity: int, price: float):
        if self.cash <= 0:
            return []
        trades = self.orderbook.limit_buy(self.actor_id, quantity, price)
        self._record_active(trades)
        for t in trades:
            self.cash      -= t.price * t.quantity
            self.inventory += t.quantity
            self.trades_made += 1
        return trades

    def _sell_limit(self, quantity: int, price: float):
        if self.inventory <= 0 and not self._allow_short:
            return []
        trades = self.orderbook.limit_sell(self.actor_id, quantity, price)
        self._record_active(trades)
        for t in trades:
            self.cash      += t.price * t.quantity
            self.inventory -= t.quantity
            self.trades_made += 1
        return trades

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