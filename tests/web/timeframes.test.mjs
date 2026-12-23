import assert from 'node:assert/strict';
import test from 'node:test';
import { appendCandle, combineCandles, liveCandle, windowStart } from '../../web/js/timeframes.js';

const candle = (time, open, high, low, close, volume = 1) => ({ time, open, high, low, close, volume });

test('windows are aligned to the clock', () => {
  assert.equal(windowStart(119, 60), 60);
  assert.equal(windowStart(120, 60), 120);
});

test('small candles become one big candle', () => {
  const result = combineCandles([
    candle(60, 10, 12, 9, 11, 5), candle(65, 11, 15, 11, 14, 6), candle(70, 14, 14, 8, 9, 7),
    candle(75, 9, 10, 9, 10, 1),
  ], 15);
  assert.deepEqual(result, [candle(60, 10, 15, 8, 9, 18), candle(75, 9, 10, 9, 10, 1)]);
});

test('a first candle in the middle of a window still starts at the window', () => {
  assert.equal(combineCandles([candle(70, 1, 1, 1, 1)], 60)[0].time, 60);
});

test('appending returns the candle that changed and leaves the input alone', () => {
  const base = candle(60, 10, 12, 9, 11);
  const list = combineCandles([base], 15);
  const changed = appendCandle(list, candle(65, 11, 20, 11, 19), 15);
  assert.equal(changed, list[0]);
  assert.equal(list.length, 1);
  assert.equal(base.high, 12);
});

test('the live candle joins the unfinished part only inside its own window', () => {
  const closed = candle(60, 10, 12, 9, 11, 5);
  assert.deepEqual(liveCandle(closed, candle(65, 11, 13, 11, 13, 2), 15), candle(60, 10, 13, 9, 13, 7));
  assert.deepEqual(liveCandle(closed, candle(80, 11, 13, 11, 13, 2), 15), candle(75, 11, 13, 11, 13, 2));
  assert.equal(liveCandle(closed, null, 15), closed);
  assert.equal(liveCandle(undefined, null, 15), null);
});
