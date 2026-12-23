import assert from 'node:assert/strict';
import test from 'node:test';
import * as math from '../../web/js/book-math.js';

const side = (levels) => math.packSide(levels, 0.05);
const plain = ({ steps, sizes }) => [...steps].map((step, i) => [step, sizes[i]]);

test('a price becomes a whole number of steps', () => {
  assert.equal(math.toStep(99.95, 0.05), 1999);
});

test('bids round down and asks round up, but exact prices stay', () => {
  assert.equal(math.priceStep(99.97, 0.05, true), 1999);
  assert.equal(math.priceStep(99.97, 0.05, false), 2000);
  assert.equal(math.priceStep(99.95, 0.05, true), 1999);
  assert.equal(math.priceStep(99.95, 0.05, false), 1999);
});

test('book rows add up the sizes', () => {
  const rows = math.bookRows(side([[100, 5], [100.05, 7], [100.1, 9]]), 2, 1000);
  assert.deepEqual(rows, [
    { step: 2000, size: 5, total: 5, isFar: false },
    { step: 2001, size: 7, total: 12, isFar: false },
  ]);
});

test('a wall further away takes the last row, with the right total', () => {
  const rows = math.bookRows(side([[100, 5], [100.05, 7], [100.1, 9], [100.15, 500], [100.2, 900]]), 2, 400);
  assert.deepEqual(rows[1], { step: 2003, size: 500, total: 521, isFar: true });
  assert.equal(rows.length, 2);
});

test('a wall already in the last row is not replaced', () => {
  const rows = math.bookRows(side([[100, 5], [100.05, 500], [100.1, 900]]), 2, 400);
  assert.deepEqual(rows[1], { step: 2001, size: 500, total: 505, isFar: false });
});

test('the size at a step, and 0 where nobody waits', () => {
  const book = math.packBook({ time: 7, bids: [[99.95, 12]], asks: [] }, 0.05);
  assert.equal(book.time, 7);
  assert.equal(math.sizeAt(book.bids, 1999), 12);
  assert.equal(math.sizeAt(book.bids, 1998), 0);
  assert.equal(math.sizeAt(book.asks, 1999), 0);
});

test('a wall that stood half the time shows half its size', () => {
  const books = [
    { time: 1, bids: side([[100, 1000], [99.95, 10]]), asks: side([]) },
    { time: 2, bids: side([[99.95, 30]]), asks: side([]) },
  ];
  const average = math.averageBooks(books, 5);
  assert.equal(average.time, 5);
  assert.deepEqual(plain(average.bids), [[2000, 500], [1999, 20]]);
  assert.deepEqual(plain(math.averageBooks([books[1]], 9).bids), [[1999, 30]]);
});

test('percentile sorts first and survives an empty list', () => {
  assert.equal(math.percentile([], 0.9), 0);
  assert.equal(math.percentile([30, 10, 20, 100], 0.5), 30);
  assert.equal(math.percentile([30, 10, 20], 1), 30);
});

test('one huge wall does not change what counts as a wall', () => {
  const options = { typicalPercentile: 0.5, wallMultiple: 3 };
  assert.equal(math.wallSize([10, 10, 10, 10], options), 30);
  assert.equal(math.wallSize([10, 10, 10, 90_000], options), 30);
  assert.equal(math.wallSize([], options), 1);
});

test('brightness jumps at a wall and never passes 1', () => {
  const alphas = { quietAlpha: 0.1, busyAlpha: 0.4, wallAlpha: 0.7 };
  assert.equal(math.brightness(0, 100, alphas), 0);
  assert.ok(math.brightness(99, 100, alphas) < 0.4);
  assert.equal(math.brightness(100, 100, alphas), 0.7);
  assert.equal(math.brightness(1_000_000, 100, alphas), 1);
});

test('bars stay visible and never get too long', () => {
  assert.equal(math.barLength(0, 100, 50), 0);
  assert.equal(math.barLength(5, 0, 50), 0);
  assert.equal(math.barLength(0.001, 1000, 50), 1);
  assert.equal(math.barLength(25, 100, 50), 25);
  assert.equal(math.barLength(400, 100, 50), 50);
});

test('thin price steps are joined until a bar is tall enough', () => {
  assert.equal(math.stepsPerBar(10), 1);
  assert.equal(math.stepsPerBar(1), 3);
  assert.equal(math.stepsPerBar(0), 1);
  assert.equal(math.stepsPerBar(NaN), 1);
});

test('joining steps keeps every share, bids down and asks up', () => {
  const levels = side([[99.95, 10], [100, 20], [100.05, 30]]);
  assert.deepEqual([...math.groupSide(levels, 2, true)], [[1998, 10], [2000, 50]]);
  assert.deepEqual([...math.groupSide(levels, 2, false)], [[2000, 30], [2002, 30]]);
});
