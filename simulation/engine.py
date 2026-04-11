import random
from typing import Optional

from core.orderbook import OrderBook
from actors.market_maker import MarketMaker
from actors.retail_trader import RetailTrader
from actors.informed_trader import InformedTrader
from actors.base_actor import BaseActor
import simulation.config as cfg


class SimulationEngine:
    """
    Orchestrates the entire simulation.

    Responsibilities:
    - Build the orderbook and all actors from config
    - Run the tick loop
    - Shuffle actor order each tick (avoids turn-order bias)
    - Collect and expose results after the run
    """

    def __init__(self, config=cfg, seed: Optional[int] = None):
        self.config = config
        self.seed = seed if seed is not None else config.RANDOM_SEED

        if self.seed is not None:
            random.seed(self.seed)

        # core
        self.book = OrderBook(
            initial_price=config.INITIAL_PRICE,
            candle_size=config.CANDLE_SIZE,
        )

        # build actors
        self.actors: list[BaseActor] = []
        self._spawn_actors()

        # results populated after run()
        self.is_done = False

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------

    def _spawn_actors(self):
        """Create all actors and register them."""

        for i in range(self.config.NUM_MARKET_MAKERS):
            self.actors.append(MarketMaker(
                actor_id=f"mm_{i+1}",
                orderbook=self.book,
                initial_cash=self.config.MM_INITIAL_CASH,
                spread=self.config.MM_SPREAD,
                order_size=self.config.MM_ORDER_SIZE,
                max_inventory=self.config.MM_MAX_INVENTORY,
            ))

        for i in range(self.config.NUM_RETAIL_TRADERS):
            self.actors.append(RetailTrader(
                actor_id=f"retail_{i+1}",
                orderbook=self.book,
                initial_cash=self.config.RETAIL_INITIAL_CASH,
                activity_rate=self.config.RETAIL_ACTIVITY_RATE,
                aggression=self.config.RETAIL_AGGRESSION,
                max_order_size=self.config.RETAIL_MAX_ORDER_SIZE,
                momentum_window=self.config.RETAIL_MOMENTUM_WINDOW,
            ))

        fair_values = self.config.INFORMED_FAIR_VALUES
        for i in range(self.config.NUM_INFORMED_TRADERS):
            fv = fair_values[i] if i < len(fair_values) else self.config.INITIAL_PRICE
            self.actors.append(InformedTrader(
                actor_id=f"smart_{i+1}",
                orderbook=self.book,
                initial_cash=self.config.INFORMED_INITIAL_CASH,
                fair_value=fv,
                conviction=self.config.INFORMED_CONVICTION,
                value_drift=self.config.INFORMED_VALUE_DRIFT,
                max_order_size=self.config.INFORMED_MAX_ORDER_SIZE,
                max_inventory=self.config.INFORMED_MAX_INVENTORY,
                activity_rate=self.config.INFORMED_ACTIVITY_RATE,
            ))

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def run(self, ticks: Optional[int] = None, verbose: bool = False):
        """
        Run the simulation for a given number of ticks.

        Args:
            ticks   : override SIM_TICKS from config if provided
            verbose : print a snapshot every 50 ticks
        """
        total_ticks = ticks if ticks is not None else self.config.SIM_TICKS

        print(f"Starting simulation: {total_ticks} ticks | "
              f"{len(self.actors)} actors | seed={self.seed}")
        print("-" * 55)

        for tick in range(1, total_ticks + 1):
            self.book.tick()

            # shuffle actor order each tick to avoid a fixed-turn advantage
            random.shuffle(self.actors)

            for actor in self.actors:
                actor.act()

            # sync passive fills — update cash/inventory for any resting
            # limit orders that got hit by someone else this tick
            for actor in self.actors:
                actor.sync_passive_fills()

            if verbose and tick % 50 == 0:
                self._print_progress(tick, total_ticks)

        self.is_done = True
        self._print_summary()

    # ------------------------------------------------------------------
    # Results helpers
    # ------------------------------------------------------------------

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
        pct = tick / total * 100
        price = self.book._last_price
        trades = len(self.book.trade_log)
        print(f"  Tick {tick:>4}/{total}  ({pct:>5.1f}%)  |  "
              f"Price: {price:>8.3f}  |  Trades: {trades}")

    def _print_summary(self):
        print("\n" + "=" * 55)
        print("  SIMULATION COMPLETE")
        print("=" * 55)

        history = self.price_history()
        if history:
            print(f"  Start price : {history[0]:.3f}")
            print(f"  End price   : {history[-1]:.3f}")
            print(f"  High        : {max(history):.3f}")
            print(f"  Low         : {min(history):.3f}")
            change = history[-1] - history[0]
            pct    = change / history[0] * 100
            print(f"  Net change  : {change:+.3f}  ({pct:+.2f}%)")

        print(f"  Total trades: {len(self.book.trade_log)}")
        print(f"  Candles     : {len(self.candles())}")

        print("\n  --- Actor Final States ---")
        for a in self.actor_summary():
            print(f"  [{a['type']:<15}] {a['id']:<12} | "
                  f"cash={a['cash']:>10.2f} | "
                  f"inv={a['inventory']:>4} | "
                  f"trades={a['trades']:>4}")
        print("=" * 55)