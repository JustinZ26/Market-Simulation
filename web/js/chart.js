import {
  CandlestickSeries, ColorType, createChart, CrosshairMode, HistogramSeries, LineStyle,
} from '../vendor/lightweight-charts.standalone.production.mjs';
import { BigTrades } from './big-trades.js';
import { EventBadges } from './event-badges.js';
import { element, formatClock, formatPrice, formatSigned, formatSize, GROUP_NAMES } from './format.js';
import { depthWidth, OrderBookLayer } from './orderbook-layer.js';
import { COLORS, DEPTH } from './settings.js';
import { appendCandle, combineCandles, liveCandle } from './timeframes.js';
import { TradeMarkers } from './trade-markers.js';

const volumeColor = (bar) => (bar.close >= bar.open ? COLORS.buy : COLORS.sell) + '59'; // 59 = 35% visible

/** The main chart: candles, volume, order book, event badges and your own lines. */
export class MarketChart {
  constructor({ container, readout, tooltip, latestButton }) {
    this.container = container;
    this.readout = readout;
    this.tooltip = tooltip;
    this.latestButton = latestButton;
    this.seconds = 5;
    this.closedBars = []; // finished base candles, combined to the timeframe
    this.bars = []; // the same, plus the unfinished candle: exactly what is on screen
    this.playerLines = new Map();
    this.pointer = null;

    this.chart = createChart(container, {
      autoSize: true,
      // The market has its own clock, so a calendar date would only confuse.
      localization: { timeFormatter: formatClock },
      layout: {
        background: { type: ColorType.Solid, color: COLORS.background },
        textColor: COLORS.text,
        fontFamily: '"Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif',
        fontSize: 12,
        attributionLogo: true,
      },
      grid: { vertLines: { color: COLORS.grid }, horzLines: { color: COLORS.grid } },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: { color: COLORS.crosshair, labelBackgroundColor: COLORS.border },
        horzLine: { color: COLORS.crosshair, labelBackgroundColor: COLORS.border },
      },
      rightPriceScale: { borderColor: COLORS.border, scaleMargins: { top: 0.1, bottom: 0.17 }, minimumWidth: 68 },
      timeScale: {
        borderColor: COLORS.border, timeVisible: true, secondsVisible: true, barSpacing: 9, minBarSpacing: 1,
      },
    });
    this.candles = this.chart.addSeries(CandlestickSeries, {
      upColor: COLORS.buy, downColor: COLORS.sell,
      borderUpColor: COLORS.buyText, borderDownColor: COLORS.sellText,
      wickUpColor: COLORS.buyText, wickDownColor: COLORS.sellText,
      priceFormat: { type: 'price', precision: 2, minMove: 0.01 },
    });
    this.volume = this.chart.addSeries(HistogramSeries, {
      priceScaleId: 'volume', priceFormat: { type: 'volume' }, lastValueVisible: false, priceLineVisible: false,
    });
    this.chart.priceScale('volume').applyOptions({ scaleMargins: { top: 0.86, bottom: 0 } });

    this.book = new OrderBookLayer();
    this.badges = new EventBadges();
    this.trades = new TradeMarkers();
    this.bigTrades = new BigTrades();
    this.candles.attachPrimitive(this.book);
    this.candles.attachPrimitive(this.badges);
    this.candles.attachPrimitive(this.bigTrades);
    this.candles.attachPrimitive(this.trades);

    this.chart.subscribeCrosshairMove((event) => {
      this.pointer = event.point && event.paneIndex === 0 ? { ...event.point } : null;
      this.#showPointerInfo();
    });
    this.chart.timeScale().subscribeVisibleLogicalRangeChange(() => this.#updateLatestButton());
    latestButton.addEventListener('click', () => this.goToLatest());
    container.addEventListener('keydown', (event) => this.#onKey(event));
    new ResizeObserver(() => this.#reserveDepthRoom()).observe(container);
  }

  /** Draw everything again: new market, new timeframe, or after old candles were dropped. */
  reload(store, { keepView = false } = {}) {
    // The view is stored as a distance from the newest candle, which old candles cannot change.
    const position = this.chart.timeScale().scrollPosition();
    const oldNewest = this.bars[this.bars.length - 1]?.time;
    this.store = store;
    this.closedBars = combineCandles(store.candles, this.seconds);
    this.#refreshBars();
    this.candles.setData(this.bars);
    this.volume.setData(this.bars.map((b) => ({ time: b.time, value: b.volume, color: volumeColor(b) })));
    this.book.load({
      books: store.books, bars: this.bars, seconds: this.seconds,
      baseSeconds: store.config.candleSeconds, bucket: store.config.bucket,
    });
    this.#updateOverlays();
    if (keepView) {
      const added = position < 0 ? (this.bars[this.bars.length - 1].time - oldNewest) / this.seconds : 0;
      this.chart.timeScale().scrollToPosition(position - added, false);
      return;
    }
    this.#resetZoom();
    this.goToLatest({ animate: false });
  }

  setTimeframe(seconds) {
    this.seconds = seconds;
    this.chart.applyOptions({ timeScale: { secondsVisible: seconds < 60 } });
    if (!this.store) return;
    this.reload(this.store);
  }

  /** Add one frame. Only the last candle changes, so this stays cheap however long the history is. */
  update(store, { closed, trimmed, newBigTrades }) {
    this.bigTrades.announce(newBigTrades);
    if (trimmed) {
      this.reload(store, { keepView: true });
      return;
    }
    const changed = new Map();
    for (const { candle, book } of closed) {
      const bar = appendCandle(this.closedBars, candle, this.seconds);
      changed.set(bar.time, bar);
      this.book.append(book);
    }
    const live = liveCandle(this.closedBars[this.closedBars.length - 1], store.candle, this.seconds);
    if (live) changed.set(live.time, live);
    for (const bar of changed.values()) {
      const last = this.bars[this.bars.length - 1];
      if (last?.time === bar.time) this.bars[this.bars.length - 1] = bar;
      else this.bars.push(bar);
      this.candles.update(bar);
      this.volume.update({ time: bar.time, value: bar.volume, color: volumeColor(bar) });
    }
    this.#updateOverlays();
  }

  setLayer(name, visible) {
    if (name === 'heat') this.book.showHeat = visible;
    if (name === 'depth') this.book.showDepth = visible;
    if (name === 'events') this.badges.visible = visible;
    if (name === 'trades') this.trades.visible = visible;
    if (name === 'big') this.bigTrades.visible = visible;
    this.#reserveDepthRoom();
    this.book.redraw();
  }

  /** The size that counts as a wall right now, so other views can use the same rule. */
  get wallSize() {
    return this.book.wall;
  }

  flashLevel(side, price) {
    this.book.flashLevel(side, price);
  }

  goToLatest({ animate = true } = {}) {
    this.chart.priceScale('right').applyOptions({ autoScale: true });
    const offset = this.#rightRoom() / this.chart.timeScale().options().barSpacing;
    this.chart.timeScale().scrollToPosition(offset, animate);
  }

  #refreshBars() {
    this.bars = this.closedBars.slice();
    const live = liveCandle(this.bars[this.bars.length - 1], this.store.candle, this.seconds);
    if (!live) return;
    if (this.bars[this.bars.length - 1]?.time === live.time) this.bars.pop();
    this.bars.push(live);
  }

  #updateOverlays() {
    const { store } = this;
    const last = store.candles[store.candles.length - 1];
    const liveStart = last ? last.time + store.config.candleSeconds : store.startTime;
    this.book.setLive(store.book, store.price, liveStart);
    this.badges.setEvents(store.events, (event) => store.timeOfTick(event.tick), this.bars, this.seconds);
    const timeOf = (tick) => store.timeOfTick(tick);
    this.trades.setTrades(store.myTrades, timeOf, this.bars, this.seconds);
    this.bigTrades.setTrades(store.bigTrades, timeOf, this.bars, this.seconds, store.config.bigTradeSize);
    this.#updatePlayerLines(store.player);
    this.book.redraw();
    this.#showPointerInfo();
  }

  /** Your position and open orders as lines with a label on the price scale. */
  #updatePlayerLines(player) {
    const wanted = new Map();
    if (player.position !== 0 && player.avgPrice != null) {
      const side = player.position > 0 ? 'long' : 'short';
      wanted.set('position', {
        price: player.avgPrice, color: COLORS.you, lineStyle: LineStyle.Solid,
        title: `You ${side} ${formatSize(Math.abs(player.position))}`,
      });
    }
    for (const order of player.orders) {
      const isBuy = order.side === 'buy';
      wanted.set(order.id, {
        price: order.price, color: isBuy ? COLORS.buyText : COLORS.sellText, lineStyle: LineStyle.Dashed,
        title: `Your ${order.side} ${formatSize(order.remaining)}`,
      });
    }
    for (const [id, line] of this.playerLines) {
      if (wanted.has(id)) continue;
      this.candles.removePriceLine(line);
      this.playerLines.delete(id);
    }
    for (const [id, options] of wanted) {
      const line = this.playerLines.get(id);
      const all = { ...options, lineWidth: 1, axisLabelVisible: true, axisLabelTextColor: COLORS.background };
      if (!line) this.playerLines.set(id, this.candles.createPriceLine(all));
      else if (line.options().title !== options.title || line.options().price !== options.price) line.applyOptions(all);
    }
  }

  /** Empty space right of the last candle, so the depth bars do not cover it. */
  #rightRoom() {
    return this.book.showDepth ? depthWidth(this.chart.timeScale().width()) + DEPTH.chartGap : 40;
  }

  /** A useful amount of candles: 9 pixels each, or wider when there are only a few. */
  #resetZoom() {
    const free = this.chart.timeScale().width() - this.#rightRoom();
    const barSpacing = Math.max(9, Math.min(24, (free * 0.8) / Math.max(1, this.bars.length)));
    this.chart.timeScale().applyOptions({ barSpacing });
  }

  #reserveDepthRoom() {
    if (this.#isFollowing() && this.store) this.goToLatest({ animate: false });
  }

  #isFollowing() {
    return this.chart.timeScale().scrollPosition() >= 0;
  }

  #updateLatestButton() {
    this.latestButton.hidden = this.#isFollowing();
  }

  #onKey(event) {
    const scale = this.chart.timeScale();
    const actions = {
      ArrowLeft: () => scale.scrollToPosition(scale.scrollPosition() - 10, false),
      ArrowRight: () => scale.scrollToPosition(scale.scrollPosition() + 10, false),
      '+': () => scale.applyOptions({ barSpacing: Math.min(60, scale.options().barSpacing * 1.25) }),
      '-': () => scale.applyOptions({ barSpacing: Math.max(1, scale.options().barSpacing / 1.25) }),
      End: () => this.goToLatest(),
    };
    const action = actions[event.key === '=' ? '+' : event.key];
    if (!action) return;
    event.preventDefault();
    action();
  }

  /** The O/H/L/C line at the top left, and the hover box next to the pointer. */
  #showPointerInfo() {
    const newest = this.bars.length - 1;
    // Look the candle up again each time, because the chart can move under a still mouse.
    const index = this.pointer ? this.chart.timeScale().coordinateToLogical(this.pointer.x) ?? newest : newest;
    const bar = this.bars[Math.min(newest, Math.max(0, Math.round(index)))];
    if (bar) this.#showReadout(bar);
    const trade = this.pointer && this.trades.markerAt(this.pointer.x, this.pointer.y);
    const badge = this.pointer && !trade && this.badges.badgeAt(this.pointer.x, this.pointer.y);
    const big = this.pointer && !trade && !badge && this.bigTrades.tradeAt(this.pointer.x, this.pointer.y);
    const level = this.pointer && !trade && !badge && !big && this.book.levelAt(this.pointer.x, this.pointer.y);
    if (trade) this.#showTrade(trade);
    else if (badge) this.#showBadge(badge);
    else if (big) this.#showBigTrade(big);
    else if (level) this.#showLevel(level);
    else this.tooltip.hidden = true;
  }

  #showReadout(bar) {
    const change = ((bar.close - bar.open) / bar.open) * 100;
    const values = {
      time: formatClock(bar.time), open: formatPrice(bar.open), high: formatPrice(bar.high),
      low: formatPrice(bar.low), close: formatPrice(bar.close), volume: formatSize(bar.volume),
      change: `${formatSigned(change)}%`,
    };
    for (const [name, text] of Object.entries(values)) {
      const node = this.readout.querySelector(`[data-value="${name}"]`);
      if (node.textContent !== text) node.textContent = text;
    }
    this.readout.dataset.direction = bar.close >= bar.open ? 'up' : 'down';
  }

  #showLevel(level) {
    const who = level.side === 'buy' ? 'Buyers' : 'Sellers';
    const title = level.isWall ? `${level.side === 'buy' ? 'Buy' : 'Sell'} wall` : `${who} waiting`;
    let when = 'Waiting right now';
    if (!level.isLive) when = `${level.isAverage ? 'Average around' : 'Waiting at'} ${formatClock(level.time)}`;
    this.#showTooltip(level.side, title, [
      `${formatSize(level.size)} shares at ${formatPrice(level.price)}`, when,
    ]);
  }

  #showTrade({ side, size, price, count, tick }) {
    const lines = [`${formatSize(size)} shares at ${count > 1 ? 'an average of ' : ''}${formatPrice(price)}`];
    lines.push(count > 1 ? `${count} trades in this candle` : formatClock(this.store.clockOfTick(tick)));
    this.#showTooltip(side, side === 'buy' ? 'You bought' : 'You sold', lines);
  }

  #showBigTrade({ side, size, price, group, tick }) {
    this.#showTooltip(group === 'whale' ? 'whale' : side, `Big ${side === 'buy' ? 'buy' : 'sell'}`, [
      `${GROUP_NAMES[group] ?? group}: ${formatSize(size)} shares at once`,
      `Average price ${formatPrice(price)}`, formatClock(this.store.clockOfTick(tick)),
    ]);
  }

  #showBadge(badge) {
    const titles = { whale: 'Whale activity', news: 'News', breakout: 'Broken wall' };
    const newest = badge.events.slice(-5);
    const lines = newest.map((e) => `${formatClock(this.store.clockOfTick(e.tick))}  ${e.text}`);
    if (badge.events.length > newest.length) lines.unshift(`${badge.events.length - newest.length} earlier`);
    this.#showTooltip(badge.type, titles[badge.type], lines);
  }

  #showTooltip(kind, title, lines) {
    const { tooltip, pointer } = this;
    tooltip.dataset.kind = kind;
    tooltip.replaceChildren(element('strong', '', title), ...lines.map((line) => element('div', '', line)));
    tooltip.hidden = false;
    // Flip to the other side near an edge, so the box never leaves the chart.
    const { clientWidth, clientHeight } = this.container;
    const left = pointer.x + 16 + tooltip.offsetWidth > clientWidth ? pointer.x - tooltip.offsetWidth - 16 : pointer.x + 16;
    const top = Math.min(pointer.y + 14, clientHeight - tooltip.offsetHeight - 8);
    tooltip.style.transform = `translate(${Math.max(4, left)}px, ${Math.max(4, top)}px)`;
  }
}
