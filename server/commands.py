"""Checks everything the browser sends. Only clean commands reach the market."""

import json
import math

MODES = ("calm", "wild")
SIDES = ("buy", "sell")
WHALE_KINDS = ("wall", "spoof", "market", "iceberg", "split")
WHALE_KINDS_WITH_PRICE = ("wall", "spoof", "iceberg")

MAX_MESSAGE_CHARS = 2_000
MAX_PRICE = 1_000_000
MAX_QUANTITY = 1_000_000
MAX_ID = 2**53            # largest whole number JavaScript can hold exactly
MAX_SEED = 2**32 - 1


def parse_command(text, cfg):
    """Turn raw text into a clean command dict, or raise ValueError with a friendly message."""
    if not isinstance(text, str):
        raise ValueError("Messages must be text.")
    if len(text) > MAX_MESSAGE_CHARS:
        raise ValueError("That message is too long.")
    try:
        data = json.loads(text, parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        raise ValueError("That message is not valid JSON.") from None
    if not isinstance(data, dict):
        raise ValueError("A command must be a JSON object.")

    kind = data.get("type")
    checker = _CHECKERS.get(kind) if isinstance(kind, str) else None
    if checker is None:
        raise ValueError("Unknown command.")
    return {"type": kind, **checker(data, cfg)}


def read_ref(text):
    """The number the page gave this command, or None. It works for refused commands too."""
    if not isinstance(text, str) or len(text) > MAX_MESSAGE_CHARS:
        return None
    try:
        ref = json.loads(text).get("ref")
    except (ValueError, RecursionError, AttributeError):
        return None
    return ref if type(ref) is int and 0 <= ref <= MAX_ID else None


def _reject_constant(name):
    # Python accepts NaN and Infinity in JSON, but they would poison the prices.
    raise ValueError(name)


# --- small checks -----------------------------------------------------------

def _choice(data, key, allowed):
    value = data.get(key)
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"'{key}' must be one of: {', '.join(allowed)}.")
    return value


def _whole_number(data, key, low, high):
    value = data.get(key)
    # True and False count as numbers in Python, so they are excluded by hand.
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"'{key}' must be a whole number.")
    if not low <= value <= high:
        raise ValueError(f"'{key}' must be between {low:,} and {high:,}.")
    return value


def _shares(data, key, high):
    """A number typed into a box on the page, so the message must not show the internal key."""
    try:
        return _whole_number(data, key, 1, high)
    except ValueError:
        raise ValueError(f"Enter a number of shares between 1 and {high:,}.") from None


def _price(data):
    value = data.get("price")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("This needs a price.")
    if not 0 < value <= MAX_PRICE or not math.isfinite(value):
        raise ValueError(f"The price must be above 0 and at most {MAX_PRICE:,}.")
    return float(value)


# --- one checker per command ------------------------------------------------

def _nothing(data, cfg):
    return {}


def _speed(data, cfg):
    value = data.get("value")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value not in cfg.SPEEDS:
        raise ValueError(f"Speed must be one of: {', '.join(map(str, cfg.SPEEDS))}.")
    return {"value": value}


def _reset(data, cfg):
    mode = None if data.get("mode") is None else _choice(data, "mode", MODES)
    seed = None if data.get("seed") is None else _whole_number(data, "seed", 0, MAX_SEED)
    return {"mode": mode, "seed": seed}


def _wall_reaction(data, cfg):
    if not isinstance(data.get("enabled"), bool):
        raise ValueError("'enabled' must be true or false.")
    return {"enabled": data["enabled"]}


def _whale(data, cfg):
    kind = _choice(data, "kind", WHALE_KINDS)
    return {
        "kind": kind,
        "side": _choice(data, "side", SIDES),
        "size": _shares(data, "size", cfg.WHALE_MAX_SIZE),
        "price": _price(data) if kind in WHALE_KINDS_WITH_PRICE else None,
    }


def _news(data, cfg):
    return {"direction": _choice(data, "direction", ("good", "bad"))}


def _order(data, cfg):
    order_type = _choice(data, "orderType", ("market", "limit"))
    return {
        "side": _choice(data, "side", SIDES),
        "order_type": order_type,
        "quantity": _shares(data, "quantity", MAX_QUANTITY),
        "price": _price(data) if order_type == "limit" else None,
    }


def _cancel(data, cfg):
    return {"id": _whole_number(data, "id", 0, MAX_ID)}


_CHECKERS = {
    "play": _nothing,
    "pause": _nothing,
    "speed": _speed,
    "reset": _reset,
    "wallReaction": _wall_reaction,
    "whale": _whale,
    "news": _news,
    "order": _order,
    "cancel": _cancel,
    "closePosition": _nothing,
}
