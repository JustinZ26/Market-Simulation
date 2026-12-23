// Paper trading: the order form, your account and your open orders.

import { ActionButton } from './action-button.js';
import { element, formatMoney, formatPrice, formatSigned, formatSize } from './format.js';
import { presetButtons } from './presets.js';
import { BUTTONS } from './settings.js';

const $ = (id) => document.getElementById(id);

export class TradingPanel {
  constructor({ send, request }) {
    this.send = send;
    this.request = request;
    this.submitButton = new ActionButton($('order-submit'));
    this.closeButton = new ActionButton($('close-position'));
    this.form = $('order-form');
    this.fields = this.form.elements;
    this.priceTouched = false; // once you type a price we stop changing it
    this.ordersKey = '';

    presetButtons($('order-presets'), [10, 50, 100, 500], (size) => {
      this.fields.quantity.value = size;
      this.#refreshForm();
    });
    this.fields.price.addEventListener('input', () => { this.priceTouched = true; });
    this.form.addEventListener('change', (event) => {
      const { name, value } = event.target;
      // Suggest a price again after a new side or type, or when you empty the price box.
      if (name === 'side' || name === 'orderType' || (name === 'price' && value === '')) this.priceTouched = false;
      this.#refreshForm();
    });
    this.form.addEventListener('input', () => this.#refreshForm());
    this.form.addEventListener('submit', (event) => {
      event.preventDefault();
      this.#submit();
    });
    $('close-position').addEventListener('click', () => {
      const { position } = this.store.player;
      const order = {
        type: 'order', side: position > 0 ? 'sell' : 'buy', orderType: 'market', quantity: Math.abs(position),
      };
      this.closeButton.run(() => this.request(order), { done: 'Order sent', cooldownMs: BUTTONS.orderCooldownMs });
    });
  }

  update(store) {
    this.store = store;
    this.#refreshForm();
    const p = store.player;
    const result = (id, value) => {
      $(id).textContent = formatSigned(value, formatMoney);
      $(id).dataset.direction = value > 0 ? 'up' : value < 0 ? 'down' : 'flat';
    };
    $('equity').textContent = formatMoney(p.equity);
    $('cash').textContent = formatMoney(p.cash);
    $('position').textContent = p.position === 0
      ? 'None' : `${formatSize(p.position)} (${p.position > 0 ? 'long' : 'short'})`;
    $('avg-price').textContent = formatPrice(p.avgPrice);
    result('total-pnl', p.equity - p.startCash);
    result('unrealized', p.unrealizedPnl);
    result('realized', p.realizedPnl);
    $('close-position').hidden = p.position === 0;
    this.#drawOrders(p.orders);
  }

  #refreshForm() {
    if (!this.store) return;
    const { side, orderType, quantity, price } = this.fields;
    const isBuy = side.value === 'buy';
    const isLimit = orderType.value === 'limit';
    const { bestBid, bestAsk, price: last } = this.store;
    $('order-price-field').hidden = !isLimit;
    // The best price on your own side is a price that will wait in the book instead of trading at once.
    if (isLimit && !this.priceTouched) price.value = ((isBuy ? bestBid : bestAsk) ?? last).toFixed(2);

    const shares = Number(quantity.value) || 0;
    const each = isLimit ? Number(price.value) : (isBuy ? bestAsk : bestBid) ?? last;
    $('order-submit').dataset.side = side.value;
    this.submitButton.setLabel(`${isBuy ? 'Buy' : 'Sell'} ${formatSize(shares)} ${shares === 1 ? 'share' : 'shares'}`);
    const total = `About ${formatMoney(shares * each)}.`;
    $('order-hint').textContent = isLimit
      ? `${total} Waits until someone accepts it.`
      : `${total} Trades right away.`;
  }

  #submit() {
    const { side, orderType, quantity, price } = this.fields;
    const order = {
      type: 'order', side: side.value, orderType: orderType.value, quantity: Math.floor(Number(quantity.value)),
    };
    if (order.orderType === 'limit') order.price = Number(price.value);
    this.submitButton.run(() => this.request(order), { done: 'Order sent', cooldownMs: BUTTONS.orderCooldownMs });
  }

  /** Rebuild the list only when it changed, so a Cancel button never moves while you click it. */
  #drawOrders(orders) {
    const key = JSON.stringify(orders);
    if (key === this.ordersKey) return;
    this.ordersKey = key;
    const focused = document.activeElement?.dataset?.order;
    $('orders').replaceChildren(...orders.map((order) => {
      const row = element('li');
      const filled = order.quantity - order.remaining;
      const cancel = element('button', 'link', 'Cancel');
      cancel.type = 'button';
      cancel.dataset.order = order.id;
      cancel.setAttribute('aria-label', `Cancel ${order.side} order at ${formatPrice(order.price)}`);
      cancel.addEventListener('click', () => this.send({ type: 'cancel', id: order.id }));
      row.append(
        element('span', `${order.side}-text`, order.side === 'buy' ? 'Buy' : 'Sell'),
        element('span', 'order-text', `${formatSize(order.remaining)} at ${formatPrice(order.price)}`),
        element('small', '', filled ? `${formatSize(filled)} done` : 'Waiting'),
        cancel,
      );
      return row;
    }));
    $('orders-empty').hidden = orders.length > 0;
    if (focused) document.querySelector(`[data-order="${CSS.escape(focused)}"]`)?.focus();
  }
}
