"""Groups the order book into price steps, so the page gets a few bars instead of every order."""

# Prices are turned into whole numbers of 1/10,000 before any maths.
# With plain decimals 99.95 / 0.05 is 1998.9999..., which would land in the wrong group.
UNITS = 10_000


def bucket_side(levels, bucket, side, price, view_range):
    """
    levels: [(price, quantity), ...] best first.
    Returns [[bucket price, quantity], ...] best first, only near the price.
    view_range is a fraction: 0.04 shows levels up to 4% away.
    """
    step = round(bucket * UNITS)
    center = round(price * UNITS)
    reach = round(price * view_range * UNITS)

    totals = {}
    for level_price, quantity in levels:
        units = round(level_price * UNITS)
        if abs(units - center) > reach:
            # Best first, so once we are past the far edge nothing else can be close.
            if (side == "bids") == (units < center):
                break
            continue
        # Bids round down and asks round up, so the two sides never overlap.
        group = units // step if side == "bids" else -(-units // step)
        totals[group] = totals.get(group, 0) + quantity

    return [[group * step / UNITS, quantity] for group, quantity in totals.items()]


def bucket_book(book, cfg):
    depth = book.depth()
    return {
        side: bucket_side(depth[side], cfg.BOOK_BUCKET, side, book.last_price, cfg.BOOK_VIEW_RANGE)
        for side in ("bids", "asks")
    }
