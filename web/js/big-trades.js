// Circles on the chart for big trades: a bigger circle means more shares.

import { BIG_TRADES, COLORS } from './settings.js';
import { windowStart } from './timeframes.js';

const calmMotion = matchMedia('(prefers-reduced-motion: reduce)');

function radius(size, smallestSize) {
  // The area grows with the size, so a trade of 4 times the shares looks 4 times as big.
  const r = Math.sqrt(size / smallestSize) * BIG_TRADES.smallestRadius;
  return Math.max(BIG_TRADES.smallestRadius, Math.min(BIG_TRADES.largestRadius, r));
}

export class BigTrades {
  constructor() {
    this.visible = true;
    this.items = [];
    this.drawn = [];
    this.arrived = new Map(); // trade id -> when it came in, only while its ring is spreading
    this.view = { zOrder: () => 'top', renderer: () => ({ draw: (target) => this.#draw(target) }) };
  }

  // Called by the chart library.
  attached({ chart, series, requestUpdate }) {
    this.chart = chart;
    this.series = series;
    this.redraw = requestUpdate;
  }

  paneViews() {
    return [this.view];
  }

  /** Only the biggest one per side of a candle is shown, so long timeframes stay readable. */
  setTrades(trades, timeOf, bars, seconds, smallestSize) {
    this.smallestSize = smallestSize;
    const biggest = new Map();
    for (const trade of trades) {
      if (!bars.length) break;
      const index = (windowStart(timeOf(trade.tick), seconds) - bars[0].time) / seconds;
      if (index < 0 || index >= bars.length) continue;
      const key = `${index} ${trade.side}`;
      if (!(biggest.get(key)?.size >= trade.size)) biggest.set(key, { ...trade, index });
    }
    this.items = [...biggest.values()];
  }

  /** A ring spreads out from each new trade, so you notice it. */
  announce(trades) {
    if (!trades.length || calmMotion.matches) return;
    const isRunning = this.arrived.size > 0;
    for (const { id } of trades) this.arrived.set(id, performance.now());
    if (!isRunning) this.#animate();
  }

  tradeAt(x, y) {
    if (!this.visible) return null;
    // The smallest circle wins, because it can lie on top of a big one.
    return this.drawn.filter((t) => Math.hypot(x - t.x, y - t.y) <= t.r + 2).sort((a, b) => a.r - b.r)[0] ?? null;
  }

  #animate() {
    const now = performance.now();
    for (const [id, start] of this.arrived) if (now - start > BIG_TRADES.ringMs) this.arrived.delete(id);
    this.redraw();
    if (this.arrived.size) requestAnimationFrame(() => this.#animate());
  }

  #draw(target) {
    this.drawn = [];
    if (!this.visible || !this.items.length) return;
    target.useMediaCoordinateSpace(({ context, mediaSize }) => {
      const now = performance.now();
      for (const item of this.items) {
        const x = this.chart.timeScale().logicalToCoordinate(item.index);
        const y = this.series.priceToCoordinate(item.price);
        const r = radius(item.size, this.smallestSize);
        if (x == null || y == null || x < -r || x > mediaSize.width + r) continue;
        const circle = (size) => {
          context.beginPath();
          context.arc(x, y, size, 0, Math.PI * 2);
        };
        circle(r);
        context.fillStyle = item.side === 'buy' ? COLORS.buyText : COLORS.sellText;
        context.globalAlpha = 0.35;
        context.fill();
        context.globalAlpha = 1;
        context.lineWidth = 1.5;
        context.strokeStyle = item.group === 'whale' ? COLORS.whale : context.fillStyle;
        context.stroke();
        const start = this.arrived.get(item.id);
        if (start != null) {
          const age = Math.min(1, (now - start) / BIG_TRADES.ringMs);
          circle(r + age * BIG_TRADES.ringReach);
          context.globalAlpha = 1 - age;
          context.stroke();
          context.globalAlpha = 1;
        }
        this.drawn.push({ ...item, x, y, r });
      }
    });
  }
}
