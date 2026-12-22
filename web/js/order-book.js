// The order book as a list: sellers on top, buyers below, the spread in between.

import { barLength, bookRows, priceStep } from './book-math.js';
import { element, formatPrice, formatSize } from './format.js';
import { BOOK } from './settings.js';

const $ = (id) => document.getElementById(id);
const calmMotion = matchMedia('(prefers-reduced-motion: reduce)');

function setText(node, text) {
  if (node.textContent !== text) node.textContent = text;
}

export class OrderBookPanel {
  constructor() {
    this.box = $('order-book');
    this.box.style.setProperty('--row-height', `${BOOK.rowHeight}px`);
    this.sides = { asks: [], bids: [] };
    this.clear();
    this.#dock(matchMedia(BOOK.dockQuery));
    new ResizeObserver(() => this.#fitRows()).observe(this.box);
  }

  /** Forget the old sizes, so a new market does not light up every row. */
  clear() {
    this.before = null;
  }

  /** `wall` is the size that counts as a wall, the same one the chart uses. */
  draw(store, wall) {
    this.last = { store, wall };
    if (!this.box.offsetParent) {
      this.clear(); // hidden, so the sizes would be old when it opens again
      return;
    }
    const { bucket } = store.config;
    const mine = new Map();
    for (const { side, price, remaining } of store.player.orders) {
      const key = `${side === 'buy' ? 'bids' : 'asks'} ${priceStep(price, bucket, side === 'buy')}`;
      mine.set(key, (mine.get(key) ?? 0) + remaining);
    }

    const count = this.sides.asks.length;
    const shown = { asks: bookRows(store.book.asks, count, wall), bids: bookRows(store.book.bids, count, wall) };
    const longest = Math.max(wall * 2, ...[...shown.asks, ...shown.bids].map((row) => row.size));
    const now = new Map();
    for (const name of ['asks', 'bids']) {
      const { steps, sizes } = store.book[name];
      steps.forEach((step, i) => now.set(`${name} ${step}`, sizes[i]));
      this.sides[name].forEach((row, i) => {
        const level = shown[name][i];
        const key = level && `${name} ${level.step}`;
        this.#drawRow(row, level, { key, bucket, wall, longest, mine: mine.get(key) });
        const change = level && this.before ? Math.abs(level.size - (this.before.get(key) ?? 0)) : 0;
        if (change >= wall * BOOK.flashShare) this.#flash(row);
      });
    }
    this.before = now;

    const { bestBid, bestAsk, price } = store;
    setText($('book-price'), formatPrice(price));
    setText($('book-spread'), bestBid == null || bestAsk == null ? '-' : formatPrice(bestAsk - bestBid));
  }

  #drawRow(row, level, { key, bucket, wall, longest, mine }) {
    row.node.classList.toggle('blank', !level);
    if (row.key !== key) row.flash?.cancel(); // the row now shows another price
    row.key = key;
    const isWall = Boolean(level) && level.size >= wall;
    row.node.classList.toggle('is-wall', isWall);
    row.node.classList.toggle('is-far', Boolean(level?.isFar));
    row.node.classList.toggle('is-mine', Boolean(level && mine));
    setText(row.price, level ? formatPrice(level.step * bucket) : '');
    setText(row.tag, !level ? '' : mine ? `You ${formatSize(mine)}` : isWall ? 'Wall' : '');
    setText(row.size, level ? formatSize(level.size) : '');
    setText(row.total, level ? formatSize(level.total) : '');
    row.node.style.setProperty('--bar', level ? `${barLength(level.size, longest, 100).toFixed(1)}%` : '0%');
  }

  #flash(row) {
    if (calmMotion.matches) return;
    row.flash?.cancel();
    row.flash = row.node.animate(
      [{ backgroundColor: '#e4e8f140' }, { backgroundColor: '#e4e8f100' }], { duration: BOOK.flashMs, easing: 'ease-out' },
    );
  }

  /** As many rows as fit, the same number on both sides. */
  #fitRows() {
    const free = this.box.clientHeight - BOOK.fixedHeight;
    if (this.box.clientHeight === 0) return;
    const count = Math.max(BOOK.minRows, Math.min(BOOK.maxRows, Math.floor(free / 2 / BOOK.rowHeight)));
    if (count === this.sides.asks.length) return;
    for (const name of ['asks', 'bids']) {
      this.sides[name] = Array.from({ length: count }, () => this.#makeRow());
      const nodes = this.sides[name].map((row) => row.node);
      // The best price is always next to the spread, so the sellers are upside down.
      $(`book-${name}`).replaceChildren(...(name === 'asks' ? nodes.reverse() : nodes));
    }
    this.clear();
    if (this.last) this.draw(this.last.store, this.last.wall);
  }

  #makeRow() {
    const node = element('tr');
    const priceCell = element('td');
    const price = element('span', 'book-price');
    const tag = element('span', 'book-tag');
    const size = element('td', 'number');
    const total = element('td', 'number book-total');
    priceCell.append(price, tag);
    node.append(priceCell, size, total);
    return { node, price, tag, size, total };
  }

  /** A tall window has room for the book below the other lists. Otherwise it becomes a tab. */
  #dock(query) {
    const place = () => {
      const docked = query.matches;
      const tab = $('tab-book');
      if (docked && tab.getAttribute('aria-selected') === 'true') $('tab-groups').click();
      tab.hidden = docked;
      $('panel-book').hidden = !docked;
      (docked ? $('panel-book') : $('view-book')).append(this.box);
    };
    query.addEventListener('change', place);
    place();
  }
}
