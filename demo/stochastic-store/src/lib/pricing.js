import { discountAmount } from './discounts.js';

export const SHIPPING_METHODS = {
  standard: { id: 'standard', label: 'Standard (3-5 days)', price: 595 },
  express: { id: 'express', label: 'Express (1-2 days)', price: 1495 },
};

export const FREE_SHIPPING_THRESHOLD = 7500; // post-discount subtotal, standard only

// UK standard rate. Shelf prices and shipping already include VAT, as UK
// consumer prices must; checkout adds nothing and shows the VAT inside the total.
// Kept as a whole percentage so the arithmetic stays in integers.
export const VAT_PERCENT = 20;

/** The VAT inside a VAT-inclusive amount: 1/6 of it at 20%. */
export function vatIncluded(gross) {
  return Math.round((gross * VAT_PERCENT) / (100 + VAT_PERCENT));
}

export function shippingCost({ method, discountedSubtotal, discount }) {
  const m = SHIPPING_METHODS[method];
  if (!m) throw new RangeError(`Unknown shipping method: ${method}`);
  if (discountedSubtotal === 0) return 0;
  if (method === 'standard') {
    if (discountedSubtotal >= FREE_SHIPPING_THRESHOLD) return 0;
    if (discount?.type === 'free_shipping') return 0;
  }
  return m.price;
}

/**
 * Compute the full price breakdown. Every figure is integer pence and
 * VAT-inclusive: `vat` is the part of `total` that is VAT, not an extra.
 */
export function computeTotals({ lines, discount = null, method = 'standard' }) {
  const subtotal = lines.reduce((sum, l) => sum + l.unitPrice * l.quantity, 0);
  const discountPence = discountAmount(discount, subtotal);
  const discountedSubtotal = subtotal - discountPence;
  const shipping = shippingCost({ method, discountedSubtotal, discount });
  const total = discountedSubtotal + shipping;
  return {
    subtotal,
    discount: discountPence,
    shipping,
    vat: vatIncluded(total),
    total,
  };
}
