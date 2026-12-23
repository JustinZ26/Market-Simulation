// Small badges at the bottom of the chart for whale moves, news and broken walls.
// Badges that would overlap are joined into one with a count, so the chart stays readable.

import { COLORS } from './settings.js';
import { windowStart } from './timeframes.js';

const WHALE_KINDS = new Set(['wall', 'spoof', 'cancel', 'market', 'iceberg', 'split']);
const STYLES = {
  whale: { letter: 'W', color: COLORS.whale, row: 0 },
  news: { letter: 'N', color: COLORS.news, row: 1 },
  breakout: { letter: 'B', color: COLORS.breakout, row: 2 },
};
const HEIGHT = 16;
const GAP = 4;
const LOGO_ROOM = 56; // keeps badges off the TradingView logo in the corner

export function badgeType(kind) {
  if (WHALE_KINDS.has(kind)) return 'whale';
  return STYLES[kind] ? kind : null;
}

export class EventBadges {
  constructor() {
    this.visible = true;
    this.items = [];
    this.drawn = [];
    this.view = { zOrder: () => 'top', renderer: () => ({ draw: (target) => this.#draw(target) }) };
  }

  attached({ chart, requestUpdate }) {
    this.chart = chart;
    this.redraw = requestUpdate;
  }

  paneViews() {
    return [this.view];
  }

  /** `timeOf` turns an event into market time. Bars are the candles on screen. */
  setEvents(events, timeOf, bars, seconds) {
    this.items = [];
    if (!bars.length) return;
    for (const event of events) {
      const type = badgeType(event.kind);
      if (!type) continue;
      let index = (windowStart(timeOf(event), seconds) - bars[0].time) / seconds;
      // Paused at the end of a candle, an event belongs to the next one, which may not exist yet.
      if (index === bars.length) index--;
      if (index >= 0 && index < bars.length) this.items.push({ type, index, event });
    }
  }

  badgeAt(x, y) {
    if (!this.visible) return null;
    return this.drawn.find((b) => Math.abs(x - b.x) <= b.width / 2 + 2 && Math.abs(y - b.y) <= HEIGHT / 2 + 3) ?? null;
  }

  #draw(target) {
    this.drawn = [];
    if (!this.visible || !this.items.length) return;
    target.useMediaCoordinateSpace(({ context, mediaSize }) => {
      context.font = '700 10px "Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif';
      context.textAlign = 'center';
      context.textBaseline = 'middle';
      for (const badge of this.#join(context, mediaSize)) {
        if (badge.type === 'news') {
          // News moves the whole market, so it also gets a thin line through the chart.
          context.strokeStyle = COLORS.news;
          context.globalAlpha = 0.45;
          context.setLineDash([3, 4]);
          context.beginPath();
          context.moveTo(Math.round(badge.x) + 0.5, 0);
          context.lineTo(Math.round(badge.x) + 0.5, badge.y - HEIGHT / 2);
          context.stroke();
          context.setLineDash([]);
          context.globalAlpha = 1;
        }
        context.beginPath();
        context.roundRect(badge.x - badge.width / 2, badge.y - HEIGHT / 2, badge.width, HEIGHT, 3);
        context.fillStyle = COLORS.background;
        context.fill();
        context.strokeStyle = STYLES[badge.type].color;
        context.stroke();
        context.fillStyle = STYLES[badge.type].color;
        context.fillText(badge.text, badge.x, badge.y + 0.5);
        this.drawn.push(badge);
      }
    });
  }

  #join(context, { width, height }) {
    const badges = [];
    const lastOf = {};
    for (const { type, index, event } of this.items) {
      const x = this.chart.timeScale().logicalToCoordinate(index);
      if (x == null || x < LOGO_ROOM || x > width + 20) continue;
      const last = lastOf[type];
      if (last && x - last.x < last.width + GAP) {
        last.events.push(event);
      } else {
        lastOf[type] = { type, x, y: height - 14 - STYLES[type].row * (HEIGHT + GAP), width: 28, events: [event] };
        badges.push(lastOf[type]);
      }
    }
    for (const badge of badges) {
      const count = badge.events.length;
      badge.text = STYLES[badge.type].letter + (count > 1 ? ` ${count}` : '');
      badge.width = Math.max(HEIGHT, context.measureText(badge.text).width + 9);
    }
    return badges;
  }
}
