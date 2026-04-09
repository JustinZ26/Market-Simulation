from dataclasses import dataclass, field
from enum import Enum


class Side(Enum):
    BID = "bid"  # want to buy
    ASK = "ask"  # want to sell


class OrderType(Enum):
    MARKET = "market"  # execute immediately at best available price
    LIMIT = "limit"    # only execute at a specific price or better


@dataclass
class Order:
    actor_id: str
    side: Side
    order_type: OrderType
    quantity: int
    price: float = 0.0      # ignored for market orders
    timestamp: int = 0      # tick number when order was placed

    def __repr__(self):
        price_str = f"@ {self.price:.2f}" if self.order_type == OrderType.LIMIT else "@ MARKET"
        return (
            f"Order({self.actor_id} | {self.side.value.upper()} "
            f"{self.quantity} {price_str})"
        )


@dataclass
class Trade:
    """Represents a completed match between a buyer and seller."""
    buyer_id: str
    seller_id: str
    price: float
    quantity: int
    timestamp: int

    def __repr__(self):
        return (
            f"Trade({self.buyer_id} bought from {self.seller_id} | "
            f"{self.quantity} @ {self.price:.2f})"
        )