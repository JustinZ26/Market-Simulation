import { PRICE_FLASH } from './settings.js';

const calmMotion = matchMedia('(prefers-reduced-motion: reduce)');

/** Lights up the big price when it moves much faster than usual for this market. */
export class PriceFlash {
  constructor(node) {
    this.node = node;
    this.clear();
  }

  clear() {
    this.seen = []; // recent [tick, price] pairs
    this.lastFlash = -Infinity;
  }

  update(store) {
    const { tick } = store.status;
    if (this.seen[this.seen.length - 1]?.[0] === tick) return; // paused
    this.seen.push([tick, store.price]);
    // Keep one pair that is old enough to compare with.
    while (this.seen.length > 2 && tick - this.seen[1][0] >= PRICE_FLASH.windowTicks) this.seen.shift();
    const [oldTick, oldPrice] = this.seen[0];
    const ticks = tick - oldTick;
    if (ticks < PRICE_FLASH.windowTicks || performance.now() - this.lastFlash < PRICE_FLASH.pauseMs) return;
    const move = store.price - oldPrice;
    if (move === 0 || Math.abs(move) < PRICE_FLASH.timesUsual * this.#usualMove(store, ticks)) return;
    this.lastFlash = performance.now();
    this.#flash(move > 0);
  }

  /** The average candle, made smaller for a shorter time. Random moves grow with the square root of time. */
  #usualMove({ candles, config }, ticks) {
    const recent = candles.slice(-PRICE_FLASH.candles);
    if (!recent.length) return Infinity;
    const average = recent.reduce((sum, c) => sum + Math.abs(c.close - c.open), 0) / recent.length;
    return average * Math.sqrt(ticks / config.candleTicks);
  }

  #flash(isUp) {
    const start = { backgroundColor: isUp ? '#2a9d8a' : '#e5484d' };
    const end = { backgroundColor: 'transparent' };
    if (!calmMotion.matches) {
      start.transform = 'scale(1.08)';
      end.transform = 'none';
    }
    this.node.animate([start, end], { duration: PRICE_FLASH.durationMs, easing: 'ease-out' });
  }
}
