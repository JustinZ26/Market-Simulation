// The lower side panel: trader groups, trades and events. It only reads the store.

import { badgeType } from './event-badges.js';
import { element, formatClock, formatCompact, formatPrice, formatSigned, formatSize } from './format.js';

const $ = (id) => document.getElementById(id);

const NAMES = {
  maker: 'Market makers', retail: 'Retail', trend: 'Trend followers', informed: 'Informed', whale: 'Whales', player: 'You',
};
const HINTS = {
  maker: 'They always offer to buy and to sell, and earn the small difference',
  retail: 'Many small traders who often follow the crowd',
  trend: 'They buy when the price rises and sell when it falls',
  informed: 'They have an idea of what the share is really worth',
  whale: 'Very large traders who can move the price alone',
  player: 'Your own paper trading account',
};

function setText(node, text) {
  if (node.textContent !== text) node.textContent = text;
}

/** One word for what a group is doing, so the bar is not the only way to read it. */
function activity(bought, sold) {
  const total = bought + sold;
  if (total === 0) return 'Quiet';
  const lean = (bought - sold) / total;
  if (lean > 0.2) return 'Buying';
  if (lean < -0.2) return 'Selling';
  return 'Both sides';
}

const groupRows = new Map();

function groupRow(group) {
  if (groupRows.has(group.group)) return groupRows.get(group.group);
  const row = element('tr');
  const name = element('th', 'group-name');
  name.scope = 'row';
  name.title = HINTS[group.group] ?? '';
  const doing = element('small');
  name.append(element('span', '', NAMES[group.group] ?? group.label), doing);

  const flow = element('td', 'flow');
  const sold = element('span', 'flow-number');
  const bought = element('span', 'flow-number');
  const soldBar = element('span', 'flow-bar flow-sold');
  const boughtBar = element('span', 'flow-bar flow-bought');
  const track = element('span', 'flow-track');
  track.append(soldBar, boughtBar);
  flow.append(sold, track, bought);

  const holds = element('td', 'number');
  const pnl = element('td', 'number');
  row.append(name, flow, holds, pnl);
  const parts = { row, doing, sold, bought, soldBar, boughtBar, holds, pnl };
  groupRows.set(group.group, parts);
  $('groups').append(row);
  return parts;
}

function drawGroups(groups) {
  const most = Math.max(1, ...groups.flatMap((g) => [g.bought, g.sold]));
  for (const group of groups) {
    const parts = groupRow(group);
    const doing = activity(group.bought, group.sold);
    setText(parts.doing, doing);
    parts.row.dataset.doing = doing;
    setText(parts.sold, formatCompact(group.sold));
    setText(parts.bought, formatCompact(group.bought));
    parts.soldBar.style.transform = `scaleX(${group.sold / most})`;
    parts.boughtBar.style.transform = `scaleX(${group.bought / most})`;
    setText(parts.holds, formatCompact(group.position));
    setText(parts.pnl, formatSigned(group.pnl, formatCompact));
    parts.pnl.dataset.direction = group.pnl > 0 ? 'up' : group.pnl < 0 ? 'down' : 'flat';
  }
}

/** Add new rows at the top and remove old ones at the bottom. `state.last` remembers the newest id. */
function drawFeed(box, items, state, limit, makeRow) {
  const fresh = items.filter((item) => item.id > state.last);
  if (!fresh.length) return;
  box.prepend(...fresh.reverse().map(makeRow));
  state.last = items[items.length - 1].id;
  while (box.children.length > limit) box.lastElementChild.remove();
}

function tradeRow(store, trade) {
  const row = element('tr');
  const isBuy = trade.side === 'buy';
  const taker = isBuy ? trade.buyer : trade.seller;
  const maker = isBuy ? trade.seller : trade.buyer;
  const name = (group) => NAMES[group] ?? group;
  const who = element('td', 'who');
  who.append(
    element('span', isBuy ? 'buy-text' : 'sell-text', `${name(taker)} ${isBuy ? 'bought' : 'sold'}`),
    element('small', '', `${isBuy ? 'from' : 'to'} ${name(maker)}`),
  );
  row.append(
    element('td', 'time', formatClock(store.clockOfTick(trade.tick))), who,
    element('td', 'number', formatSize(trade.quantity)), element('td', 'number', formatPrice(trade.price)),
  );
  if (taker === 'player' || maker === 'player') row.className = 'mine';
  return row;
}

function eventRow(store, event) {
  const row = element('li');
  const badges = { whale: ['W', 'Whale'], news: ['N', 'News'], breakout: ['B', 'Broken wall'] };
  const type = badgeType(event.kind) ?? 'player';
  const [letter, label] = badges[type] ?? ['Y', 'You'];
  const badge = element('span', `badge badge-${type}`, letter);
  badge.title = label;
  row.append(
    badge, element('span', 'event-text', event.text),
    element('time', 'time', formatClock(store.clockOfTick(event.tick))),
  );
  return row;
}

const tradeState = { last: -1 };
const eventState = { last: -1 };

export function clearPanels() {
  tradeState.last = -1;
  eventState.last = -1;
  groupRows.clear();
  for (const id of ['groups', 'trades', 'events']) $(id).replaceChildren();
}

export function drawPanels(store) {
  // Hidden tabs are skipped and catch up when they are opened.
  if (!$('view-groups').hidden) drawGroups(store.groups);
  if (!$('view-trades').hidden) {
    drawFeed($('trades'), store.trades, tradeState, 60, (t) => tradeRow(store, t));
    $('trades-empty').hidden = store.trades.length > 0;
  }
  if (!$('view-events').hidden) {
    drawFeed($('events'), store.events, eventState, 120, (e) => eventRow(store, e));
    $('events-empty').hidden = store.events.length > 0;
  }
}
