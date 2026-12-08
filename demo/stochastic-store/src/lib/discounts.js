import { randInt } from './rng.js';
import { formatMoney } from './money.js';

// Static codes. ROLLTHEDIE is special: its percentage is rolled once, when applied.
const CODES = {
  SHENANIGANS10: { type: 'percent', value: 10, label: '10% off the lot' },
  MEANREVERT: { type: 'fixed', value: 500, minSubtotal: 3000, label: `${formatMoney(500, { whole: true })} off orders of ${formatMoney(3000, { whole: true })}+` },
  FREESHIP: { type: 'free_shipping', value: 0, label: 'Free standard shipping' },
  ROLLTHEDIE: { type: 'percent', rolled: true, label: 'Rolled discount' },
};

export const ROLL_MIN = 5;
export const ROLL_MAX = 25;

/**
 * Resolve a user-entered code against the current subtotal.
 * Returns { ok: true, discount } or { ok: false, error }.
 */
export function resolveDiscount(rawCode, subtotal, rng) {
  const code = String(rawCode ?? '').trim().toUpperCase();
  if (!code) return { ok: false, error: 'Enter a discount code.' };
  const def = CODES[code];
  if (!def) return { ok: false, error: `"${code}" is not a valid code.` };
  if (def.minSubtotal && subtotal < def.minSubtotal) {
    return { ok: false, error: `${code} needs a subtotal of at least ${formatMoney(def.minSubtotal, { whole: true })}.` };
  }
  if (def.rolled) {
    const value = randInt(rng, ROLL_MIN, ROLL_MAX);
    return { ok: true, discount: { code, type: 'percent', value, label: `Rolled ${value}% off` } };
  }
  return {
    ok: true,
    discount: { code, type: def.type, value: def.value, label: def.label, minSubtotal: def.minSubtotal ?? 0 },
  };
}

/** A discount with a minimum lapses if the cart drops below it. */
export function discountStillValid(discount, subtotal) {
  return !discount || subtotal >= (discount.minSubtotal ?? 0);
}

/** Pence taken off the subtotal by a discount. Never more than the subtotal. */
export function discountAmount(discount, subtotal) {
  if (!discount) return 0;
  if (discount.type === 'percent') return Math.round((subtotal * discount.value) / 100);
  if (discount.type === 'fixed') return Math.min(discount.value, subtotal);
  return 0;
}
