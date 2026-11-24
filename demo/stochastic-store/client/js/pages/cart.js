import { h, clear } from '../ui.js';
import { state } from '../state.js';
import { cartLines, totalsTable, freeShippingMeter, discountBox } from '../components.js';

export default function cartPage() {
  const body = h('div', { class: 'cartpage__body' });
  const root = h('div', { class: 'page cartpage', 'data-testid': 'cart-page' },
    h('header', { class: 'page-head' }, h('p', { class: 'eyebrow' }, 'Review'), h('h1', { tabindex: '-1' }, 'The Ledger')),
    body);

  function paint() {
    const cart = state.cart;
    clear(body);
    if (!cart.lines.length) {
      body.append(cartLines(cart), h('a', { class: 'btn', href: '#/collections/all' }, 'Go find something'));
      return;
    }
    body.append(
      h('div', { class: 'cartpage__lines' }, freeShippingMeter(cart), cartLines(cart)),
      h('aside', { class: 'summary' }, h('h2', null, 'Summary'), discountBox(cart), totalsTable(cart, { showTaxNote: false }),
        h('p', { class: 'muted small' }, 'Tax is calculated at checkout.'),
        h('a', { class: 'btn btn--big', href: '#/checkout', 'data-testid': 'proceed-checkout' }, 'Proceed to checkout')),
    );
  }

  paint();
  const off = state.subscribe(paint);
  root.__cleanup = off;
  return root;
}
