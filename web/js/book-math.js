// Pure functions for the order book drawing: sizes in, brightness and lengths out.

/** Price as a whole number of steps. Whole numbers avoid 99.95000001 style mistakes. */
export function toStep(price, bucket) {
  return Math.round(price / bucket);
}

/** The step a single order falls in. Bids round down and asks round up, the same as the server does. */
export function priceStep(price, bucket, isBid) {
  const raw = Number((price / bucket).toFixed(6)); // 99.95 / 0.05 is 1998.9999..., so tidy it up first
  return isBid ? Math.floor(raw) : Math.ceil(raw);
}

/**
 * The `count` best levels of one side, best first. `total` adds up everything until that price.
 * A wall further away takes the last row, because it matters more than one more normal level.
 */
export function bookRows(side, count, wall) {
  const rows = [];
  let total = 0;
  for (let i = 0; i < side.steps.length; i++) {
    const size = side.sizes[i];
    total += size;
    if (i < count) {
      rows.push({ step: side.steps[i], size, total, isFar: false });
    } else if (size >= wall) {
      rows[count - 1] = { step: side.steps[i], size, total, isFar: true };
      break;
    }
    // A wall that is already in the last row must not be replaced by the next one.
    if (i === count - 1 && size >= wall) break;
  }
  return rows;
}

/** Store one side of the book in two small arrays. Thousands of saves fit in a few megabytes. */
export function packSide(levels, bucket) {
  const steps = new Int32Array(levels.length);
  const sizes = new Float32Array(levels.length);
  levels.forEach(([price, size], i) => {
    steps[i] = toStep(price, bucket);
    sizes[i] = size;
  });
  return { steps, sizes };
}

export function packBook(entry, bucket) {
  return { time: entry.time, bids: packSide(entry.bids, bucket), asks: packSide(entry.asks, bucket) };
}

export function sizeAt(side, step) {
  const i = side.steps.indexOf(step);
  return i < 0 ? 0 : side.sizes[i];
}

function averageSide(sides) {
  const totals = new Map();
  for (const { steps, sizes } of sides) {
    for (let i = 0; i < steps.length; i++) totals.set(steps[i], (totals.get(steps[i]) ?? 0) + sizes[i]);
  }
  return {
    steps: Int32Array.from(totals.keys()),
    sizes: Float32Array.from(totals.values(), (total) => total / sides.length),
  };
}

/** Average several saves into one column. A wall that stood half the time shows half its size. */
export function averageBooks(books, time) {
  if (books.length === 1) return { ...books[0], time };
  return {
    time,
    bids: averageSide(books.map((b) => b.bids)),
    asks: averageSide(books.map((b) => b.asks)),
  };
}

export function percentile(values, share) {
  if (values.length === 0) return 0;
  const sorted = Float64Array.from(values).sort();
  return sorted[Math.min(sorted.length - 1, Math.floor(share * sorted.length))];
}

/**
 * Decide what counts as a wall from the sizes on screen.
 * We compare with a high percentile and not with the biggest level, because
 * one huge wall would otherwise make every other level invisible.
 */
export function wallSize(sizes, { typicalPercentile, wallMultiple }) {
  return Math.max(1, percentile(sizes, typicalPercentile) * wallMultiple);
}

/** Brightness from 0 to 1. Walls jump to a clearly brighter range. */
export function brightness(size, wall, { quietAlpha, busyAlpha, wallAlpha }) {
  if (size <= 0) return 0;
  const share = size / wall;
  if (share < 1) return quietAlpha + (busyAlpha - quietAlpha) * share ** 0.8;
  return wallAlpha + (1 - wallAlpha) * Math.min(1, Math.log2(share) / 2);
}

/** Bar length in pixels. The square root keeps small levels visible next to a huge wall. */
export function barLength(size, longest, maxPixels) {
  if (size <= 0 || longest <= 0) return 0;
  return Math.max(1, Math.sqrt(Math.min(1, size / longest)) * maxPixels);
}

/** How many price steps to join so that each depth bar is tall enough to see. */
export function stepsPerBar(pixelsPerStep, minPixels = 3) {
  if (!(pixelsPerStep > 0)) return 1;
  return Math.max(1, Math.ceil(minPixels / pixelsPerStep));
}

/** Join neighbouring price steps. Bids round down and asks round up, the same as the server does. */
export function groupSide(side, perBar, isBid) {
  const groups = new Map();
  for (let i = 0; i < side.steps.length; i++) {
    const raw = side.steps[i] / perBar;
    const step = (isBid ? Math.floor(raw) : Math.ceil(raw)) * perBar;
    groups.set(step, (groups.get(step) ?? 0) + side.sizes[i]);
  }
  return groups;
}
