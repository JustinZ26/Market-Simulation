// Pure functions that combine 5-second candles into larger ones.
// No page code in here, so they are easy to test on their own.

/** The start of the timeframe window that `time` falls in. Aligned to the clock, like TradingView. */
export function windowStart(time, seconds) {
  return Math.floor(time / seconds) * seconds;
}

/** Add a later candle to an earlier one. The open stays, the close is replaced. */
export function mergeCandles(first, next) {
  return {
    time: first.time,
    open: first.open,
    high: Math.max(first.high, next.high),
    low: Math.min(first.low, next.low),
    close: next.close,
    volume: first.volume + next.volume,
  };
}

/** Put one base candle at the end of a list of larger candles. Returns the candle that changed. */
export function appendCandle(list, candle, seconds) {
  const time = windowStart(candle.time, seconds);
  const last = list[list.length - 1];
  if (last && last.time === time) {
    list[list.length - 1] = mergeCandles(last, candle);
  } else {
    list.push({ ...candle, time });
  }
  return list[list.length - 1];
}

export function combineCandles(candles, seconds) {
  const list = [];
  for (const candle of candles) appendCandle(list, candle, seconds);
  return list;
}

/** The newest candle on screen: closed base candles in its window plus the unfinished one. */
export function liveCandle(lastClosed, unfinished, seconds) {
  if (!unfinished) return lastClosed ?? null;
  const time = windowStart(unfinished.time, seconds);
  if (lastClosed && lastClosed.time === time) return mergeCandles(lastClosed, unfinished);
  return { ...unfinished, time };
}
