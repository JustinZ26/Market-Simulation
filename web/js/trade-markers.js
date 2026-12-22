// Small triangles on the chart where you bought (pointing up) and sold (pointing down).

import { COLORS } from './settings.js';
import { windowStart } from './timeframes.js';

const HALF_WIDTH = 6;
const HEIGHT = 9;
const GAP = 2; // between the tip and the price it points at

export class TradeMarkers {
  constructor() {
    this.visible = true;
    this.items = [];
    this.drawn = [];
    this.view = { zOrder: () => 'top', renderer: () => ({ draw: (target) => this.#draw(target) }) };
  }

  // Called by the chart library.
  attached({ chart, series }) {
    this.chart = chart;
    this.series = series;
  }

  paneViews() {
    return [this.view];
  }

  /** Trades on the same side of one candle become one marker at their average price. */
  setTrades(trades, timeOf, bars, seconds) {
    const joined = new Map();
    for (const { tick, side, price, size } of trades) {
      if (!bars.length) break;
      const index = (windowStart(timeOf(tick), seconds) - bars[0].time) / seconds;
      if (index < 0 || index >= bars.length) continue;
      const key = `${index} ${side}`;
      const item = joined.get(key) ?? { index, side, size: 0, cost: 0, count: 0 };
      item.size += size;
      item.cost += size * price;
      item.count++;
      item.tick = tick;
      joined.set(key, item);
    }
    this.items = [...joined.values()].map((item) => ({ ...item, price: item.cost / item.size }));
  }

  markerAt(x, y) {
    if (!this.visible) return null;
    return this.drawn.find((m) => Math.abs(x - m.x) <= HALF_WIDTH + 3 && Math.abs(y - m.y) <= HEIGHT / 2 + 4) ?? null;
  }

  #draw(target) {
    this.drawn = [];
    if (!this.visible || !this.items.length) return;
    target.useMediaCoordinateSpace(({ context, mediaSize }) => {
      context.lineJoin = 'round';
      context.lineWidth = 1.5;
      context.strokeStyle = COLORS.you; // a white edge, because the candles have the same colors
      for (const item of this.items) {
        const x = this.chart.timeScale().logicalToCoordinate(item.index);
        const tip = this.series.priceToCoordinate(item.price);
        if (x == null || tip == null || x < -HALF_WIDTH || x > mediaSize.width + HALF_WIDTH) continue;
        const down = item.side === 'buy' ? 1 : -1; // a buy sits below its price and points up
        const top = tip + GAP * down;
        const base = top + HEIGHT * down;
        context.beginPath();
        context.moveTo(x, top);
        context.lineTo(x + HALF_WIDTH, base);
        context.lineTo(x - HALF_WIDTH, base);
        context.closePath();
        context.fillStyle = item.side === 'buy' ? COLORS.buy : COLORS.sell;
        context.fill();
        context.stroke();
        this.drawn.push({ ...item, x, y: (top + base) / 2 });
      }
    });
  }
}
