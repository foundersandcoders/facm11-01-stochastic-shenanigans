import { h, clear, append, money } from '../ui.js';
import { api, ApiError } from '../api.js';
import { state } from '../state.js';
import { art } from '../art.js';
import { totalsTable } from '../components.js';
import { shippingCost } from '../../../src/lib/pricing.js';

function field({ id, name, label, type = 'text', autocomplete, autocapitalize, placeholder, inputmode, maxlength, value = '' }) {
  const errId = `${id}-err`;
  return h('div', { class: 'field', 'data-field': name },
    h('label', { for: id }, label),
    h('input', { id, name, type, autocomplete, autocapitalize, placeholder, inputmode, maxlength, value, 'aria-describedby': errId, 'data-testid': id }),
    h('p', { class: 'field__error', id: errId, 'data-testid': `${id}-error` }));
}

const get = (form, name) => form.elements[name].value;

export default async function checkout() {
  const cart = state.cart;
  if (!cart.lines.length) {
    return h('div', { class: 'page', 'data-testid': 'checkout-empty' },
      h('header', { class: 'page-head' }, h('h1', { tabindex: '-1' }, 'Nothing to check out')),
      h('p', { class: 'muted' }, 'Your ledger is empty.'), h('a', { class: 'btn', href: '#/collections/all' }, 'Browse the shop'));
  }

  const methods = await api.shippingMethods();
  const summary = h('aside', { class: 'summary', 'data-testid': 'checkout-summary', 'aria-label': 'Order summary' });
  const formError = h('p', { class: 'form-error', role: 'alert', 'data-testid': 'form-error' });
  const submit = h('button', { type: 'submit', class: 'btn btn--big', 'data-testid': 'place-order' }, 'Place order');

  const shipPrices = new Map(methods.map((m) => [m.id, h('strong', { 'data-testid': `ship-${m.id}-price` })]));
  const shipRadios = methods.map((m, i) =>
    h('label', { class: 'ship' },
      h('input', { type: 'radio', name: 'shippingMethod', value: m.id, checked: i === 0, 'data-testid': `ship-${m.id}` }),
      h('span', null, m.label), shipPrices.get(m.id)));

  // Each option shows what it would cost for this cart, so a free option says FREE.
  function priceShipOptions(c) {
    const discountedSubtotal = c.totals.subtotal - c.totals.discount;
    for (const [method, el] of shipPrices) {
      const cost = shippingCost({ method, discountedSubtotal, discount: c.discount });
      el.textContent = cost === 0 ? 'FREE' : money(cost);
    }
  }
  priceShipOptions(cart);

  const form = h('form', { class: 'checkout__form', novalidate: true, 'data-testid': 'checkout-form' },
    h('fieldset', null, h('legend', null, '1 · Contact'),
      field({ id: 'email', name: 'email', label: 'Email', type: 'email', autocomplete: 'email' })),
    h('fieldset', null, h('legend', null, '2 · Ship to'),
      field({ id: 'name', name: 'name', label: 'Full name', autocomplete: 'name' }),
      field({ id: 'address1', name: 'address1', label: 'Street address', autocomplete: 'address-line1' }),
      field({ id: 'address2', name: 'address2', label: 'Flat, building (optional)', autocomplete: 'address-line2' }),
      h('div', { class: 'field-row' },
        field({ id: 'city', name: 'city', label: 'Town or city', autocomplete: 'address-level2' }),
        field({ id: 'county', name: 'county', label: 'County (optional)', autocomplete: 'address-level1' }),
        field({ id: 'postcode', name: 'postcode', label: 'Postcode', autocomplete: 'postal-code', autocapitalize: 'characters', maxlength: '8', placeholder: 'SW1A 1AA' }))),
    h('fieldset', null, h('legend', null, '3 · Delivery'), shipRadios),
    h('fieldset', null, h('legend', null, '4 · Payment'),
      h('p', { class: 'muted small' }, 'Demo only. Use 4242 4242 4242 4242. (4000 0000 0000 0002 is declined.)'),
      field({ id: 'cardNumber', name: 'cardNumber', label: 'Card number', autocomplete: 'cc-number', inputmode: 'numeric', placeholder: '4242 4242 4242 4242' }),
      h('div', { class: 'field-row' },
        field({ id: 'expiry', name: 'expiry', label: 'Expiry (MM/YY)', autocomplete: 'cc-exp', placeholder: '12/30' }),
        field({ id: 'cvc', name: 'cvc', label: 'CVC', autocomplete: 'cc-csc', inputmode: 'numeric', maxlength: '4' }))),
    formError, submit);

  const FIELD_FOR = {
    'contact.email': 'email', 'shipping.name': 'name', 'shipping.address1': 'address1', 'shipping.city': 'city',
    'shipping.postcode': 'postcode', 'payment.cardNumber': 'cardNumber', 'payment.expiry': 'expiry', 'payment.cvc': 'cvc',
  };

  function showErrors(details = {}) {
    form.querySelectorAll('.field').forEach((f) => {
      f.classList.remove('field--bad');
      f.querySelector('input').removeAttribute('aria-invalid');
      f.querySelector('.field__error').textContent = '';
    });
    let first = null;
    for (const [key, message] of Object.entries(details)) {
      const el = form.elements[FIELD_FOR[key]];
      if (!el) continue;
      el.setAttribute('aria-invalid', 'true');
      el.closest('.field').classList.add('field--bad');
      el.closest('.field').querySelector('.field__error').textContent = message;
      first ??= el;
    }
    first?.focus();
  }

  async function refreshSummary() {
    let c = state.cart;
    try {
      c = await api.quote(get(form, 'shippingMethod') || 'standard');
    } catch { /* keep the last known cart */ }
    priceShipOptions(c);
    append(clear(summary), [
      h('h2', null, 'Order summary'),
      h('ul', { class: 'mini' }, c.lines.map((l) => h('li', { 'data-testid': 'summary-line' },
        h('span', { class: 'mini__art' }, art(l.glyph, l.hue), h('b', null, l.quantity)),
        h('span', { class: 'mini__t' }, l.title, h('small', null, l.variantLabel)), h('span', null, money(l.lineTotal))))),
      c.discount && h('p', { class: 'applied' }, `${c.discount.label} (${c.discount.code})`),
      totalsTable(c),
      h('a', { class: 'linkbtn', href: '#/cart' }, '← Edit ledger'),
    ]);
  }

  form.addEventListener('change', refreshSummary);

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    formError.textContent = '';
    showErrors();
    submit.disabled = true;
    submit.textContent = 'Placing order…';
    try {
      const order = await api.checkout({
        contact: { email: get(form, 'email') },
        shipping: { name: get(form, 'name'), address1: get(form, 'address1'), address2: get(form, 'address2'), city: get(form, 'city'), county: get(form, 'county'), postcode: get(form, 'postcode') },
        shippingMethod: get(form, 'shippingMethod'),
        payment: { cardNumber: get(form, 'cardNumber'), expiry: get(form, 'expiry'), cvc: get(form, 'cvc') },
      });
      await state.refresh();
      location.hash = `#/orders/${order.id}`;
    } catch (err) {
      if (err instanceof ApiError && err.code === 'validation_failed') {
        formError.textContent = err.message;
        showErrors(err.details);
      } else {
        formError.textContent = err instanceof ApiError ? err.message : 'Something went sideways.';
        await state.refresh().catch(() => {});
      }
      submit.disabled = false;
      submit.textContent = 'Place order';
    }
  });

  await refreshSummary();
  return h('div', { class: 'page checkout', 'data-testid': 'checkout' },
    h('header', { class: 'page-head' }, h('p', { class: 'eyebrow' }, 'Almost certainly'), h('h1', { tabindex: '-1' }, 'Checkout')),
    h('div', { class: 'checkout__grid' }, form, summary));
}
