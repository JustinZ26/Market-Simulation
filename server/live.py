"""Runs one shared market in real time and keeps every connected browser up to date.

Everything here runs in one asyncio event loop. Only one piece of code touches the
market at a time, so no locks are needed.
"""

import asyncio
import logging
import random
import time
from collections import deque

from server.session import EVENTS_IN_SNAPSHOT, TRADES_IN_SNAPSHOT, TRADES_PER_FRAME, MarketSession

log = logging.getLogger("market")

# A machine that cannot keep up should run slower, not freeze while catching up.
MAX_CATCH_UP_SECONDS = 0.25     # simulated debt older than this is dropped
MAX_STEP_SHARE = 0.7            # part of each frame that may go to the engine

MAX_CLOSED_PER_FRAME = 100      # a browser further behind gets a new snapshot instead
WARMUP_CHUNK_TICKS = 25         # let the web server breathe this often while warming up


def newest_events(events, count):
    """The newest events, plus all older trades of the player, so a page reload keeps them on the chart."""
    old, new = events[:-count], events[-count:]
    return [event for event in old if event["kind"] == "player"] + new


class Client:
    """What one browser has already received."""

    def __init__(self):
        self.session = None       # the market of the last snapshot, None before the first
        self.closed_sent = 0
        self.last_trade = 0
        self.last_event = 0
        self.last_big_trade = 0
        self.answers = deque(maxlen=20)
        self.frame_due = True
        self.wake = asyncio.Event()

    def ask_for_frame(self):
        self.frame_due = True
        self.wake.set()

    def add_error(self, message, ref=None):
        self._answer({"type": "error", "message": message}, ref)

    def add_done(self, ref):
        self._answer({"type": "done"}, ref)

    def _answer(self, answer, ref):
        # `ref` is the number the page gave its command, so it knows which one this is about.
        self.answers.append(answer if ref is None else {**answer, "ref": ref})
        self.wake.set()


class LiveMarket:
    def __init__(self, cfg, engine_factory, mode=None, seed=None):
        self.cfg = cfg
        self.engine_factory = engine_factory
        self.first_mode = mode
        self.first_seed = seed if seed is not None else cfg.RANDOM_SEED

        self.session = None
        self.running = True
        self.speed = cfg.SPEEDS[0]
        self.wall_reaction = getattr(cfg, "WALL_REACTION", True)
        self.pending_reset = None      # {"mode", "seed"} until the loop picks it up
        self.clients = set()

        self._ticks_owed = 0.0
        self._shared = None            # shared frame parts, rebuilt only after a change

    # --- starting and resetting ----------------------------------------------

    async def start(self):
        self.session = await self._new_session(self.first_mode, self.first_seed)

    async def _new_session(self, mode, seed):
        # Pick the seed here, so the page can show it and the user can replay the run.
        if seed is None:
            seed = random.SystemRandom().randrange(1_000_000)
        engine = self.engine_factory(config=self.cfg, seed=seed, mode=mode)
        engine.set_wall_reaction(self.wall_reaction)
        session = MarketSession(engine, seed, self.cfg)

        # Run some history first, so the chart is not empty.
        ticks = getattr(self.cfg, "WARMUP_CANDLES", 120) * self.cfg.CANDLE_SIZE
        for i in range(ticks):
            session.step()
            if i % WARMUP_CHUNK_TICKS == 0:
                await asyncio.sleep(0)
        engine.set_wall_reaction(self.wall_reaction)   # it may have been switched meanwhile
        return session

    async def _do_reset(self):
        request = self.pending_reset
        try:
            self.session = await self._new_session(request["mode"], request["seed"])
        except Exception:
            log.exception("The reset failed, keeping the old market")
            self.tell_everyone("The reset failed, so the old market is still here.")
        # A newer reset may have arrived during the warm-up. Leave that one waiting.
        if self.pending_reset is request:
            self.pending_reset = None
        self._ticks_owed = 0.0
        self.changed()

    # --- real time -----------------------------------------------------------

    async def run_forever(self):
        frame_time = 1 / self.cfg.FRAMES_PER_SECOND
        last = time.perf_counter()
        next_frame = last
        while True:
            try:
                if self.pending_reset:
                    await self._do_reset()
                    last = time.perf_counter()
                now = time.perf_counter()
                if self.advance(now - last):
                    self.changed()
                last = now
            except Exception:
                # Without this the market would stop silently while the page looks alive.
                log.exception("The market stopped because of an error")
                self.running = False
                self.changed()
                self.tell_everyone("The market stopped because of an internal error. Try a reset.")
                last = time.perf_counter()

            # Aim at fixed frame times. If we are late, restart the rhythm from now.
            next_frame = max(next_frame + frame_time, time.perf_counter())
            await asyncio.sleep(next_frame - time.perf_counter())

    def advance(self, elapsed):
        """Run the ticks that fit in `elapsed` real seconds. Returns how many ran."""
        if not self.running:
            self._ticks_owed = 0.0
            return 0
        rate = self.speed * self.cfg.TICKS_PER_SECOND
        self._ticks_owed = min(self._ticks_owed + elapsed * rate, max(1.0, rate * MAX_CATCH_UP_SECONDS))
        stop_at = time.perf_counter() + MAX_STEP_SHARE / self.cfg.FRAMES_PER_SECOND
        done = 0
        # Half a tick is enough: waiting for a full one makes 1x stutter, because frames
        # never come at exactly the same distance. The debt goes below zero, so the speed stays right.
        while self._ticks_owed >= 0.5:
            self.session.step()
            self._ticks_owed -= 1
            done += 1
            if time.perf_counter() > stop_at:
                break
        return done

    # --- commands ------------------------------------------------------------

    def execute(self, command):
        """Carry out a checked command. ValueError means the user asked for something not allowed."""
        kind = command["type"]
        if kind == "play":
            self.running = True
        elif kind == "pause":
            self.running = False
        elif kind == "speed":
            self.speed = command["value"]
            self._ticks_owed = 0.0
        elif kind == "reset":
            mode = command["mode"] or self.session.engine.mode
            self.pending_reset = {"mode": mode, "seed": command["seed"]}
        elif kind == "wallReaction":
            self.wall_reaction = command["enabled"]
            self.session.engine.set_wall_reaction(self.wall_reaction)
        elif self.pending_reset:
            # It would act on a market that is about to disappear.
            raise ValueError("The market is restarting. Try again in a moment.")
        else:
            self._engine_command(kind, command)
        self.changed()

    def _engine_command(self, kind, command):
        engine = self.session.engine
        if kind == "whale":
            engine.whale_action(command["kind"], command["side"], command["size"], command["price"])
        elif kind == "news":
            engine.trigger_news(command["direction"])
        elif kind == "order":
            engine.player_order(command["side"], command["order_type"], command["quantity"], command["price"])
        elif kind == "cancel":
            engine.player_cancel(command["id"])
        elif kind == "closePosition":
            engine.player_close()

    # --- messages ------------------------------------------------------------

    def changed(self):
        """Something new to show: every browser gets a frame when it is ready for one."""
        self._shared = None
        for client in self.clients:
            client.ask_for_frame()

    def tell_everyone(self, message):
        for client in self.clients:
            client.add_error(message)

    def next_message(self, client):
        """
        The snapshot or frame this browser needs now.

        Each browser has its own position, and messages are built only when it can take one.
        So a slow browser gets fewer but fuller frames, and never holds up the others.
        """
        session = self.session
        closed = session.closed_since(client.closed_sent) if client.session is session else None
        if closed is None or len(closed) > MAX_CLOSED_PER_FRAME:
            return self._snapshot(client)
        return self._frame(client, closed, TRADES_PER_FRAME, None)

    def _snapshot(self, client):
        session, cfg = self.session, self.cfg
        client.session = session
        client.closed_sent = session.closed_total
        client.last_trade = client.last_event = client.last_big_trade = 0
        history = list(session.history)
        frame = self._frame(client, [], TRADES_IN_SNAPSHOT, EVENTS_IN_SNAPSHOT)
        return {
            "type": "snapshot",
            "config": {
                "ticksPerSecond": cfg.TICKS_PER_SECOND,
                "candleTicks": cfg.CANDLE_SIZE,
                "candleSeconds": session.candle_seconds,
                "speeds": list(cfg.SPEEDS),
                "modes": ["calm", "wild"],
                "bucket": cfg.BOOK_BUCKET,
                "whaleSize": cfg.WHALE_DEFAULT_SIZE,
                "whaleMaxSize": cfg.WHALE_MAX_SIZE,
                "bigTradeSize": cfg.BIG_TRADE_SIZE,
            },
            "status": frame["status"],
            "candles": [entry["candle"] for entry in history[-cfg.MAX_CANDLES_SENT:]],
            "bookHistory": [entry["book"] for entry in history[-cfg.MAX_BOOK_HISTORY:]],
            "frame": frame,
        }

    def _frame(self, client, closed, max_trades, max_events):
        session = self.session
        if self._shared is None:
            self._shared = session.shared_frame()
        trades = session.engine.book.trades_since(client.last_trade)
        events = session.engine.events_since(client.last_event)
        big_trades = session.big_trades_since(client.last_big_trade)
        if big_trades:
            client.last_big_trade = big_trades[-1]["id"]
        if trades:
            client.last_trade = trades[-1].id
        if events:
            client.last_event = events[-1]["id"]
        client.closed_sent = session.closed_total
        return {
            "type": "frame",
            "status": self.status(),
            **self._shared,
            "closed": closed,
            "trades": session.trades_json(trades[-max_trades:]),
            "bigTrades": big_trades,
            "events": newest_events(events, max_events) if max_events else events,
        }

    def status(self):
        return {
            "tick": self.session.engine.tick,
            "running": self.running,
            "speed": self.speed,
            "mode": self.session.engine.mode,
            "wallReaction": self.wall_reaction,
            "seed": self.session.seed,
        }
