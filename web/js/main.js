// Starts the page and passes messages between the server, the store and the views.

import { MarketChart } from './chart.js';
import { connect } from './connection.js';
import { Controls, enableControls } from './controls.js';
import { OrderBookPanel } from './order-book.js';
import { clearPanels, drawPanels } from './panels.js';
import { PANEL_REFRESH_MS } from './settings.js';
import { MarketStore } from './store.js';
import { PriceFlash } from './price-flash.js';
import { Sounds } from './sounds.js';
import { setUpTabs } from './tabs.js';
import { showToast } from './toasts.js';
import { TradingPanel } from './trading.js';
import { WhalePanel } from './whale.js';

const $ = (id) => document.getElementById(id);

const store = new MarketStore();
const chart = new MarketChart({
  container: $('chart'), readout: $('readout'), tooltip: $('chart-tooltip'), latestButton: $('latest'),
});

const send = (message) => {
  const sent = connection.send(message);
  if (!sent) showToast('Not connected to the market. Try again when it is back.', 'error');
  return sent;
};
/** Like send, but waits for the server. True only if it really happened. Refusals show up as an error message. */
const request = async (message) => {
  const result = await connection.request(message);
  if (result === 'offline') showToast('Not connected to the market. Try again when it is back.', 'error');
  if (result === 'timeout') showToast('The market did not answer. Look at Events before you try again.', 'error');
  return result === 'done';
};
const orderBook = new OrderBookPanel();
const priceFlash = new PriceFlash($('price'));
const sounds = new Sounds($('sound'));
const trading = new TradingPanel({ send, request });
const whale = new WhalePanel({ send, request, onPlaced: (side, price) => chart.flashLevel(side, price) });
const controls = new Controls({
  send,
  onTimeframe: (seconds) => chart.setTimeframe(seconds),
  onLayer: (name, visible) => chart.setLayer(name, visible),
  // The server first plays some history, which can take a few seconds.
  onReset: () => showCover('Starting a new market', 'The traders are placing their first orders.'),
});

// The chart follows every frame, but the panels refresh a bit slower so the numbers stay readable.
let lastRefresh = 0;
let refreshTimer = null;
function refreshPanels() {
  clearTimeout(refreshTimer);
  refreshTimer = null;
  lastRefresh = performance.now();
  if (!store.ready) return;
  drawPanels(store);
  orderBook.draw(store, chart.wallSize);
  trading.update(store);
  whale.update(store);
}
function schedulePanels() {
  if (refreshTimer) return;
  refreshTimer = setTimeout(refreshPanels, Math.max(0, PANEL_REFRESH_MS - (performance.now() - lastRefresh)));
}
setUpTabs(refreshPanels);

function showCover(title, text) {
  $('chart-cover').hidden = !title;
  $('cover-title').textContent = title ?? '';
  $('cover-text').textContent = text ?? '';
}

function onMessage(message) {
  if (message.type === 'snapshot') {
    store.load(message);
    clearPanels();
    orderBook.clear();
    priceFlash.clear();
    chart.reload(store);
    controls.load(store);
    whale.load(store);
    refreshPanels();
    showCover(null);
  } else if (message.type === 'frame' && store.ready) {
    const news = store.apply(message);
    chart.update(store, news);
    controls.update(store);
    priceFlash.update(store);
    sounds.play(news);
    for (const event of news.newEvents) if (event.kind === 'margin') showToast(event.text, 'error');
    schedulePanels();
  } else if (message.type === 'error') {
    showToast(message.message, 'error');
    showCover(null); // a failed reset keeps the old market, so show it again
  }
}

function onStatus(state) {
  enableControls(state === 'online');
  if (state === 'offline') {
    showCover('Lost the connection to the market', 'Trying again by itself. Check that the server is still running.');
  }
}

const connection = connect({ onMessage, onStatus });
