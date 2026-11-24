import { discountAmount } from './discounts.js';

export const SHIPPING_METHODS = {
  standard: { id: 'standard', label: 'Standard (3-5 days)', price: 595 },
  express: { id: 'express', label: 'Express (1-2 days)', price: 1495 },
};

export const FREE_SHIPPING_THRESHOLD = 7500; // post-discount subtotal, standard only

const TAX_RATES = { CA: 0.0725, NY: 0.08875, TX: 0.0625, WA: 0.065, OR: 0, DE: 0 };
export const DEFAULT_TAX_RATE = 0.07;

export function taxRateFor(state) {
  const key = String(state ?? '').toUpperCase();
  return key in TAX_RATES ? TAX_RATES[key] : DEFAULT_TAX_RATE;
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
 * Compute the full price breakdown. Tax applies to the discounted goods
 * only (shipping is not taxed). Every figure is integer cents.
 */
export function computeTotals({ lines, discount = null, method = 'standard', state = null }) {
  const subtotal = lines.reduce((sum, l) => sum + l.unitPrice * l.quantity, 0);
  const discountCents = discountAmount(discount, subtotal);
  const discountedSubtotal = subtotal - discountCents;
  const shipping = shippingCost({ method, discountedSubtotal, discount });
  const tax = state ? Math.round(discountedSubtotal * taxRateFor(state)) : 0;
  return {
    subtotal,
    discount: discountCents,
    shipping,
    tax,
    total: discountedSubtotal + shipping + tax,
  };
}
