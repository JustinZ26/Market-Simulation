// Draws the order book on the chart: heat lines through time and depth bars at the right edge.
// It is a "series primitive", which is how Lightweight Charts lets us draw on its own canvas.

import {
  averageBooks, barLength, brightness, groupSide, priceStep, sizeAt, stepsPerBar, wallSize,
} from './book-math.js';
import { formatSize } from './format.js';
import { BOOK_COLUMN_SECONDS, COLORS, DEPTH, HEAT, WALL_FLASH_MS } from './settings.js';
import { windowStart } from './timeframes.js';

const SHADES = 256;
const MAX_ROWS = 4000; // protects memory when someone zooms the price scale very far out
const calmMotion = matchMedia('(prefers-reduced-motion: reduce)');
const clamp = (n, low, high) => Math.max(low, Math.min(high, n));
const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

/** One ready-made pixel value per shade, so drawing does no color math per cell. */
function makeShades(hex) {
  const [r, g, b] = rgb(hex);
  return Uint32Array.from({ length: SHADES }, (_, i) => ((i << 24) | (b << 16) | (g << 8) | r) >>> 0);
}

export class OrderBookLayer {
  constructor() {
    this.showHeat = true;
    this.showDepth = true;
    this.columns = [];
    this.lastBooks = []; // the saves inside the newest column, needed to average it again
    this.live = null;
    this.wall = 1;
    this.flash = null;
    this.dataVersion = 0;
    this.shades = { bids: makeShades(COLORS.buy), asks: makeShades(COLORS.sell) };
    // Two small pictures with one pixel per price step and column. Stretching a row of pixels is
    // much faster than drawing every little line, which keeps the chart smooth.
    this.pictures = [document.createElement('canvas'), document.createElement('canvas')];
    this.pictureKey = '';
    this.view = { zOrder: () => 'bottom', renderer: () => ({ draw: (target) => this.#draw(target) }) };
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

  /** Make room on the price scale for the book, not only for the candles. */
  autoscaleInfo(first, last) {
    if (!this.live || !this.bars.length || !(this.showHeat || this.showDepth)) return null;
    let low = Infinity;
    let high = -Infinity;
    const from = Math.max(0, Math.floor(first));
    const to = Math.min(this.bars.length - 1, Math.ceil(last));
    for (let i = from; i <= to; i++) {
      low = Math.min(low, this.bars[i].low);
      high = Math.max(high, this.bars[i].high);
    }
    if (low > high) return null;
    const room = this.bucket * 8;
    low -= room;
    high += room;
    if (last >= this.bars.length - 1) {
      // Walls close to the price are the main thing to see, so keep them on screen.
      const reach = this.price * 0.02;
      for (const side of [this.live.bids, this.live.asks]) {
        for (let i = 0; i < side.steps.length; i++) {
          const price = side.steps[i] * this.bucket;
          if (side.sizes[i] < this.wall || Math.abs(price - this.price) > reach) continue;
          low = Math.min(low, price - this.bucket * 2);
          high = Math.max(high, price + this.bucket * 2);
        }
      }
    }
    return { priceRange: { minValue: low, maxValue: high } };
  }

  /** Start again with a full history (new market or new timeframe). `bars` is shared with the chart. */
  load({ books, bars, seconds, baseSeconds, bucket }) {
    this.bars = bars;
    this.seconds = seconds;
    this.baseSeconds = baseSeconds;
    this.bucket = bucket;
    this.columnSeconds = Math.max(baseSeconds, BOOK_COLUMN_SECONDS[seconds] ?? baseSeconds);
    this.columns = [];
    this.lastBooks = [];
    for (const book of books) this.append(book);
    this.scaleAge = 0;
    this.needsNewScale = true;
    this.flash = null;
  }

  /** Blink around a price for a moment, so you see where your order landed. */
  flashLevel(side, price) {
    this.flash = { side, step: priceStep(price, this.bucket, side === 'buy'), start: performance.now() };
    const animate = () => {
      if (!this.flash) return;
      if (performance.now() - this.flash.start > WALL_FLASH_MS) this.flash = null;
      this.redraw();
      requestAnimationFrame(animate);
    };
    animate();
  }

  append(book) {
    const time = windowStart(book.time, this.columnSeconds);
    const last = this.columns[this.columns.length - 1];
    if (last?.time === time) {
      this.lastBooks.push(book);
      this.columns[this.columns.length - 1] = averageBooks(this.lastBooks, time);
    } else {
      this.lastBooks = [book];
      this.columns.push(averageBooks(this.lastBooks, time));
    }
    this.dataVersion++;
  }

  setLive(book, price, liveStart) {
    this.live = book;
    this.price = price;
    this.liveStart = liveStart;
    this.#updateScale();
  }

  /** What is waiting at this spot? Used by the hover box. */
  levelAt(x, y) {
    if (!this.live || !this.bars.length || !(this.showHeat || this.showDepth)) return null;
    const map = this.#mapping();
    if (!map) return null;
    const time = map.t0 + (x - map.x0) / map.pxPerSecond;
    const isLive = time >= this.liveStart;
    if (!isLive && !this.showHeat) return null;
    const book = isLive ? this.live : this.columns[this.#columnIndex(time)];
    if (!book || (!isLive && time >= book.time + this.columnSeconds)) return null;

    const exact = (y - map.y0) / map.pxPerStep;
    const reach = Math.max(0.5, 5 / Math.abs(map.pxPerStep)); // at least 5 pixels, so thin lines are easy to hit
    let best = null;
    for (const [side, levels] of [['buy', book.bids], ['sell', book.asks]]) {
      for (let step = Math.ceil(exact - reach); step <= exact + reach; step++) {
        const size = sizeAt(levels, step);
        const distance = Math.abs(step - exact);
        if (size > 0 && (!best || distance < best.distance)) best = { side, step, size, distance };
      }
    }
    if (!best) return null;
    return {
      side: best.side,
      size: best.size,
      price: best.step * this.bucket,
      isWall: best.size >= this.wall,
      isLive,
      time: isLive ? null : book.time,
      isAverage: !isLive && this.columnSeconds > this.baseSeconds,
      y: map.y0 + best.step * map.pxPerStep,
    };
  }

  /** Time and price are both straight lines on the chart, so two points give the whole mapping. */
  #mapping() {
    const scale = this.chart.timeScale();
    const left = scale.logicalToCoordinate(0);
    const right = scale.logicalToCoordinate(100);
    const y0 = this.series.priceToCoordinate(0);
    const y1 = this.series.priceToCoordinate(1000 * this.bucket);
    if (left == null || right == null || y0 == null || y1 == null) return null;
    const spacing = (right - left) / 100;
    return {
      t0: this.bars[0].time,
      x0: left - spacing / 2, // a candle is centered on its spot, so its window starts half a step earlier
      pxPerSecond: spacing / this.seconds,
      y0,
      pxPerStep: (y1 - y0) / 1000, // negative, because y grows downwards
    };
  }

  /** The last column that starts at or before `time`, or -1. */
  #columnIndex(time) {
    let low = 0;
    let high = this.columns.length;
    while (low < high) {
      const middle = (low + high) >> 1;
      if (this.columns[middle].time <= time) low = middle + 1;
      else high = middle;
    }
    return low - 1;
  }

  /** Recalculate what counts as a wall about once a second, from what is on screen. */
  #updateScale() {
    const now = performance.now();
    if (!this.needsNewScale && now - this.scaleAge < 1000) return;
    this.scaleAge = now;
    const range = this.chart.timeScale().getVisibleRange();
    let from = 0;
    let to = this.columns.length;
    if (range) {
      from = Math.max(0, this.#columnIndex(range.from));
      to = this.#columnIndex(range.to + this.seconds) + 1;
    }
    const sizes = [];
    const add = (book) => {
      for (const size of book.bids.sizes) sizes.push(size);
      for (const size of book.asks.sizes) sizes.push(size);
    };
    const jump = Math.max(1, Math.ceil((to - from) / 60)); // 60 samples are plenty
    for (let i = from; i < to; i += jump) add(this.columns[i]);
    if (this.live) add(this.live);
    if (!sizes.length) return;
    const target = wallSize(sizes, HEAT);
    // Move slowly to the new value, so the picture does not flicker.
    this.wall = this.needsNewScale ? target : this.wall + (target - this.wall) * 0.3;
    this.needsNewScale = false;
  }

  #draw(target) {
    if (!this.live || !this.bars?.length) return;
    const map = this.#mapping();
    if (!map) return;
    target.useBitmapCoordinateSpace((space) => {
      const { context, mediaSize } = space;
      const bars = this.showDepth ? this.#depthBars(map, mediaSize) : [];
      context.save();
      if (this.showHeat) {
        this.#drawHistory(space, map);
        this.#drawLive(space, map, bars);
      }
      this.#drawDepth(space, map, bars);
      this.#drawFlash(space, map);
      context.restore();
    });
  }

  #lineHeights(map) {
    const step = Math.abs(map.pxPerStep);
    return { normal: clamp(step * 0.5, 1, 5), wall: clamp(step * 0.85, 2, 8) };
  }

  #drawHistory({ context, mediaSize, horizontalPixelRatio: hr, verticalPixelRatio: vr }, map) {
    if (!this.columns.length) return;
    const timeAt = (x) => map.t0 + (x - map.x0) / map.pxPerSecond;
    const first = Math.max(0, this.#columnIndex(timeAt(0)));
    const last = this.#columnIndex(timeAt(mediaSize.width));
    if (last < first) return;

    const topStep = Math.ceil(-map.y0 / map.pxPerStep) + 1;
    const bottomStep = Math.floor((mediaSize.height - map.y0) / map.pxPerStep) - 1;
    const rows = Math.min(MAX_ROWS, topStep - bottomStep + 1);
    const startTime = this.columns[first].time;
    const width = Math.round((this.columns[last].time - startTime) / this.columnSeconds) + 1;
    this.#paintPictures({ first, last, topStep, rows, width, startTime });

    const x = (map.x0 + (startTime - map.t0) * map.pxPerSecond) * hr;
    const drawWidth = width * this.columnSeconds * map.pxPerSecond * hr;
    const liveX = (map.x0 + (this.liveStart - map.t0) * map.pxPerSecond) * hr;
    const heights = this.#lineHeights(map);
    context.save();
    context.beginPath();
    context.rect(0, 0, liveX, mediaSize.height * vr); // the unfinished candle is drawn separately
    context.clip();
    context.imageSmoothingEnabled = false; // keep hard edges, so you see exactly when a wall starts and ends
    this.pictures.forEach((picture, kind) => {
      const height = Math.max(1, Math.round((kind ? heights.wall : heights.normal) * vr));
      for (let row = 0; row < rows; row++) {
        if (!this.usedRows[kind][row]) continue;
        const y = Math.round((map.y0 + (topStep - row) * map.pxPerStep) * vr - height / 2);
        context.drawImage(picture, 0, row, width, 1, x, y, drawWidth, height);
      }
    });
    context.restore();
  }

  /** Fill the two small pictures: normal levels in the first one, walls in the second one. */
  #paintPictures({ first, last, topStep, rows, width, startTime }) {
    const key = [first, last, topStep, rows, width, this.wall, this.dataVersion].join();
    if (key === this.pictureKey) return; // only the mouse moved, so the old pictures are still right
    this.pictureKey = key;

    // Look up brightness from a table instead of calculating it for every cell.
    const table = Uint8Array.from({ length: 1025 }, (_, i) =>
      Math.round(brightness((i / 256) * this.wall, this.wall, HEAT) * (SHADES - 1)));
    const images = this.pictures.map(() => new ImageData(width, rows));
    const pixels = images.map((image) => new Uint32Array(image.data.buffer));
    this.usedRows = this.pictures.map(() => new Uint8Array(rows));

    for (let i = first; i <= last; i++) {
      const column = this.columns[i];
      const x = Math.round((column.time - startTime) / this.columnSeconds);
      for (const name of ['bids', 'asks']) {
        const { steps, sizes } = column[name];
        const shades = this.shades[name];
        for (let j = 0; j < steps.length; j++) {
          const row = topStep - steps[j];
          if (row < 0 || row >= rows) continue;
          const kind = sizes[j] >= this.wall ? 1 : 0;
          const shade = table[Math.min(1024, Math.floor((sizes[j] / this.wall) * 256))];
          pixels[kind][row * width + x] = shades[shade];
          this.usedRows[kind][row] = 1;
        }
      }
    }
    this.pictures.forEach((picture, kind) => {
      picture.width = width;
      picture.height = rows;
      picture.getContext('2d').putImageData(images[kind], 0, 0);
    });
  }

  /** The current book, from the unfinished candle to the bars at the right edge. */
  #drawLive({ context, mediaSize, horizontalPixelRatio: hr, verticalPixelRatio: vr }, map, bars) {
    const from = Math.max(0, map.x0 + (this.liveStart - map.t0) * map.pxPerSecond);
    if (from >= mediaSize.width) return;
    const heights = this.#lineHeights(map);
    const barAt = new Map(bars.map((bar) => [bar.step, bar.length]));
    for (const [levels, color] of [[this.live.bids, COLORS.buy], [this.live.asks, COLORS.sell]]) {
      context.fillStyle = color;
      for (let i = 0; i < levels.steps.length; i++) {
        const y = map.y0 + levels.steps[i] * map.pxPerStep;
        if (y < 0 || y > mediaSize.height) continue;
        const to = mediaSize.width - (barAt.get(levels.steps[i]) ?? 0);
        const height = Math.max(1, Math.round((levels.sizes[i] >= this.wall ? heights.wall : heights.normal) * vr));
        context.globalAlpha = brightness(levels.sizes[i], this.wall, HEAT);
        context.fillRect(from * hr, Math.round(y * vr - height / 2), Math.max(0, to - from) * hr, height);
      }
    }
    context.globalAlpha = 1;
  }

  #drawFlash({ context, mediaSize, horizontalPixelRatio: hr, verticalPixelRatio: vr }, map) {
    if (!this.flash) return;
    const age = (performance.now() - this.flash.start) / WALL_FLASH_MS;
    if (age > 1) return;
    const y = map.y0 + this.flash.step * map.pxPerStep;
    const from = Math.max(0, map.x0 + (this.liveStart - map.t0) * map.pxPerSecond);
    const half = this.#lineHeights(map).wall / 2 + 4;
    // Two soft waves instead of hard blinking. With reduced motion it only stays lit.
    const strength = calmMotion.matches ? 0.6 : Math.abs(Math.cos(age * Math.PI * 2)) * (1 - age * 0.5);
    context.globalAlpha = strength;
    context.strokeStyle = COLORS.you;
    context.lineWidth = 1.5 * vr;
    context.strokeRect(from * hr, (y - half) * vr, (mediaSize.width - from - 2) * hr, half * 2 * vr);
    context.fillStyle = this.flash.side === 'buy' ? COLORS.buyText : COLORS.sellText;
    context.globalAlpha = strength * 0.35;
    context.fillRect(from * hr, (y - half) * vr, (mediaSize.width - from - 2) * hr, half * 2 * vr);
    context.globalAlpha = 1;
  }

  /** Work out the bars first, because the heat lines need to know where each bar starts. */
  #depthBars(map, { width, height }) {
    const perBar = stepsPerBar(Math.abs(map.pxPerStep));
    const bars = [];
    for (const [side, levels] of [['buy', this.live.bids], ['sell', this.live.asks]]) {
      for (const [step, size] of groupSide(levels, perBar, side === 'buy')) {
        const y = map.y0 + step * map.pxPerStep;
        if (y >= 0 && y <= height) bars.push({ side, step, size, y });
      }
    }
    // Without a wall the longest bar stays short, so "long" always means "unusually many orders".
    const longest = bars.reduce((most, bar) => Math.max(most, bar.size), this.wall * 2);
    // When you look at the past, the bars lie over old candles, so we make them shorter.
    const liveX = map.x0 + (this.liveStart - map.t0) * map.pxPerSecond;
    const room = depthWidth(width) * (liveX > width ? 0.5 : 1);
    for (const bar of bars) bar.length = barLength(bar.size, longest, room);
    return bars;
  }

  #drawDepth({ context, mediaSize, horizontalPixelRatio: hr, verticalPixelRatio: vr }, map, bars) {
    const perBar = stepsPerBar(Math.abs(map.pxPerStep));
    const height = clamp(Math.abs(map.pxPerStep) * perBar - 1, 1, 14);
    // Walls go last and are a bit thicker, so they stand out from the lines that lead to them.
    const wallsLast = [...bars].sort((a, b) => a.size - b.size);
    for (const bar of wallsLast) {
      const isWall = bar.size >= this.wall;
      context.fillStyle = bar.side === 'buy' ? COLORS.buy : COLORS.sell;
      context.globalAlpha = isWall ? 1 : 0.5;
      const x = Math.round((mediaSize.width - bar.length) * hr);
      const h = Math.max(1, Math.round((isWall ? Math.max(height, 8) : height) * vr));
      context.fillRect(x, Math.round(bar.y * vr - h / 2), Math.ceil(bar.length * hr), h);
    }
    context.globalAlpha = 1;
    this.#drawWallLabels({ context, hr, vr, width: mediaSize.width }, bars);
  }

  #drawWallLabels({ context, hr, vr, width }, bars) {
    context.font = `600 ${11 * vr}px "Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif`;
    context.textBaseline = 'middle';
    context.textAlign = 'right';
    const taken = [];
    // Biggest first, so the most important wall keeps its label when two are close together.
    const walls = bars.filter((bar) => bar.size >= this.wall).sort((a, b) => b.size - a.size);
    for (const bar of walls) {
      if (taken.some((y) => Math.abs(y - bar.y) < 15)) continue;
      taken.push(bar.y);
      const text = formatSize(bar.size);
      const right = (width - bar.length - 5) * hr;
      const boxWidth = context.measureText(text).width + 8 * hr;
      context.fillStyle = COLORS.background; // a dark box, so the heat line does not run through the number
      context.fillRect(right - boxWidth + 4 * hr, (bar.y - 7) * vr, boxWidth, 14 * vr);
      context.fillStyle = bar.side === 'buy' ? COLORS.buyText : COLORS.sellText;
      context.fillText(text, right, bar.y * vr);
    }
  }
}

export function depthWidth(chartWidth) {
  return Math.min(DEPTH.maxWidth, chartWidth * DEPTH.maxShare);
}
