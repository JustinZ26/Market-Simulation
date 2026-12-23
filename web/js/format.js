// Turning numbers into text, in one place so the whole page looks the same.

const whole = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });
const cents = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const compact = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 });

export const formatSize = (n) => whole.format(n);
export const formatPrice = (n) => (n == null ? '-' : cents.format(n));
export const formatMoney = (n) => (n < 0 ? `-$${cents.format(-n)}` : `$${cents.format(n)}`);
export const formatCompact = (n) => compact.format(n);

export const GROUP_NAMES = {
  maker: 'Market makers', retail: 'Retail', trend: 'Trend followers', informed: 'Informed', whale: 'Whales', player: 'You',
};

/** Always shows + or -, so gains and losses do not depend on color. */
export function formatSigned(n, format = formatPrice) {
  const text = format(Math.abs(n));
  if (Number(text.replace(/[^0-9.]/g, '')) === 0) return text;
  return (n > 0 ? '+' : '-') + text;
}

/** Market time as HH:MM:SS. The market has its own clock, so we never use the local time zone. */
export function formatClock(seconds) {
  return new Date(seconds * 1000).toISOString().slice(11, 19);
}

/** Small helper to build elements. Text always goes in with textContent, so it cannot run as code. */
export function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}
