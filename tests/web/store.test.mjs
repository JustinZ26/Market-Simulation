import assert from 'node:assert/strict';
import test from 'node:test';
import { LIMITS } from '../../web/js/settings.js';
import { MarketStore } from '../../web/js/store.js';

const START = 1_700_000_000;
const config = { bucket: 0.05, candleTicks: 50, candleSeconds: 5, ticksPerSecond: 10 };
const candle = (i, open = 100) => ({ time: START + i * 5, open, high: open, low: open, close: open, volume: 1 });
const book = (i) => ({ time: START + i * 5, bids: [[99.95, i + 1]], asks: [[100.05, 1]] });
const closed = (i) => ({ candle: candle(i), book: book(i) });

function frame(tick, extra = {}) {
  return {
    type: 'frame', status: { tick }, price: 100, bestBid: 99.95, bestAsk: 100.05, candle: null,
    book: { bids: [[99.95, 3]], asks: [] }, closed: [], trades: [], bigTrades: [], events: [],
    groups: [], player: {}, ...extra,
  };
}

/** A page that connected after `count` closed candles. */
function loaded(count = 3, extra = {}) {
  const store = new MarketStore();
  store.load({
    config, frame: frame(count * 50 + 10, extra),
    candles: Array.from({ length: count }, (_, i) => candle(i, 100 + i)),
    bookHistory: Array.from({ length: count }, (_, i) => book(i)),
  });
  return store;
}

test('a snapshot fills the store', () => {
  const store = loaded();
  assert.ok(store.ready);
  assert.equal(store.candles.length, 3);
  assert.equal(store.firstPrice, 100);
  assert.equal(store.startTime, START);
  assert.equal(store.book.bids.sizes[0], 3);
});

test('a new snapshot throws the old market away', () => {
  const store = loaded(3, { events: [{ id: 9, kind: 'player' }], trades: [{ id: 50 }] });
  store.load({ config, candles: [], bookHistory: [], frame: frame(10, { candle: candle(0, 42), trades: [{ id: 1 }] }) });
  assert.equal(store.firstPrice, 42);
  assert.deepEqual([store.candles, store.events, store.myTrades], [[], [], []]);
  assert.deepEqual(store.trades, [{ id: 1 }]);
});

test('a closed candle is added once, even if a frame repeats it', () => {
  const store = loaded();
  const news = store.apply(frame(200, { closed: [closed(2), closed(3)] }));
  assert.deepEqual(news.closed.map((c) => c.candle.time), [START + 15]);
  assert.equal(store.candles.length, 4);
  assert.equal(store.books.length, 4);
});

test('trades and events with an old id are skipped', () => {
  const store = loaded(3, { trades: [{ id: 1 }, { id: 2 }], events: [{ id: 1, kind: 'wall' }] });
  const version = store.version;
  const news = store.apply(frame(161, {
    trades: [{ id: 2 }, { id: 3 }], bigTrades: [{ id: 1 }],
    events: [{ id: 1, kind: 'wall' }, { id: 2, kind: 'player' }, { id: 3, kind: 'margin' }],
  }));
  assert.deepEqual(store.trades.map((t) => t.id), [1, 2, 3]);
  assert.deepEqual(news.newEvents.map((e) => e.id), [2, 3]);
  assert.deepEqual(news.newBigTrades, [{ id: 1 }]);
  assert.deepEqual(store.myTrades.map((e) => e.id), [2]); // a margin call itself is not a trade
  assert.equal(store.version, version + 1);
  store.apply(frame(162));
  assert.equal(store.version, version + 1); // nothing new, so nothing to redraw
});

test('lists stay short and keep the newest', () => {
  const store = loaded();
  store.apply(frame(161, { trades: Array.from({ length: LIMITS.trades + 5 }, (_, i) => ({ id: i + 1 })) }));
  assert.equal(store.trades.length, LIMITS.trades);
  assert.equal(store.trades.at(-1).id, LIMITS.trades + 5);
});

test('old candles are trimmed together with their books', () => {
  const store = loaded(1);
  const many = LIMITS.candles + LIMITS.trimBy;
  const news = store.apply(frame(0, { closed: Array.from({ length: many }, (_, i) => closed(i + 1)) }));
  assert.ok(news.trimmed);
  assert.equal(store.candles.length, LIMITS.candles);
  assert.equal(store.books.length, LIMITS.candles);
  assert.equal(store.books[0].time, store.candles[0].time);
});

test('a tick becomes the time of its candle', () => {
  const store = loaded();
  assert.equal(store.timeOfTick(0), START);
  assert.equal(store.timeOfTick(1), START);
  assert.equal(store.timeOfTick(50), START); // the last tick still belongs to the candle it closes
  assert.equal(store.timeOfTick(51), START + 5);
  assert.equal(store.clockOfTick(25), START + 2.5);
});

test('the start time is right when only the newest candles were sent', () => {
  const store = new MarketStore();
  store.load({ config, candles: [candle(8), candle(9)], bookHistory: [], frame: frame(500) });
  assert.equal(store.startTime, START);
});
