import { h, clear } from './ui.js';
import { state } from './state.js';
import { cartLines, totalsTable, freeShippingMeter, discountBox } from './components.js';

const drawer = () => document.getElementById('drawer');

function paint() {
  const el = drawer();
  const cart = state.cart;
  if (!cart) return;
  const restoreFocus = el.contains(document.activeElement) ? document.activeElement?.dataset?.testid : null;
  clear(el);
  el.append(
    h('div', { class: 'drawer__inner' },
      h('header', { class: 'drawer__head' },
        h('h2', { id: 'drawer-title' }, 'The Ledger'),
        h('button', { type: 'button', class: 'linkbtn', 'data-testid': 'drawer-close', 'aria-label': 'Close cart', onClick: closeDrawer }, 'Close ✕')),
      h('div', { class: 'drawer__body' }, cart.lines.length > 0 && freeShippingMeter(cart), cartLines(cart)),
      cart.lines.length > 0 && h('footer', { class: 'drawer__foot' },
        discountBox(cart),
        totalsTable(cart, { showTaxNote: false }),
        h('p', { class: 'muted small' }, 'Tax calculated at checkout.'),
        h('div', { class: 'drawer__cta' },
          h('a', { class: 'btn btn--ghost', href: '#/cart', 'data-testid': 'view-cart', onClick: closeDrawer }, 'View ledger'),
          h('a', { class: 'btn', href: '#/checkout', 'data-testid': 'drawer-checkout', onClick: closeDrawer }, 'Checkout'))),
    ),
  );
  if (restoreFocus) el.querySelector(`[data-testid="${restoreFocus}"]`)?.focus();
}

export function openDrawer() {
  paint();
  if (!drawer().open) drawer().showModal();
}

export function closeDrawer() {
  if (drawer().open) drawer().close();
}

export function initDrawer() {
  const el = drawer();
  state.subscribe(() => el.open && paint());
  // Click on the backdrop (the dialog element itself) closes it.
  el.addEventListener('click', (e) => e.target === el && closeDrawer());
  document.getElementById('cart-btn').addEventListener('click', openDrawer);
  // Back/forward or any route change must not leave a modal drawer stranded open.
  window.addEventListener('hashchange', closeDrawer);
}
