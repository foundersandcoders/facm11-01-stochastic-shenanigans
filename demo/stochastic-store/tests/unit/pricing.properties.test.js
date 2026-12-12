// Properties of the price breakdown, checked over generated carts (fast-check).
// A failure prints the smallest cart that breaks the rule and a seed to replay it.
import { describe, expect } from 'vitest';
import { test, fc } from '@fast-check/vitest';
import { computeTotals, shippingCost, vatIncluded, FREE_SHIPPING_THRESHOLD, SHIPPING_METHODS } from '../../src/lib/pricing.js';

const line = fc.record({ unitPrice: fc.integer({ min: 1, max: 20000 }), quantity: fc.integer({ min: 1, max: 10 }) });
const discount = fc.option(
  fc.oneof(
    fc.record({ type: fc.constant('percent'), value: fc.integer({ min: 0, max: 100 }) }),
    fc.record({ type: fc.constant('fixed'), value: fc.integer({ min: 0, max: 50000 }) }),
    fc.constant({ type: 'free_shipping' }),
  ),
  { nil: null },
);
const method = fc.constantFrom(...Object.keys(SHIPPING_METHODS));

describe('computeTotals properties', () => {
  test.prop([fc.array(line), discount, method])('total = subtotal - discount + shipping, all integer pence', (lines, d, m) => {
    const t = computeTotals({ lines, discount: d, method: m });
    expect(t.total).toBe(t.subtotal - t.discount + t.shipping);
    expect(t.vat).toBe(vatIncluded(t.total));
    expect(Object.values(t).every(Number.isInteger)).toBe(true);
  });

  test.prop([fc.array(line), discount, method])('nothing is ever negative, and a discount never exceeds the subtotal', (lines, d, m) => {
    const t = computeTotals({ lines, discount: d, method: m });
    expect(Math.min(t.subtotal, t.discount, t.shipping, t.vat, t.total)).toBeGreaterThanOrEqual(0);
    expect(t.discount).toBeLessThanOrEqual(t.subtotal);
  });

  test.prop([fc.integer({ min: 1, max: 30000 }), fc.integer({ min: 1, max: 30000 }), discount, method])(
    'spending more never makes shipping dearer (crossing a threshold only lowers it)',
    (a, b, d, m) => {
      const [low, high] = a <= b ? [a, b] : [b, a];
      expect(shippingCost({ method: m, discountedSubtotal: high, discount: d })).toBeLessThanOrEqual(
        shippingCost({ method: m, discountedSubtotal: low, discount: d }),
      );
    },
  );

  test.prop([fc.integer({ min: FREE_SHIPPING_THRESHOLD, max: 100000 })])('standard shipping is free from the threshold up', (subtotal) => {
    expect(shippingCost({ method: 'standard', discountedSubtotal: subtotal, discount: null })).toBe(0);
  });
});
