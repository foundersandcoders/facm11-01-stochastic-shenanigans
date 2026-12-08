import { h, money } from './ui.js';
import { art } from './art.js';
import { cartActions } from './state.js';
import { FREE_SHIPPING_THRESHOLD as FREE_SHIPPING } from '../../src/lib/pricing.js';

export function productCard(p, index = 0) {
  const tilt = ((index * 7) % 5) - 2; // deterministic -2..2 deg "randomness"
  const badge = !p.inStock ? ['sold out', 'badge--out'] : p.tags.includes('new') ? ['new', 'badge--new'] : p.tags.includes('bestseller') ? ['bestseller', 'badge--hot'] : null;
  return h(
    'a',
    { class: 'card', href: `#/products/${p.handle}`, 'data-testid': 'product-card', 'data-handle': p.handle, style: `--tilt:${tilt}deg` },
    h('div', { class: 'card__fig' }, art(p.glyph, p.hue, { label: '' }), badge && h('span', { class: `badge ${badge[1]}` }, badge[0])),
    h('div', { class: 'card__body' },
      h('p', { class: 'card__fignum' }, `Fig. ${String(index + 1).padStart(2, '0')}`),
      h('h3', { class: 'card__title' }, p.title),
      h('p', { class: 'card__tag' }, p.tagline),
      h('p', { class: 'card__price' }, money(p.price)),
    ),
  );
}

export function qtyStepper({ value, min = 1, max = 10, label, onChange }) {
  const input = h('input', { type: 'number', min, max, value, 'aria-label': label, 'data-testid': 'qty-input' });
  const commit = (n) => {
    const next = Math.max(min, Math.min(max, Number.isFinite(n) ? n : min));
    input.value = next;
    onChange(next);
  };
  input.addEventListener('change', () => commit(Math.trunc(Number(input.value))));
  return h('div', { class: 'stepper' },
    h('button', { type: 'button', 'aria-label': `Decrease quantity of ${label}`, 'data-testid': 'qty-dec', onClick: () => commit(Number(input.value) - 1) }, '−'),
    input,
    h('button', { type: 'button', 'aria-label': `Increase quantity of ${label}`, 'data-testid': 'qty-inc', onClick: () => commit(Number(input.value) + 1) }, '+'),
  );
}

export function cartLines(cart) {
  if (!cart.lines.length) return h('p', { class: 'empty', 'data-testid': 'cart-empty' }, 'Your ledger is empty. Nothing has happened yet.');
  return h('ul', { class: 'lines' }, cart.lines.map((l) => {
    const stepper = qtyStepper({ value: l.quantity, max: Math.max(1, l.maxQty), label: `${l.title} (${l.variantLabel})`, onChange: (n) => n !== l.quantity && cartActions.setQty(l.variantId, n) });
    return h('li', { class: 'line', 'data-testid': 'cart-line', 'data-variant': l.variantId },
      h('a', { class: 'line__art', href: `#/products/${l.handle}`, 'aria-hidden': 'true', tabindex: '-1' }, art(l.glyph, l.hue)),
      h('div', { class: 'line__info' },
        h('a', { class: 'line__title', href: `#/products/${l.handle}` }, l.title),
        h('p', { class: 'muted' }, l.variantLabel, ' · ', money(l.unitPrice)),
        h('div', { class: 'line__actions' }, stepper,
          h('button', { type: 'button', class: 'linkbtn', 'data-testid': 'remove-line', 'aria-label': `Remove ${l.title} (${l.variantLabel})`, onClick: () => cartActions.remove(l.variantId) }, 'Remove')),
      ),
      h('p', { class: 'line__total', 'data-testid': 'line-total' }, money(l.lineTotal)),
    );
  }));
}

export function totalsTable(cart) {
  const t = cart.totals;
  const row = (label, value, testid, cls = '') => h('div', { class: `totals__row ${cls}` }, h('dt', null, label), h('dd', { 'data-testid': testid }, value));
  return h('dl', { class: 'totals' },
    row('Subtotal', money(t.subtotal), 'subtotal'),
    cart.discount && row(`Discount (${cart.discount.code})`, `-${money(t.discount)}`, 'discount', 'totals__row--good'),
    row('Shipping', t.shipping === 0 && t.subtotal > 0 ? 'FREE' : money(t.shipping), 'shipping'),
    row('Total', money(t.total), 'total', 'totals__row--grand'),
    t.total > 0 && row('Includes VAT', money(t.vat), 'vat', 'totals__row--note'),
  );
}

export function freeShippingMeter(cart) {
  const net = cart.totals.subtotal - cart.totals.discount;
  const pct = Math.min(100, Math.round((net / FREE_SHIPPING) * 100));
  const left = FREE_SHIPPING - net;
  return h('div', { class: 'meter', 'data-testid': 'shipping-meter' },
    h('p', null, left > 0 ? `You're ${money(left)} from free standard shipping.` : 'Free standard shipping unlocked. The odds are in your favour.'),
    h('div', { class: 'meter__bar', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': String(pct), 'aria-label': 'Progress to free shipping' }, h('span', { style: `width:${pct}%` })),
  );
}

export function discountBox(cart) {
  const input = h('input', { id: `disc-${Math.random().toString(36).slice(2, 7)}`, name: 'code', type: 'text', placeholder: 'SHENANIGANS10', autocomplete: 'off', 'data-testid': 'discount-input' });
  const label = h('label', { class: 'sr-only', for: input.id }, 'Discount code');
  const form = h('form', { class: 'discount', onSubmit: (e) => { e.preventDefault(); if (input.value.trim()) cartActions.discount(input.value); } },
    label, input, h('button', { type: 'submit', class: 'btn btn--small', 'data-testid': 'discount-apply' }, 'Apply'));
  const roll = h('button', { type: 'button', class: 'btn btn--small btn--ghost', 'data-testid': 'roll-die',
    onClick: async (e) => {
      const btn = e.currentTarget;
      btn.classList.add('rolling');
      await new Promise((r) => setTimeout(r, matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 600));
      await cartActions.discount('ROLLTHEDIE');
      btn.classList.remove('rolling');
    } }, h('span', { class: 'die-emoji', 'aria-hidden': 'true' }, '⚄'), ' Roll for a discount');
  return h('div', { class: 'discountbox' },
    cart.discount
      ? h('p', { class: 'applied', 'data-testid': 'discount-applied' }, h('strong', null, cart.discount.label), ` (${cart.discount.code}) `,
          h('button', { type: 'button', class: 'linkbtn', 'data-testid': 'discount-remove', onClick: () => cartActions.clearDiscount() }, 'Remove'))
      : [form, roll],
  );
}
