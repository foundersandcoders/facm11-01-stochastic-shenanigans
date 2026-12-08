import { describe, it, expect } from 'vitest';
import { createRng, randInt } from '../../src/lib/rng.js';
import { formatMoney } from '../../src/lib/money.js';

describe('createRng', () => {
  it('is deterministic for a given seed', () => {
    const a = createRng(42);
    const b = createRng(42);
    expect([a(), a(), a()]).toEqual([b(), b(), b()]);
  });

  it('differs across seeds', () => {
    expect(createRng(1)()).not.toBe(createRng(2)());
  });

  it('stays within [0, 1)', () => {
    const r = createRng(7);
    for (let i = 0; i < 1000; i++) {
      const v = r();
      expect(v).toBeGreaterThanOrEqual(0);
      expect(v).toBeLessThan(1);
    }
  });
});

describe('randInt', () => {
  it('covers an inclusive range and never escapes it', () => {
    const r = createRng(99);
    const seen = new Set();
    for (let i = 0; i < 500; i++) seen.add(randInt(r, 1, 6));
    expect([...seen].sort()).toEqual([1, 2, 3, 4, 5, 6]);
  });

  it('handles a single-value range', () => {
    expect(randInt(createRng(1), 3, 3)).toBe(3);
  });

  it.each([[5, 1], [1.5, 3], [1, 'x']])('rejects invalid range (%s, %s)', (min, max) => {
    expect(() => randInt(createRng(1), min, max)).toThrow(RangeError);
  });
});

describe('formatMoney', () => {
  it.each([
    [0, '£0.00'],
    [5, '£0.05'],
    [1200, '£12.00'],
    [123456, '£1,234.56'],
    [-250, '-£2.50'],
  ])('%i -> %s', (pence, expected) => {
    expect(formatMoney(pence)).toBe(expected);
  });

  it('drops the pence of whole pounds on request', () => {
    expect(formatMoney(3000, { whole: true })).toBe('£30');
    expect(formatMoney(3050, { whole: true })).toBe('£30.50');
  });

  it('refuses floats so rounding bugs surface loudly', () => {
    expect(() => formatMoney(12.5)).toThrow(TypeError);
  });
});
