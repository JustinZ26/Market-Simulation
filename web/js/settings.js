// Every number you may want to tune for the page lives here.
// Market settings come from the server (simulation/config.py), not from this file.

export const TIMEFRAMES = [
  { seconds: 5, label: '5s' },
  { seconds: 15, label: '15s' },
  { seconds: 60, label: '1m' },
  { seconds: 300, label: '5m' },
];

// The order book is saved every 5 seconds. On the larger timeframes many saves share a few
// pixels, so we average them into wider columns. Keys and values are seconds.
export const BOOK_COLUMN_SECONDS = { 5: 5, 15: 5, 60: 15, 300: 60 };

// Memory limits, so the page can stay open for hours.
export const LIMITS = {
  candles: 12000, // base candles and order book saves
  trimBy: 1000, // drop this many at once, because trimming redraws the whole chart
  trades: 60,
  events: 120,
  myTrades: 500, // your own trades, drawn on the chart
  bigTrades: 400,
};

export const RECONNECT = { firstDelayMs: 500, maxDelayMs: 5000 };

// After a click works, the same button waits this long before it can be used again.
export const BUTTONS = {
  orderCooldownMs: 600,
  whaleCooldownMs: 1200,
  newsCooldownMs: 3000, // longer, because every news event adds to the one before
  shakeMs: 300, // when the server says no
  answerTimeoutMs: 4000, // stop waiting for the server after this
};

// The order book list in the side panel.
export const BOOK = {
  dockQuery: '(min-width: 1021px) and (min-height: 1240px)', // room for its own panel, otherwise a tab
  rowHeight: 20, // pixels
  fixedHeight: 58, // pixels for the column titles and the spread row
  minRows: 3, // on each side
  maxRows: 14,
  flashShare: 0.25, // a row lights up when its size changes by this part of a wall
  flashMs: 600,
};

// Circles for big trades. What counts as big is BIG_TRADE_SIZE in simulation/config.py.
export const BIG_TRADES = {
  smallestRadius: 5, // pixels, for a trade that is just big enough
  largestRadius: 28,
  ringMs: 900, // the ring around a new one
  ringReach: 22, // pixels
};

// The big price at the top lights up when it moves unusually fast.
export const PRICE_FLASH = {
  windowTicks: 10, // compare with the price this long ago (1 second at 1x)
  timesUsual: 4, // how many times the usual move it takes
  candles: 60, // "usual" is the average of this many candles
  pauseMs: 3000, // at least this long between two flashes
  durationMs: 1100,
};

export const SOUND = {
  volume: 0.35, // 0 to 1
  whaleSizes: [100, 10000], // shares: the lightest and the heaviest thud
  pauseMs: 250, // the same sound is not repeated faster than this
};

export const WALL_FLASH_MS = 1600; // how long a new wall of yours blinks on the chart

export const PANEL_REFRESH_MS = 200; // numbers that change 10 times a second are hard to read

export const HEAT = {
  typicalPercentile: 0.9, // the size that counts as "a big normal level"
  wallMultiple: 3, // a wall is at least this many times bigger than that
  quietAlpha: 0.05, // smallest level
  busyAlpha: 0.5, // just below a wall
  wallAlpha: 0.75, // smallest wall
};

export const DEPTH = {
  maxWidth: 190, // pixels
  maxShare: 0.22, // of the chart width
  chartGap: 14, // space between the last candle and the longest bar
};

export const COLORS = {
  background: '#131722',
  grid: '#ffffff0b', // see-through, because the grid is drawn over the order lines and must not cut them
  text: '#9aa3b8',
  textStrong: '#e4e8f1',
  border: '#2a3142',
  crosshair: '#6b7690',
  buy: '#2a9d8a',
  sell: '#e5484d',
  buyText: '#4cc9b4',
  sellText: '#ff8286',
  whale: '#d99a2b',
  news: '#6f9cf5',
  breakout: '#b9c0d0',
  you: '#e4e8f1',
};
