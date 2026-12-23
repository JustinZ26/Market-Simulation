import math
import random
from collections import deque
from typing import Optional

import simulation.config as cfg
from actors import (BaseActor, InformedTrader, MarketMaker, PlayerActor,
                    RetailTrader, TrendFollower, WhaleTrader)
from core.candles import trim
from core.orderbook import OrderBook
from simulation.settings import build_settings
from simulation.signals import MarketSignals
from simulation.true_value import TrueValue

GROUP_LABELS = {
    "maker": "Market makers",
    "retail": "Retail",
    "trend": "Trend followers",
    "informed": "Informed traders",
    "whale": "Whales",
    "player": "You",
}
WHALE_KINDS = ("wall", "spoof", "market", "iceberg", "split")
PRICED_KINDS = ("wall", "spoof", "iceberg")     # these need a price
VOLUME_SNAPSHOTS = 10   # the bought/sold window moves in this many steps


class SimulationEngine:
    """
    Orchestrates the entire simulation.

    Responsibilities:
    - Build the orderbook and all actors from config
    - Advance the market one tick at a time (step)
    - Shuffle actor order each tick (avoids turn-order bias)
    - Offer the commands of the live UI: whales, news, player orders
    - Collect results: events, group statistics, candles, trades
    """

    def __init__(self, config=cfg, seed: Optional[int] = None, mode: Optional[str] = None):
        self.config = build_settings(config, mode)
        self.mode = self.config.MARKET_MODE

        self.seed = seed if seed is not None else self.config.RANDOM_SEED
        if self.seed is None:
            self.seed = random.randrange(1_000_000)
        # one generator for the whole market: same seed = exactly the same market,
        # and two engines never disturb each other
        self.rng = random.Random(self.seed)

        c = self.config
        self.book = OrderBook(c.INITIAL_PRICE, c.CANDLE_SIZE, c.MAX_TRADES, c.MAX_PRICES, c.MAX_CANDLES,
                              max_distance=c.MAX_PRICE_DISTANCE)
        self.value = TrueValue(
            c.INITIAL_PRICE, c.VALUE_VOLATILITY, c.VALUE_VOL_MEMORY, c.VALUE_VOL_SWING,
            c.VALUE_HOME_PULL, c.VALUE_JUMP_CHANCE, c.NEWS_JUMP_SIZE, self.rng)
        self.signals = MarketSignals(
            self.book, c.MOMENTUM_WINDOW, c.TREND_WINDOW, c.WALL_REACTION, c.WALL_SCAN_TICKS,
            c.WALL_MIN_SIZE, c.WALL_SIZE_RATIO, c.WALL_CROWD_ORDERS, c.WALL_SEE_RANGE, c.WALL_BREAK_TICKS,
            self._crowd_wall_broken)

        self._events: list[dict] = []
        self._event_count = 0

        self.actors: list[BaseActor] = []
        self._spawn_actors()
        self._turns = list(self.actors)     # shuffled every tick
        self._groups = {group: [a for a in self.actors if a.group == group]
                        for group in GROUP_LABELS}
        self._volume_snapshots = deque([self._group_volumes()], maxlen=VOLUME_SNAPSHOTS + 1)
        self.is_done = False

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------

    def _spawn_actors(self):
        """Create all actors and register them."""
        c, book, rng = self.config, self.book, self.rng

        for i in range(c.NUM_MARKET_MAKERS):
            self.actors.append(MarketMaker(
                f"mm_{i+1}", book, c.MM_INITIAL_CASH, rng=rng,
                spread=c.MM_SPREAD, order_size=c.MM_ORDER_SIZE, max_inventory=c.MM_MAX_INVENTORY,
                levels=c.MM_LEVELS, level_step=c.MM_LEVEL_STEP, size_growth=c.MM_SIZE_GROWTH,
                impact=c.MM_IMPACT, lean=c.MM_LEAN, fast_levels=c.MM_FAST_LEVELS,
                slow_refresh=c.MM_SLOW_REFRESH, follow=c.MM_FOLLOW))

        for i in range(c.NUM_RETAIL_TRADERS):
            self.actors.append(RetailTrader(
                f"retail_{i+1}", book, c.RETAIL_INITIAL_CASH, rng=rng, signals=self.signals,
                initial_shares=c.RETAIL_INITIAL_SHARES, activity_rate=c.RETAIL_ACTIVITY_RATE,
                aggression=c.RETAIL_AGGRESSION, max_order_size=c.RETAIL_MAX_ORDER_SIZE,
                fomo=c.RETAIL_FOMO, momentum_scale=c.MOMENTUM_SCALE, order_life=c.RETAIL_ORDER_LIFE,
                round_chance=c.RETAIL_ROUND_CHANCE, round_step=c.RETAIL_ROUND_STEP,
                round_size_boost=c.RETAIL_ROUND_SIZE_BOOST, round_life=c.RETAIL_ROUND_LIFE,
                max_round_orders=c.RETAIL_MAX_ROUND_ORDERS, wall_react_chance=c.WALL_REACT_CHANCE))

        for i in range(c.NUM_TREND_FOLLOWERS):
            self.actors.append(TrendFollower(
                f"trend_{i+1}", book, c.TREND_INITIAL_CASH, rng=rng, signals=self.signals,
                activity_rate=c.TREND_ACTIVITY_RATE, threshold=c.TREND_THRESHOLD,
                position_size=c.TREND_POSITION, max_order_size=c.TREND_MAX_ORDER_SIZE,
                wall_react_chance=c.WALL_REACT_CHANCE))

        for i in range(c.NUM_INFORMED_TRADERS):
            self.actors.append(InformedTrader(
                f"smart_{i+1}", book, self.value, c.INFORMED_INITIAL_CASH, rng=rng,
                bias_size=c.INFORMED_BIAS, shares_per_percent=c.INFORMED_SHARES_PER_PERCENT,
                max_order_size=c.INFORMED_MAX_ORDER_SIZE, max_inventory=c.INFORMED_MAX_INVENTORY,
                activity_rate=c.INFORMED_ACTIVITY_RATE, rethink_chance=c.INFORMED_RETHINK_CHANCE))

        # config gives the pace of all whales together, so each one is slower
        every = {
            "wall": c.WHALE_WALL_EVERY, "spoof": c.WHALE_SPOOF_EVERY,
            "split": c.WHALE_SPLIT_EVERY, "iceberg": c.WHALE_ICEBERG_EVERY,
            "market": c.WHALE_MARKET_EVERY,
        }
        every = {kind: ticks * c.NUM_WHALES for kind, ticks in every.items()}
        for i in range(c.NUM_WHALES):
            self.actors.append(self._new_whale(f"whale_{i+1}", every))

        # The whale buttons use two extra whales, one that only buys and one that
        # only sells. So you can place a sell wall and then buy through it: with a
        # single whale that would be trading with itself, which is not allowed.
        # After a rest they trade back to zero, and whale_action() limits how much each
        # one can hold or owe. Without both, many clicks could break the market for good.
        self._button_whales = {side: self._new_whale(f"whale_button_{side}", None, c.WHALE_TRADE_BACK_RATE)
                               for side in ("buy", "sell")}
        self.actors.extend(self._button_whales.values())

        self.player = PlayerActor("player", book, c.PLAYER_START_CASH,
                                  max_leverage=c.PLAYER_MAX_LEVERAGE,
                                  margin_call_level=c.PLAYER_MARGIN_CALL, emit=self._emit, rng=rng)
        self.actors.append(self.player)

    def _new_whale(self, actor_id: str, every: Optional[dict],
                   trade_back_rate: float = 0.0) -> WhaleTrader:
        c = self.config
        return WhaleTrader(
            actor_id, self.book, c.WHALE_INITIAL_CASH, rng=self.rng, emit=self._emit, every=every,
            order_size=c.WHALE_SIZE, wall_size=c.WHALE_WALL_SIZE, wall_distance=c.WHALE_WALL_DISTANCE,
            max_position=c.WHALE_MAX_POSITION, wall_life=c.WHALE_WALL_LIFE,
            spoof_life=c.WHALE_SPOOF_LIFE, spoof_escape=c.WHALE_SPOOF_ESCAPE,
            split_parts=c.WHALE_SPLIT_PARTS, split_gap=c.WHALE_SPLIT_GAP,
            iceberg_parts=c.WHALE_ICEBERG_PARTS, iceberg_life=c.WHALE_ICEBERG_LIFE,
            trade_back_rate=trade_back_rate, trade_back_min=c.WHALE_TRADE_BACK_MIN,
            rest_ticks=c.WHALE_REST_TICKS)

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def step(self):
        """Advance the market by exactly one tick."""
        self.book.tick()
        news = self.value.step()
        if news:
            self._news_event(news)

        self.signals.activity = self.value.activity
        self.signals.update()

        # shuffle actor order each tick to avoid a fixed-turn advantage
        self.rng.shuffle(self._turns)
        for actor in self._turns:
            actor.act()

        self.player.report_fills()
        self.player.check_margin()
        self.book.end_tick()
        if self.tick % max(1, self.config.GROUP_VOLUME_WINDOW // VOLUME_SNAPSHOTS) == 0:
            self._volume_snapshots.append(self._group_volumes())

    def run(self, ticks: Optional[int] = None, verbose: bool = False):
        """
        Run the simulation for a given number of ticks.

        Args:
            ticks   : override SIM_TICKS from config if provided
            verbose : print the progress and a summary
        """
        total_ticks = ticks if ticks is not None else self.config.SIM_TICKS
        if verbose:
            print(f"Starting simulation: {total_ticks} ticks | {self.mode} market | "
                  f"{len(self.actors)} actors | seed={self.seed}")
            print("-" * 55)

        for i in range(1, total_ticks + 1):
            self.step()
            if verbose and i % max(1, total_ticks // 10) == 0:
                self._print_progress(i, total_ticks)

        self.is_done = True
        if verbose:
            self._print_summary()

    @property
    def tick(self) -> int:
        return self.book.current_tick

    @property
    def true_value(self) -> float:
        """The hidden shared value. Only informed traders look at it."""
        return self.value.value

    # ------------------------------------------------------------------
    # Commands. They raise ValueError with a friendly text if not allowed.
    # ------------------------------------------------------------------

    def whale_action(self, kind: str, side: str, size: int, price: Optional[float] = None):
        """Make a whale do something now."""
        if kind not in WHALE_KINDS:
            raise ValueError(f"Unknown whale action. Choose from: {', '.join(WHALE_KINDS)}.")
        self._check_side(side)
        size = self._check_quantity(size)
        if size > self.config.WHALE_MAX_SIZE:
            raise ValueError(f"The biggest whale order is {self.config.WHALE_MAX_SIZE:,} shares.")
        price = self._check_price(price) if kind in PRICED_KINDS else None
        if price is not None:
            self._check_wrong_side(side, price)
        whale = self._button_whales[side]
        self._check_whale_limit(whale, side, size)
        whale.start(kind, side, size, price)

    def _check_wrong_side(self, side: str, price: float):
        """
        A sell wall far below the price would be a gift for whoever trades with it. Compare
        with the last trade, because one tiny order far away can fake the best bid or ask.
        """
        last, room = self.book.last_price, self.config.WHALE_WRONG_SIDE_ROOM
        if side == "sell" and price < last * (1 - room):
            raise ValueError(f"The price is {last:.2f} and a sell order waits above it. Choose a higher price.")
        if side == "buy" and price > last * (1 + room):
            raise ValueError(f"The price is {last:.2f} and a buy order waits below it. Choose a lower price.")

    def _check_whale_limit(self, whale: WhaleTrader, side: str, size: int):
        """Nobody can borrow endless shares or money, so the button whales cannot either."""
        limit = self.config.WHALE_BUTTON_MAX_POSITION
        room = max(0, limit - whale.committed(side))
        if size <= room:
            return
        name = "buying" if side == "buy" else "selling"
        advice = f"Choose {room:,} or less, or wait" if room else "Wait"
        raise ValueError(f"The {name} whale can have at most {limit:,} shares, open orders included. "
                         f"{advice} until its open orders end or it has traded some back.")

    def trigger_news(self, direction: str):
        """The hidden true value jumps. The price follows when informed traders react."""
        if direction not in ("good", "bad"):
            raise ValueError("News must be 'good' or 'bad'.")
        self.value.jump(direction)
        self._news_event(direction)

    def set_wall_reaction(self, enabled: bool):
        """Whether traders react to walls they see, or ignore them."""
        self.signals.wall_reaction = bool(enabled)

    @property
    def wall_reaction(self) -> bool:
        return self.signals.wall_reaction

    def player_order(self, side: str, order_type: str, quantity: int,
                     price: Optional[float] = None):
        self._check_side(side)
        if order_type not in ("market", "limit"):
            raise ValueError("The order type must be 'market' or 'limit'.")
        quantity = self._check_quantity(quantity)
        price = self._check_price(price) if order_type == "limit" else None
        self.player.place_order(side, order_type, quantity, price)

    def player_cancel(self, order_id: int):
        self.player.cancel_order(order_id)

    def player_close(self):
        """Sell everything the player has, or buy back everything sold short."""
        self.player.close_position()

    def player_state(self) -> dict:
        return self.player.state()

    @staticmethod
    def _check_side(side):
        if side not in ("buy", "sell"):
            raise ValueError("The side must be 'buy' or 'sell'.")

    @staticmethod
    def _is_number(value) -> bool:
        return (isinstance(value, (int, float)) and not isinstance(value, bool)
                and math.isfinite(value))

    def _check_quantity(self, quantity) -> int:
        if not self._is_number(quantity) or quantity != int(quantity):
            raise ValueError("The size must be a whole number of shares.")
        if quantity <= 0:
            raise ValueError("The size must be more than zero.")
        return int(quantity)

    def _check_price(self, price) -> float:
        if price is None:
            raise ValueError("Please choose a price.")
        if not self._is_number(price) or round(price, 2) <= 0:
            raise ValueError("The price must be a number above zero.")
        if price > self.book.last_price * 10:
            raise ValueError("That price is too far away from the market.")
        return round(float(price), 2)

    # ------------------------------------------------------------------
    # Events
    # ------------------------------------------------------------------

    def events_since(self, event_id: int) -> list[dict]:
        """Events newer than event_id, oldest first."""
        new = self._event_count - event_id
        return self._events[-new:] if new > 0 else []

    def _emit(self, kind: str, side: Optional[str], price: Optional[float],
              size: Optional[int], text: str):
        self._event_count += 1
        self._events.append({"id": self._event_count, "tick": self.book.trade_tick, "kind": kind,
                             "side": side, "price": price, "size": size, "text": text})
        trim(self._events, self.config.MAX_EVENTS)

    def _news_event(self, direction: str):
        text = ("Good news! The company is worth more now" if direction == "good"
                else "Bad news! The company is worth less now")
        self._emit("news", "buy" if direction == "good" else "sell",
                   self.book.last_price, None, text)

    def _crowd_wall_broken(self, wall):
        self._emit("breakout", wall.side, wall.price, wall.size,
                   f"A {wall.side} wall of about {wall.size:,} from many small traders "
                   f"at {wall.price:.2f} was eaten")

    # ------------------------------------------------------------------
    # Results helpers
    # ------------------------------------------------------------------

    def _group_volumes(self) -> dict:
        return {group: (sum(a.bought for a in actors), sum(a.sold for a in actors))
                for group, actors in self._groups.items()}

    def group_stats(self) -> list[dict]:
        """What each trader group holds, earns and recently traded."""
        now, before = self._group_volumes(), self._volume_snapshots[0]
        return [{
            "group": group,
            "label": label,
            "count": len(self._groups[group]),
            "position": sum(a.inventory for a in self._groups[group]),
            "pnl": round(sum(a.pnl for a in self._groups[group]), 2),
            "bought": now[group][0] - before[group][0],
            "sold": now[group][1] - before[group][1],
        } for group, label in GROUP_LABELS.items()]

    def price_history(self) -> list[float]:
        return self.book.ohlc.price_history

    def candles(self):
        return self.book.ohlc.candles

    def trade_log(self):
        return self.book.trade_log

    def actor_summary(self) -> list[dict]:
        """Return a list of dicts with each actor's final state."""
        results = []
        for a in sorted(self.actors, key=lambda x: x.actor_id):
            results.append({
                "id":         a.actor_id,
                "type":       type(a).__name__,
                "cash":       round(a.cash, 2),
                "inventory":  a.inventory,
                "trades":     a.trades_made,
            })
        return results

    # ------------------------------------------------------------------
    # Display helpers
    # ------------------------------------------------------------------

    def _print_progress(self, tick: int, total: int):
        print(f"  Tick {tick:>5}/{total}  ({tick / total * 100:>5.1f}%)  |  "
              f"Price: {self.book.last_price:>8.2f}  |  Trades: {self.book.trade_count}")

    def _print_summary(self):
        print("\n" + "=" * 55)
        print("  SIMULATION COMPLETE")
        print("=" * 55)

        candles = self.candles()    # these cover the whole run, the price list does not
        if candles:
            start, end = candles[0].open, candles[-1].close
            print(f"  Start price : {start:.2f}")
            print(f"  End price   : {end:.2f}")
            print(f"  High        : {max(c.high for c in candles):.2f}")
            print(f"  Low         : {min(c.low for c in candles):.2f}")
            print(f"  Net change  : {end - start:+.2f}  ({(end / start - 1) * 100:+.2f}%)")

        print(f"  Total trades: {self.book.trade_count}")
        print(f"  Candles     : {len(candles)}")

        print("\n  --- Actor Final States ---")
        for a in self.actor_summary():
            print(f"  [{a['type']:<15}] {a['id']:<17} | "
                  f"cash={a['cash']:>13.2f} | "
                  f"inv={a['inventory']:>6} | "
                  f"trades={a['trades']:>6}")
        print("=" * 55)
