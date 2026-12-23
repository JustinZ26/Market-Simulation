// Buttons that move the market: whale orders, news, and whether traders react to walls.

import { ActionButton } from './action-button.js';
import { formatSize } from './format.js';
import { presetButtons } from './presets.js';
import { BUTTONS } from './settings.js';

const $ = (id) => document.getElementById(id);

// `steps` is how far from the price we suggest placing it, counted in order book steps.
const KINDS = {
  wall: {
    label: 'Wall', button: 'Place wall', done: 'Wall placed', steps: 10,
    explain: 'One big order that everyone can see. The price often stops there until other traders use it up.',
  },
  spoof: {
    label: 'Fake wall', button: 'Place fake wall', done: 'Fake wall placed', steps: 10,
    explain: 'Looks like a wall, but the whale cancels it before it trades. It is a trick to scare others, and illegal in real markets.',
  },
  market: {
    label: 'Big market order', button: 'Send market order', done: 'Market order sent',
    explain: 'Trades as much as possible right now, up to 10% away from the current price. It eats through the waiting orders, so the price jumps.',
  },
  iceberg: {
    label: 'Iceberg', button: 'Place iceberg', done: 'Iceberg placed', steps: 2,
    explain: 'A big order that shows only a small part. When that part is used up, the next part appears.',
  },
  split: {
    label: 'Split order', button: 'Start split order', done: 'Split order started',
    explain: 'A big order cut into many small ones over time, so fewer traders notice it.',
  },
};

export class WhalePanel {
  /** `onPlaced(side, price)` runs when an order of yours starts waiting in the book. */
  constructor({ send, request, onPlaced }) {
    this.request = request;
    this.onPlaced = onPlaced;
    this.submitButton = new ActionButton($('whale-submit'));
    this.form = $('whale-form');
    this.fields = this.form.elements;
    this.priceTouched = false;
    for (const [value, { label }] of Object.entries(KINDS)) this.fields.kind.add(new Option(label, value));

    this.fields.price.addEventListener('input', () => { this.priceTouched = true; });
    this.form.addEventListener('change', (event) => {
      // A new side or kind needs a new suggestion, because the old price may be on the wrong side.
      const { name, value } = event.target;
      if (name === 'side' || name === 'kind' || (name === 'price' && value === '')) this.priceTouched = false;
      this.#refreshForm();
    });
    this.form.addEventListener('submit', (event) => {
      event.preventDefault();
      this.#submit();
    });
    for (const button of document.querySelectorAll('[data-news]')) {
      const action = new ActionButton(button);
      button.addEventListener('click', () => action.run(
        () => request({ type: 'news', direction: button.dataset.news }),
        { done: 'Released', cooldownMs: BUTTONS.newsCooldownMs, countdown: true },
      ));
    }
    $('wall-reaction').addEventListener('change', (event) => {
      send({ type: 'wallReaction', enabled: event.target.checked });
    });
  }

  load(store) {
    const { whaleSize, whaleMaxSize } = store.config;
    const sizes = [whaleSize / 2, whaleSize, whaleSize * 2.5, whaleMaxSize].map(Math.round);
    const useful = [...new Set(sizes)].filter((size) => size >= 1 && size <= whaleMaxSize);
    this.fields.size.max = whaleMaxSize;
    if (!this.fields.size.value) this.fields.size.value = whaleSize;
    presetButtons($('whale-presets'), useful, (size) => { this.fields.size.value = size; });
    $('whale-presets').title = `The largest allowed size is ${formatSize(whaleMaxSize)}`;
    this.priceTouched = false;
    this.update(store);
  }

  update(store) {
    this.store = store;
    $('wall-reaction').checked = store.status.wallReaction;
    this.#refreshForm();
  }

  #refreshForm() {
    if (!this.store) return;
    const { kind, side, price } = this.fields;
    const { explain, button, steps } = KINDS[kind.value];
    if ($('whale-explain').textContent !== explain) $('whale-explain').textContent = explain;
    this.submitButton.setLabel(button);
    $('whale-price-field').hidden = steps === undefined;
    if (steps === undefined || this.priceTouched) return;
    const { bestBid, bestAsk, price: last, config } = this.store;
    // Buy walls belong below the price and sell walls above it.
    const suggestion = side.value === 'buy'
      ? (bestBid ?? last) - steps * config.bucket : (bestAsk ?? last) + steps * config.bucket;
    price.value = (Math.round(suggestion / config.bucket) * config.bucket).toFixed(2);
  }

  #submit() {
    const { kind, side, size, price } = this.fields;
    const message = { type: 'whale', kind: kind.value, side: side.value, size: Math.floor(Number(size.value)) };
    if (KINDS[kind.value].steps !== undefined) message.price = Number(price.value);
    const send = async () => {
      const accepted = await this.request(message);
      if (accepted && message.price) this.onPlaced(message.side, message.price);
      return accepted;
    };
    this.submitButton.run(send, { done: KINDS[kind.value].done, cooldownMs: BUTTONS.whaleCooldownMs });
  }
}
