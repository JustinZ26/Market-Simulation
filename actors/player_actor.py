from typing import Callable, Optional

from actors.base_actor import BaseActor
from core.order import Side
from core.orderbook import OrderBook


class PlayerActor(BaseActor):
    """
    The human player. It never acts by itself, it only passes on the orders of
    the player to the same order book everybody uses.

    The rule: no order is accepted if, in the worst case, the position would be
    worth more than the player's equity (times max_leverage).

    A position that loses too much is closed by force, like a real broker does it.
    This is a margin call, see check_margin().
    """

    group = "player"
    # the checks below are stricter than the general ones, so those are off
    _allow_short = True
    _allow_debt = True

    def __init__(self, actor_id: str, orderbook: OrderBook, initial_cash: float = 10_000.0,
                 max_leverage: float = 1.0, margin_call_level: float = 0.0, emit: Optional[Callable] = None, **kwargs):
        super().__init__(actor_id, orderbook, initial_cash, **kwargs)
        self.max_leverage = max_leverage
        self.margin_call_level = margin_call_level
        self._margin_call = False   # True while the broker is closing the position
        self.emit = emit or (lambda *args: None)
        self.average_price: Optional[float] = None  # what the current position cost per share
        self.realized_pnl = 0.0                     # profit of the parts already closed
        self._new_fills: dict[Side, list] = {}

    def act(self):
        pass

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------

    def place_order(self, side: str, order_type: str, quantity: int,
                    price: Optional[float] = None):
        if self._margin_call and self.inventory:
            raise ValueError("Margin call: your position is being closed. You can trade again after that.")
        book_side = Side.BID if side == "buy" else Side.ASK
        if order_type == "market":
            price = self._worst_market_price(book_side, quantity)
        self._check_can_afford(book_side, quantity, price)
        if order_type == "market":
            self._trade_now(book_side, quantity)
        else:
            self.orderbook.place_limit(self.actor_id, book_side, quantity, price)
            self.report_fills()

    def _trade_now(self, side: Side, quantity: int):
        trades = self.orderbook.place_market(self.actor_id, side, quantity)
        done = sum(t.quantity for t in trades)
        self.report_fills(side, f" (wanted {quantity:,}, but nobody else was close enough to the price)"
                          if done < quantity else "")

    def close_position(self):
        """
        Go back to zero shares with a market order. Waiting orders on the closing side
        are cancelled first: they would do the same job, and together it would be too much.
        """
        if self.inventory == 0:
            raise ValueError("You have no position to close.")
        side = Side.ASK if self.inventory > 0 else Side.BID
        quantity = abs(self.inventory)
        self._worst_market_price(side, quantity)    # refuses before anything is cancelled
        for order in self.orderbook.orders_of(self.actor_id):
            if order.side is side:
                self.orderbook.cancel(order.id)
        self._trade_now(side, quantity)

    def check_margin(self):
        """
        Called at the end of every tick. If the equity is too small compared with the value
        of the position, close it before the account falls below zero. When too few others
        want to trade, the rest follows in the next ticks, even if the price comes back.
        """
        if self.inventory == 0:
            self._margin_call = False
            return
        if not self._margin_call:
            value = abs(self.inventory) * self.orderbook.last_price
            if self.equity >= value * self.margin_call_level:
                return
            self._margin_call = True
            kind = "long" if self.inventory > 0 else "short"
            self.emit("margin", None, self.orderbook.last_price, abs(self.inventory),
                      f"Margin call! Your {kind} position lost too much, so your open orders are "
                      f"cancelled and the position is closed")
        self.orderbook.cancel_all(self.actor_id)
        self._trade_now(Side.ASK if self.inventory > 0 else Side.BID, abs(self.inventory))
        if self.inventory == 0:
            self._margin_call = False

    def cancel_order(self, order_id: int):
        order = self.orderbook.get_order(order_id)
        if order is None or order.actor_id != self.actor_id:
            raise ValueError("That order is no longer open.")
        self.orderbook.cancel(order_id)

    def _worst_market_price(self, side: Side, quantity: int) -> float:
        """
        Average price if the order trades through the visible book right now. The player's
        own orders do not count, because nobody can trade with themselves.
        """
        worst = self.orderbook.market_limit(side)
        if side is Side.BID:
            levels = [level for level in self.orderbook.depth()["asks"] if level[0] <= worst]
        else:
            levels = [level for level in self.orderbook.depth()["bids"] if level[0] >= worst]
        own = {}
        for order in self.orderbook.orders_of(self.actor_id):
            if order.side is not side:
                own[order.price] = own.get(order.price, 0) + order.visible
        levels = [(price, size - own.get(price, 0)) for price, size in levels if size > own.get(price, 0)]
        if not levels:
            raise ValueError("There is nobody to trade with close enough to the price. "
                             "If the market is paused, press play first.")
        left, total = quantity, 0.0
        for price, size in levels:
            part = min(left, size)
            total += part * price
            left -= part
            if left == 0:
                break
        return total / (quantity - left)

    def _check_can_afford(self, side: Side, quantity: int, price: float):
        """
        Pretend that all open orders on this side are filled as well. If they are
        all accepted one by one without this, their sum could be far too big.
        """
        last = self.orderbook.last_price
        waiting = [o for o in self.orderbook.orders_of(self.actor_id) if o.side is side]
        shares = sum(o.quantity for o in waiting) + quantity
        limit = max(0.0, self.equity) * self.max_leverage

        if side is Side.BID:
            if self.inventory + shares <= 0:
                return      # only buys back shares that were sold short
            value = self.inventory * last + sum(o.quantity * o.price for o in waiting)
            value += quantity * price
        else:
            if self.inventory - shares >= 0:
                return      # only sells shares the player has
            value = -self.inventory * last + sum(o.quantity * max(o.price, last) for o in waiting)
            value += quantity * max(price, last)

        # half a cent of room for rounding errors
        if value > limit + 0.005:
            kind = "position" if side is Side.BID else "short position"
            extra = " together with your open orders" if waiting else ""
            raise ValueError(f"That is too big: your {kind} could reach ${value:,.0f}{extra}, "
                             f"but your limit is ${limit:,.0f}.")

    # ------------------------------------------------------------------
    # Profit and loss
    # ------------------------------------------------------------------

    def on_fill(self, order, price, quantity):
        before = self.inventory
        super().on_fill(order, price, quantity)
        change = quantity if order.side is Side.BID else -quantity

        if before * change >= 0:
            # the position grows: mix the new price into the average
            old_cost = abs(before) * (self.average_price or 0.0)
            self.average_price = (old_cost + quantity * price) / abs(self.inventory)
        else:
            # the position shrinks: this part of the profit is now real
            closed = min(quantity, abs(before))
            direction = 1 if before > 0 else -1
            self.realized_pnl += closed * (price - self.average_price) * direction
            if self.inventory == 0:
                self.average_price = None
            elif self.inventory * before < 0:
                self.average_price = price      # went through zero to the other side
        self._new_fills.setdefault(order.side, []).append((price, quantity))

    def report_fills(self, noted_side: Optional[Side] = None, note: str = ""):
        """One event per side, even if the order traded with many small orders. The note is added to one side."""
        for side, fills in self._new_fills.items():
            size = sum(q for _, q in fills)
            average = sum(p * q for p, q in fills) / size
            name, verb = ("buy", "bought") if side is Side.BID else ("sell", "sold")
            self.emit("player", name, round(average, 4), size,
                      f"You {verb} {size:,} at {average:.2f}{note if side is noted_side else ''}")
        self._new_fills.clear()

    def state(self) -> dict:
        """The "player" part of a frame, see docs/ARCHITECTURE.md."""
        last = self.orderbook.last_price
        unrealized = 0.0
        if self.inventory:
            unrealized = self.inventory * (last - self.average_price)
        return {
            "cash": round(self.cash, 2),
            "position": self.inventory,
            "avgPrice": None if self.average_price is None else round(self.average_price, 4),
            "equity": round(self.start_equity + self.realized_pnl + unrealized, 2),
            "unrealizedPnl": round(unrealized, 2),
            "realizedPnl": round(self.realized_pnl, 2),
            "startCash": self.start_equity,
            "orders": [
                {"id": o.id, "side": "buy" if o.side is Side.BID else "sell", "price": o.price,
                 "quantity": o.original_quantity, "remaining": o.quantity}
                for o in self.orderbook.orders_of(self.actor_id)
            ],
        }
