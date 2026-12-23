from dataclasses import dataclass
from typing import Callable, Optional

from actors.base_actor import BaseActor
from core.order import Side
from core.orderbook import OrderBook


@dataclass(slots=True)
class Plan:
    """Something a whale is busy with. It can take minutes."""
    kind: str               # "wall", "spoof", "iceberg" or "split"
    side: str               # "buy" or "sell"
    size: int
    price: Optional[float]
    ends_at: int            # tick at which the whale gives up
    order_id: int = 0
    left: int = 0           # shares not traded yet
    spent: float = 0.0      # money traded so far, for the average price
    escape: float = 0.0     # spoof: cancel when the price is this close
    next_piece: int = 0     # split: tick of the next small order


class WhaleTrader(BaseActor):
    """
    Whale: one trader with so much money that its orders move the market.

    Real whales mostly hide, because everybody trades against a big order they
    can see. The behaviours:
    - split   : cut a big order into many small ones, spread over time
    - iceberg : a big waiting order that only shows a small slice
    - wall    : a big waiting order that everybody can see
    - spoof   : a fake wall, only there to scare people. It is cancelled before
                it trades. This is illegal in real markets, but it happens.
    - market  : buy or sell as much as possible right now

    Whales either act on their own (see `every`) or are told what to do through
    start(), which the whale buttons use.

    With a `trade_back_rate`, a whale that has nothing to do slowly closes its
    position. The button whales need this: otherwise every click would add to
    their position forever, until nobody is left to pull the price back.
    """

    group = "whale"
    _allow_short = True
    _allow_debt = True      # deep pockets

    def __init__(
        self,
        actor_id: str,
        orderbook: OrderBook,
        initial_cash: float = 20_000_000.0,
        emit: Optional[Callable] = None,        # emit(kind, side, price, size, text)
        every: Optional[dict] = None,           # {"wall": 1800, ...} average ticks between actions
        order_size: int = 2500,
        wall_size: int = 5000,
        wall_distance: float = 0.008,
        max_position: int = 10_000,
        wall_life: int = 3000,
        spoof_life: int = 900,
        spoof_escape: float = 0.0015,
        split_parts: int = 50,
        split_gap: int = 10,
        iceberg_parts: int = 20,
        iceberg_life: int = 3000,
        trade_back_rate: float = 0.0,   # share of the position closed per tick, 0 = never
        trade_back_min: int = 2,        # but at least this many shares per tick
        rest_ticks: int = 300,          # wait this long after the last action
        **kwargs,
    ):
        super().__init__(actor_id, orderbook, initial_cash, **kwargs)
        self.emit = emit or (lambda *args: None)
        self.every = every or {}
        self.action_chance = sum(1 / ticks for ticks in self.every.values())
        self.order_size = order_size
        self.wall_size = wall_size
        self.wall_distance = wall_distance
        self.max_position = max_position
        self.wall_life = wall_life
        self.spoof_life = spoof_life
        self.spoof_escape = spoof_escape
        self.split_parts = split_parts
        self.split_gap = split_gap
        self.iceberg_parts = iceberg_parts
        self.iceberg_life = iceberg_life
        self.trade_back_rate = trade_back_rate
        self.trade_back_min = trade_back_min
        self.rest_ticks = rest_ticks
        self._rest_until = 0    # tick from which it may trade back
        self.plans: list[Plan] = []

    # ------------------------------------------------------------------
    # Every tick
    # ------------------------------------------------------------------

    def act(self):
        for plan in list(self.plans):
            if plan.kind == "split":
                self._continue_split(plan)
            else:
                self._watch_waiting_order(plan)
        if self.action_chance and self.rng.random() < self.action_chance:
            self._act_on_own_idea()
        if self.trade_back_rate:
            self._trade_back()

    def _trade_back(self):
        """Close the position in small pieces, but only after a rest."""
        now = self.orderbook.current_tick
        if self.plans:
            self._rest_until = now + self.rest_ticks    # still busy
        if self.inventory == 0 or now < self._rest_until:
            return
        held = abs(self.inventory)
        piece = min(held, max(self.trade_back_min, round(held * self.trade_back_rate)))
        if self.inventory > 0:
            self._sell_market(piece)
        else:
            self._buy_market(piece)

    def _act_on_own_idea(self):
        kinds = list(self.every)
        kind = self.rng.choices(kinds, [1 / self.every[k] for k in kinds])[0]
        if any(p.kind == kind for p in self.plans):
            return      # already doing this

        if self.plans:
            # stay on one side, otherwise it would trade against its own orders
            side = self.plans[0].side
            position = self.inventory if side == "buy" else -self.inventory
            if position >= self.max_position:
                return      # enough of this, first let the running plans end
        else:
            # the more shares it holds, the more likely it sells, and the other way around
            lean = max(-1.0, min(1.0, self.inventory / self.max_position))
            side = "buy" if self.rng.random() < 0.5 - 0.5 * lean else "sell"

        normal = self.wall_size if kind in ("wall", "spoof") else self.order_size
        size = max(100, round(normal * self.rng.uniform(0.6, 1.8), -2))

        price = None
        if kind in ("wall", "spoof"):
            distance = self.wall_distance * self.rng.uniform(0.5, 1.5)
            price = self.mid_price * (1 - distance if side == "buy" else 1 + distance)
            price = round(price, 1)     # whales also like tidy prices
        elif kind == "iceberg":
            price = self.best_bid if side == "buy" else self.best_ask
        if price is None and kind != "split" and kind != "market":
            return      # empty order book, nothing to compare with
        try:
            self.start(kind, side, int(size), price)
        except ValueError:
            pass        # the price moved into the way, try again another time

    def committed(self, side: str) -> int:
        """Shares bought (or sold) so far on this side, plus what the running plans can still add."""
        position = self.inventory if side == "buy" else -self.inventory
        return position + sum(plan.left for plan in self.plans if plan.side == side)

    # ------------------------------------------------------------------
    # Starting something
    # ------------------------------------------------------------------

    def start(self, kind: str, side: str, size: int, price: Optional[float] = None):
        """Raises ValueError with a friendly message if this is not possible."""
        self._rest_until = self.orderbook.current_tick + self.rest_ticks
        if kind == "market":
            self._market(side, size)
        elif kind == "split":
            self._start_split(side, size)
        else:
            self._start_waiting_order(kind, side, size, price)

    def _market(self, side: str, size: int):
        before = self.orderbook.last_price
        if side == "buy":
            trades = self._buy_market(size)
        else:
            trades = self._sell_market(size)
        done = sum(t.quantity for t in trades)
        if done == 0:
            raise ValueError("There is nobody to trade with close enough to the price. "
                             "If the market is paused, press play first.")
        after = self.orderbook.last_price
        verb = "bought" if side == "buy" else "sold"
        text = f"Whale {verb} {done:,} at once, price went from {before:.2f} to {after:.2f}"
        if done < size:
            text += f" (wanted {size:,}, but nobody else was close enough to the price)"
        self.emit("market", side, after, done, text)

    def _start_split(self, side: str, size: int):
        now = self.orderbook.current_tick
        self.plans.append(Plan("split", side, size, None, ends_at=0, left=size, next_piece=now + 1))
        verb = "buying" if side == "buy" else "selling"
        self.emit("split", side, None, size,
                  f"Whale started {verb} {size:,} shares quietly, in many small orders")

    def _start_waiting_order(self, kind: str, side: str, size: int, price: float):
        price = self._to_cents(price)
        if side == "buy" and self.best_ask is not None and price >= self.best_ask:
            raise ValueError(f"A buy order at {price:.2f} would trade immediately. "
                             f"Choose a price below {self.best_ask:.2f}.")
        if side == "sell" and self.best_bid is not None and price <= self.best_bid:
            raise ValueError(f"A sell order at {price:.2f} would trade immediately. "
                             f"Choose a price above {self.best_bid:.2f}.")
        # With an empty order book nothing above stops a wall on the wrong side of the price.
        # Then a wall at 1.00 would be a gift for whoever trades with it.
        now = self.mid_price
        if side == "buy" and self.best_ask is None and price >= now:
            raise ValueError(f"The price is {now:.2f} and a buy order waits below it. Choose a lower price.")
        if side == "sell" and self.best_bid is None and price <= now:
            raise ValueError(f"The price is {now:.2f} and a sell order waits above it. Choose a higher price.")

        life = {"wall": self.wall_life, "spoof": self.spoof_life, "iceberg": self.iceberg_life}[kind]
        life = int(life * self.rng.uniform(0.6, 1.4))
        display = max(1, size // self.iceberg_parts) if kind == "iceberg" else None
        book_side = Side.BID if side == "buy" else Side.ASK
        order, _ = self.orderbook.place_limit(self.actor_id, book_side, size, price, display=display)

        # a fake wall placed close to the price needs a smaller safety distance,
        # or it would be cancelled right away
        distance = abs(price - self.mid_price)
        self.plans.append(Plan(kind, side, size, price, order_id=order.id, left=size,
                               ends_at=self.orderbook.current_tick + life,
                               escape=min(price * self.spoof_escape, distance / 2)))
        text = {
            "wall":    f"Whale placed a {size:,} {side} wall at {price:.2f}",
            "spoof":   f"Whale placed a fake {size:,} {side} wall at {price:.2f}, "
                       f"it does not want to trade it",
            "iceberg": f"Whale hid a {size:,} {side} order at {price:.2f}, "
                       f"only {display or 0:,} are visible",
        }[kind]
        self.emit(kind, side, price, size, text)

    # ------------------------------------------------------------------
    # Continuing and ending
    # ------------------------------------------------------------------

    def _continue_split(self, plan: Plan):
        if self.orderbook.current_tick < plan.next_piece:
            return
        piece = max(1, round(plan.size / self.split_parts * self.rng.uniform(0.5, 1.5)))
        piece = min(piece, plan.left)
        trades = self._buy_market(piece) if plan.side == "buy" else self._sell_market(piece)
        plan.left -= sum(t.quantity for t in trades)
        plan.spent += sum(t.quantity * t.price for t in trades)
        plan.next_piece = self.orderbook.current_tick + self.rng.randint(1, 2 * self.split_gap - 1)
        if plan.left == 0:
            self.plans.remove(plan)
            average = plan.spent / plan.size
            verb = "buying" if plan.side == "buy" else "selling"
            self.emit("split", plan.side, self.orderbook.last_price, plan.size,
                      f"Whale finished {verb} {plan.size:,} shares, average price {average:.2f}")

    def _watch_waiting_order(self, plan: Plan):
        if self.orderbook.get_order(plan.order_id) is None:
            # its own order from the other side replaced it (no trading with yourself)
            self._end_with_cancel(plan, "Whale removed its own")
        elif plan.kind == "spoof" and abs(plan.price - self.mid_price) <= plan.escape:
            self._end_with_cancel(plan, "Price came close, so the whale cancelled its fake")
        elif self.orderbook.current_tick >= plan.ends_at:
            words = {"wall": "Whale took away its", "spoof": "Whale cancelled its fake",
                     "iceberg": "Whale gave up on its hidden"}
            self._end_with_cancel(plan, words[plan.kind])

    def _end_with_cancel(self, plan: Plan, start_of_text: str):
        self.orderbook.cancel(plan.order_id)
        self.plans.remove(plan)
        noun = "order" if plan.kind == "iceberg" else "wall"
        text = f"{start_of_text} {plan.size:,} {plan.side} {noun} at {plan.price:.2f}"
        if plan.left < plan.size:
            text += f" ({plan.size - plan.left:,} had traded)"
        self.emit("cancel", plan.side, plan.price, plan.left, text)

    def on_fill(self, order, price, quantity):
        super().on_fill(order, price, quantity)
        for plan in self.plans:
            if plan.order_id == order.id:
                plan.left -= quantity
                if plan.left == 0:
                    self.plans.remove(plan)
                    self._report_filled(plan)
                return

    def _report_filled(self, plan: Plan):
        verb = "bought" if plan.side == "buy" else "sold"
        where = f"at {plan.price:.2f}"
        if plan.kind == "iceberg":
            self.emit("iceberg", plan.side, plan.price, plan.size,
                      f"Whale's hidden order is done, it {verb} {plan.size:,} {where}")
        elif plan.kind == "spoof":
            self.emit("breakout", plan.side, plan.price, plan.size,
                      f"The fake {plan.size:,} {plan.side} wall {where} was eaten "
                      f"before the whale could cancel it")
        else:
            self.emit("breakout", plan.side, plan.price, plan.size,
                      f"The {plan.size:,} {plan.side} wall {where} was eaten, the price broke through")
