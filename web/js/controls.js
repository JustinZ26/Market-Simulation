// The top bar and the chart toolbar.

import { element, formatPrice, formatSigned } from './format.js';
import { TIMEFRAMES } from './settings.js';

const $ = (id) => document.getElementById(id);
const MODE_LABELS = { calm: 'Calm', wild: 'Wild' };
const MODE_HINTS = {
  calm: 'Small price moves and many waiting orders',
  wild: 'Big price moves and fewer waiting orders',
};

/** Fill a row of buttons where exactly one is active. Returns a function that marks the active one. */
function buttonRow(box, items, onPick) {
  const buttons = items.map(({ value, label, title }) => {
    const button = element('button', '', label);
    button.type = 'button';
    if (title) button.title = title;
    button.addEventListener('click', () => onPick(value));
    return [value, button];
  });
  box.replaceChildren(...buttons.map(([, button]) => button));
  return (active) => {
    for (const [value, button] of buttons) button.setAttribute('aria-pressed', String(value === active));
  };
}

/** Ask before throwing the market away. Resolves to true or false. */
function confirmReset(title, text, okLabel) {
  const dialog = $('confirm');
  $('confirm-title').textContent = title;
  $('confirm-text').textContent = text;
  $('confirm-ok').textContent = okLabel;
  dialog.returnValue = 'cancel';
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener('close', () => resolve(dialog.returnValue === 'ok'), { once: true });
  });
}

export class Controls {
  constructor({ send, onTimeframe, onLayer, onReset }) {
    this.send = send;
    this.onReset = onReset;
    this.store = null;
    const markTimeframe = buttonRow(
      $('timeframes'),
      TIMEFRAMES.map((t) => ({ value: t.seconds, label: t.label, title: `Each candle is ${t.label} of market time` })),
      (seconds) => {
        markTimeframe(seconds);
        onTimeframe(seconds);
      },
    );
    markTimeframe(TIMEFRAMES[0].seconds);

    for (const button of document.querySelectorAll('[data-layer]')) {
      button.addEventListener('click', () => {
        const visible = button.getAttribute('aria-pressed') !== 'true';
        button.setAttribute('aria-pressed', String(visible));
        onLayer(button.dataset.layer, visible);
      });
    }

    $('play').addEventListener('click', () => this.togglePlay());
    $('reset').addEventListener('click', () => this.#reset(this.store.status.mode, false));
    document.addEventListener('keydown', (event) => this.#onSpace(event));
    // After a mouse click the button would keep the focus, and the space bar would press it again
    // instead of pausing. Keyboard clicks have detail 0 and keep their focus.
    document.addEventListener('click', (event) => {
      if (event.detail > 0) event.target.closest?.('button')?.blur();
    });
  }

  /** Speeds and moods come from the server's config. */
  load(store) {
    this.store = store;
    this.markSpeed = buttonRow(
      $('speeds'),
      store.config.speeds.map((s) => ({ value: s, label: `${s}x`, title: s === 1 ? 'Real time' : `${s} times faster` })),
      (value) => this.send({ type: 'speed', value }),
    );
    this.markMode = buttonRow(
      $('modes'),
      store.config.modes.map((m) => ({ value: m, label: MODE_LABELS[m] ?? m, title: MODE_HINTS[m] ?? '' })),
      (mode) => mode !== this.store.status.mode && this.#reset(mode, true),
    );
    this.update(store);
  }

  update(store) {
    const { status, price, firstPrice } = store;
    this.markSpeed(status.speed);
    this.markMode(status.mode);
    $('play').dataset.running = String(status.running);
    $('play-label').textContent = status.running ? 'Pause' : 'Play';
    $('price').textContent = formatPrice(price);
    const change = price - firstPrice;
    const arrow = change > 0 ? '▲ ' : change < 0 ? '▼ ' : '';
    $('price-change').textContent = `${arrow}${formatSigned(change)} (${formatSigned((change / firstPrice) * 100)}%)`;
    $('price-change').dataset.direction = change > 0 ? 'up' : change < 0 ? 'down' : 'flat';
    document.title = `${formatPrice(price)} Market Simulator`;
  }

  togglePlay() {
    if (this.store) this.send({ type: this.store.status.running ? 'pause' : 'play' });
  }

  async #reset(mode, isModeChange) {
    const label = (MODE_LABELS[mode] ?? mode).toLowerCase();
    const ok = await confirmReset(
      isModeChange ? `Start a new ${label} market?` : 'Start a new market?',
      'This removes the current chart, all orders and your trading account. You cannot undo it.',
      isModeChange ? `Start ${label} market` : 'Start new market',
    );
    if (ok && this.send({ type: 'reset', mode, seed: null })) this.onReset();
  }

  #onSpace(event) {
    if (event.code !== 'Space' || event.repeat || $('confirm').open) return;
    // These use the space bar themselves.
    if (event.target.closest?.('input, select, textarea, button')) return;
    event.preventDefault();
    this.togglePlay();
  }
}

export function showConnection(state) {
  const texts = { connecting: 'Connecting', online: 'Live', offline: 'Disconnected' };
  $('connection').dataset.state = state;
  if ($('connection-text').textContent !== texts[state]) $('connection-text').textContent = texts[state];
  document.body.dataset.connection = state;
  for (const control of document.querySelectorAll('[data-needs-server], #speeds button, #modes button')) {
    control.disabled = state !== 'online';
  }
}
