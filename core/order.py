from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Side(Enum):
    BID = "bid"  # want to buy
    ASK = "ask"  # want to sell


class OrderType(Enum):
    MARKET = "market"  # execute immediately at best available price
    LIMIT = "limit"    # only execute at a specific price or better


@dataclass(slots=True, eq=False)
class Order:
    actor_id: str
    side: Side
    order_type: OrderType
    quantity: int           # shares still to be filled, hidden part included
    price: float = 0.0      # ignored for market orders
    timestamp: int = 0      # tick number when order was placed
    id: int = 0             # given by the order book
    expires_at: Optional[int] = None    # removed when this tick starts, None = never
    display: Optional[int] = None       # iceberg: size of the slice others can see
    original_quantity: int = 0
    visible: int = 0        # what others can see right now (all of it for normal orders)

    def __post_init__(self):
        self.original_quantity = self.original_quantity or self.quantity

    def __repr__(self):
        price_str = f"@ {self.price:.2f}" if self.order_type == OrderType.LIMIT else "@ MARKET"
        return (
            f"Order({self.actor_id} | {self.side.value.upper()} "
            f"{self.quantity} {price_str})"
        )


@dataclass(slots=True)
class Trade:
    """Represents a completed match between a buyer and seller."""
    buyer_id: str
    seller_id: str
    price: float
    quantity: int
    timestamp: int
    id: int = 0             # 1, 2, 3, ... in the order they happened
    taker_side: str = "buy" # who was impatient: "buy" = the buyer hit a waiting sell order

    def __repr__(self):
        return (
            f"Trade({self.buyer_id} bought from {self.seller_id} | "
            f"{self.quantity} @ {self.price:.2f})"
        )
