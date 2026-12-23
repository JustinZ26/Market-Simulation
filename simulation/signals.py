from collections import deque
from dataclasses import dataclass
from statistics import median
from typing import Callable, Optional

from core.order import Side
from core.orderbook import OrderBook


@dataclass(slots=True)
class Wall:
    """An unusually large price level that everybody can see."""
    side: str               # "buy" or "sell"
    price: float
    size: int               # biggest size seen so far
    crowd: bool             # True = many small orders, False = mostly one big trader


class MarketSignals:
    """
    What a trader sees when looking at the screen: did the price just rise or
    fall, is there a wall close by, did a wall just break?

    It is worked out once per tick and shared, because all traders look at
    the same screen. It only uses public information.
    """

    def __init__(self, book: OrderBook, momentum_window: int = 100, trend_window: int = 400,
                 wall_reaction: bool = True, scan_ticks: int = 5, wall_min_size: int = 700,
                 wall_size_ratio: float = 5, crowd_orders: int = 10, wall_see_range: float = 0.012,
                 break_ticks: int = 60, on_crowd_wall_broken: Optional[Callable] = None):
        self.book = book
        self.wall_reaction = wall_reaction
        self.scan_ticks = scan_ticks
        self.wall_min_size = wall_min_size
        self.wall_size_ratio = wall_size_ratio
        self.crowd_orders = crowd_orders
        self.wall_see_range = wall_see_range
        self.break_ticks = break_ticks
        self.on_crowd_wall_broken = on_crowd_wall_broken

        self._recent = deque([book.last_price], maxlen=momentum_window + 1)
        self._long = deque([book.last_price], maxlen=trend_window + 1)
        self.momentum = 0.0     # price change over the short window, 0.01 = +1%
        self.trend = 0.0        # price change over the long window
        self.activity = 1.0     # how busy the market is, set by the engine

        self.walls: dict[str, Optional[Wall]] = {"buy": None, "sell": None}  # nearest ones
        self._known: dict[tuple[str, float], Wall] = {}
        self._break_direction = 0
        self._break_until = 0

    @property
    def breakout(self) -> int:
        """+1 just after a sell wall broke, -1 after a buy wall broke, else 0."""
        return self._break_direction if self.book.current_tick < self._break_until else 0

    def update(self):
        """Call once per tick, before the traders act."""
        price = self.book.last_price
        self._recent.append(price)
        self._long.append(price)
        self.momentum = price / self._recent[0] - 1
        self.trend = price / self._long[0] - 1
        if self.book.current_tick % self.scan_ticks == 0:
            self._scan_walls(price)

    def _scan_walls(self, price: float):
        depth = self.book.depth()
        reach = price * self.wall_see_range
        for name, side, levels in (("buy", Side.BID, depth["bids"]), ("sell", Side.ASK, depth["asks"])):
            sizes = dict(levels)
            self._check_known_walls(name, sizes, price, reach)

            near = [(p, q) for p, q in levels if abs(p - price) <= reach]
            self.walls[name] = None
            if len(near) < 3:
                continue
            needed = max(self.wall_min_size, self.wall_size_ratio * median(q for _, q in near))
            for p, q in near:   # best price first, so the first hit is the nearest wall
                if q >= needed:
                    wall = self._known.get((name, p))
                    if wall is None:
                        wall = self._known[name, p] = Wall(name, p, q, False)
                    if q >= wall.size:      # judge it while it is still complete
                        wall.size = q
                        orders = self.book.level_orders(side, p)
                        biggest = max(o.visible for o in orders)
                        wall.crowd = len(orders) >= self.crowd_orders and biggest < q / 2
                    if self.walls[name] is None:
                        self.walls[name] = wall

    def _check_known_walls(self, name: str, sizes: dict, price: float, reach: float):
        """Did a wall we knew disappear? Eaten by trades = a breakout, else it was just pulled."""
        for key in [k for k in self._known if k[0] == name]:
            wall = self._known[key]
            if sizes.get(wall.price, 0) < wall.size * 0.25:
                del self._known[key]
                reached = price >= wall.price if name == "sell" else price <= wall.price
                if reached:
                    self._break_direction = 1 if name == "sell" else -1
                    self._break_until = self.book.current_tick + self.break_ticks
                    if self.on_crowd_wall_broken and wall.crowd:
                        self.on_crowd_wall_broken(wall)
            elif abs(wall.price - price) > reach * 3:
                del self._known[key]    # too far away to care about
