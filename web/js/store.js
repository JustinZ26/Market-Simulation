import { packBook } from './book-math.js';
import { LIMITS } from './settings.js';

/** Everything the page knows about the market. It only stores data and never draws. */
export class MarketStore {
  constructor() {
    this.ready = false;
  }

  /** A snapshot replaces everything, so an old market can never mix with a new one. */
  load(snapshot) {
    this.config = snapshot.config;
    this.candles = snapshot.candles.slice(-LIMITS.candles);
    this.books = snapshot.bookHistory.slice(-LIMITS.candles).map((b) => packBook(b, this.config.bucket));
    this.trades = [];
    this.events = [];
    this.myTrades = [];
    this.bigTrades = [];
    this.version = 0; // goes up when events change, so views know when to redraw
    const first = this.candles[0] ?? snapshot.frame.candle;
    this.firstPrice = first?.open ?? snapshot.frame.price;
    this.startTime = this.#findStartTime(snapshot);
    this.apply(snapshot.frame);
    this.ready = true;
  }

  /** Add one frame. Returns what is new in it: closed candles with their books, events and big trades. */
  apply(frame) {
    const closed = [];
    for (const { candle, book } of frame.closed ?? []) {
      // A frame can repeat a candle that the snapshot already had. Adding it twice would double its volume.
      const last = this.candles[this.candles.length - 1];
      if (last && candle.time <= last.time) continue;
      const packed = packBook({ ...book, time: candle.time }, this.config.bucket);
      this.candles.push(candle);
      this.books.push(packed);
      closed.push({ candle, book: packed });
    }

    this.status = frame.status;
    this.price = frame.price;
    this.bestBid = frame.bestBid;
    this.bestAsk = frame.bestAsk;
    this.candle = frame.candle;
    this.book = packBook({ time: 0, ...frame.book }, this.config.bucket);
    this.groups = frame.groups;
    this.player = frame.player;
    this.#addNew(this.trades, frame.trades, LIMITS.trades);
    const newEvents = this.#addNew(this.events, frame.events, LIMITS.events);
    if (newEvents.length) this.version++;
    const newBigTrades = this.#addNew(this.bigTrades, frame.bigTrades, LIMITS.bigTrades);
    this.#addNew(this.myTrades, frame.events.filter((e) => e.kind === 'player'), LIMITS.myTrades);

    const trimmed = this.candles.length > LIMITS.candles + LIMITS.trimBy;
    if (trimmed) {
      this.candles = this.candles.slice(-LIMITS.candles);
      const oldest = this.candles[0].time;
      this.books = this.books.filter((b) => b.time >= oldest);
    }
    return { closed, trimmed, newEvents, newBigTrades };
  }

  /** Trades and events only carry a tick, so we turn the tick into the time of its candle. */
  timeOfTick(tick) {
    const { candleTicks, candleSeconds } = this.config;
    return this.startTime + Math.floor(Math.max(0, tick - 1) / candleTicks) * candleSeconds;
  }

  /** The exact market second of a tick, for lists. */
  clockOfTick(tick) {
    return this.startTime + tick / this.config.ticksPerSecond;
  }

  #findStartTime({ config, candles, frame }) {
    const { candleTicks, candleSeconds } = config;
    const finished = Math.floor(frame.status.tick / candleTicks);
    const last = candles[candles.length - 1];
    if (last) return last.time - (finished - 1) * candleSeconds;
    return frame.candle?.time ?? 0;
  }

  /** Both lists are oldest first. Ids always go up, so an id we have seen is skipped. Returns the new ones. */
  #addNew(list, items, limit) {
    const lastId = list[list.length - 1]?.id ?? -Infinity;
    const fresh = (items ?? []).filter((item) => item.id > lastId);
    list.push(...fresh);
    if (list.length > limit) list.splice(0, list.length - limit);
    return fresh;
  }
}
