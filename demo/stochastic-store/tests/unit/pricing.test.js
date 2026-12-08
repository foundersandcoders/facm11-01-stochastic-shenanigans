import { describe, it, expect } from 'vitest';
import { computeTotals, shippingCost, vatIncluded, FREE_SHIPPING_THRESHOLD } from '../../src/lib/pricing.js';
import { resolveDiscount, discountAmount, discountStillValid, ROLL_MIN, ROLL_MAX } from '../../src/lib/discounts.js';
import { createRng } from '../../src/lib/rng.js';

const line = (unitPrice, quantity = 1) => ({ unitPrice, quantity });

describe('discounts', () => {
  const rng = createRng(42);

  it('resolves codes case-insensitively and trims whitespace', () => {
    const res = resolveDiscount('  shenanigans10 ', 5000, rng);
    expect(res.ok).toBe(true);
    expect(res.discount).toMatchObject({ code: 'SHENANIGANS10', type: 'percent', value: 10 });
  });

  it.each([[''], ['   '], [undefined], [null]])('rejects empty input %j', (input) => {
    expect(resolveDiscount(input, 5000, rng)).toEqual({ ok: false, error: 'Enter a discount code.' });
  });

  it('rejects unknown codes', () => {
    const res = resolveDiscount('NOPE', 5000, rng);
    expect(res.ok).toBe(false);
    expect(res.error).toMatch(/not a valid code/);
  });

  it('enforces the minimum subtotal on MEANREVERT', () => {
    expect(resolveDiscount('MEANREVERT', 2999, rng).ok).toBe(false);
    expect(resolveDiscount('MEANREVERT', 3000, rng).ok).toBe(true);
  });

  it('rolls ROLLTHEDIE within bounds and reproducibly for a seed', () => {
    const first = resolveDiscount('ROLLTHEDIE', 5000, createRng(1)).discount.value;
    const again = resolveDiscount('ROLLTHEDIE', 5000, createRng(1)).discount.value;
    expect(first).toBe(again);
    const r = createRng(5);
    for (let i = 0; i < 200; i++) {
      const v = resolveDiscount('ROLLTHEDIE', 5000, r).discount.value;
      expect(v).toBeGreaterThanOrEqual(ROLL_MIN);
      expect(v).toBeLessThanOrEqual(ROLL_MAX);
    }
  });

  it('computes amounts and never exceeds the subtotal', () => {
    expect(discountAmount(null, 1000)).toBe(0);
    expect(discountAmount({ type: 'percent', value: 10 }, 1999)).toBe(200); // rounds 199.9
    expect(discountAmount({ type: 'fixed', value: 500 }, 300)).toBe(300);
    expect(discountAmount({ type: 'free_shipping' }, 1000)).toBe(0);
  });

  it('lapses a minimum-spend discount when the cart shrinks', () => {
    const d = resolveDiscount('MEANREVERT', 4000, rng).discount;
    expect(discountStillValid(d, 4000)).toBe(true);
    expect(discountStillValid(d, 1000)).toBe(false);
    expect(discountStillValid(null, 0)).toBe(true);
  });
});

describe('vatIncluded', () => {
  // 20% VAT inside a gross price is 1/6 of it, rounded to the nearest penny.
  it.each([[1200, 200], [2995, 499], [2895, 483], [0, 0], [1, 0]])('%i -> %i', (gross, vat) => {
    expect(vatIncluded(gross)).toBe(vat);
  });
});

describe('shippingCost', () => {
  it('charges standard below the free-shipping threshold', () => {
    expect(shippingCost({ method: 'standard', discountedSubtotal: 1000 })).toBe(595);
  });

  it('is free at exactly the threshold, but not one penny below', () => {
    expect(shippingCost({ method: 'standard', discountedSubtotal: FREE_SHIPPING_THRESHOLD })).toBe(0);
    expect(shippingCost({ method: 'standard', discountedSubtotal: FREE_SHIPPING_THRESHOLD - 1 })).toBe(595);
  });

  it('never makes express free via threshold or code', () => {
    expect(shippingCost({ method: 'express', discountedSubtotal: 99999 })).toBe(1495);
    expect(shippingCost({ method: 'express', discountedSubtotal: 1000, discount: { type: 'free_shipping' } })).toBe(1495);
  });

  it('honours FREESHIP on standard', () => {
    expect(shippingCost({ method: 'standard', discountedSubtotal: 1000, discount: { type: 'free_shipping' } })).toBe(0);
  });

  it('charges nothing for an empty cart', () => {
    expect(shippingCost({ method: 'standard', discountedSubtotal: 0 })).toBe(0);
  });

  it('throws on an unknown method', () => {
    expect(() => shippingCost({ method: 'pigeon', discountedSubtotal: 1 })).toThrow(RangeError);
  });
});

describe('computeTotals', () => {
  it('sums a simple cart', () => {
    const t = computeTotals({ lines: [line(1200, 2), line(800)] });
    expect(t).toEqual({ subtotal: 3200, discount: 0, shipping: 595, vat: 633, total: 3795 });
  });

  it('adds no tax on top: VAT is already inside goods and shipping', () => {
    const t = computeTotals({
      lines: [line(10000)],
      discount: { type: 'percent', value: 10 },
      method: 'express',
    });
    expect(t.discount).toBe(1000);
    expect(t.shipping).toBe(1495);
    expect(t.total).toBe(9000 + 1495);
    expect(t.vat).toBe(1749); // 10495 / 6
  });

  it('keeps every figure an integer for awkward prices', () => {
    const t = computeTotals({
      lines: [line(333, 3), line(1)],
      discount: { type: 'percent', value: 17 },
    });
    for (const v of Object.values(t)) expect(Number.isInteger(v)).toBe(true);
  });

  it('returns all zeros for an empty cart', () => {
    expect(computeTotals({ lines: [] })).toEqual({ subtotal: 0, discount: 0, shipping: 0, vat: 0, total: 0 });
  });

  it('total always equals the sum of its parts', () => {
    const rng = createRng(2024);
    for (let i = 0; i < 200; i++) {
      const lines = [line(Math.floor(rng() * 20000) + 1, Math.floor(rng() * 9) + 1)];
      const discount = rng() > 0.5 ? { type: 'percent', value: Math.floor(rng() * 30) } : null;
      const t = computeTotals({ lines, discount, method: rng() > 0.5 ? 'express' : 'standard' });
      expect(t.total).toBe(t.subtotal - t.discount + t.shipping);
      expect(t.vat).toBe(vatIncluded(t.total));
      expect(t.total).toBeGreaterThanOrEqual(0);
    }
  });
});
