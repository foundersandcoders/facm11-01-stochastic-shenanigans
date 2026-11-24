import { h, money } from '../ui.js';
import { api } from '../api.js';
import { art } from '../art.js';
import { qtyStepper } from '../components.js';
import { cartActions, state } from '../state.js';
import { openDrawer } from '../drawer.js';

// Deterministic "expected delight" figures so the spec sheet is stable per product.
function specSheet(p) {
  let seed = 0;
  for (const ch of p.handle) seed = (seed * 31 + ch.charCodeAt(0)) % 1000;
  const mu = (6 + (seed % 30) / 10).toFixed(1);
  const sigma = (0.8 + ((seed * 7) % 25) / 10).toFixed(1);
  return [['Expected delight (μ)', mu], ['Std. deviation (σ)', sigma], ['Sample size', 'n = 1'], ['Fig. ref', p.handle]];
}

export default async function product({ params }) {
  const p = await api.product(params.handle);
  const firstAvailable = p.variants.find((v) => v.available > 0);
  let variantId = firstAvailable?.id ?? p.variants[0].id;
  let qty = 1;
  const errorBox = h('p', { class: 'form-error', role: 'alert', 'data-testid': 'pdp-error' });
  const addBtn = h('button', { type: 'button', class: 'btn btn--big', 'data-testid': 'add-to-cart', disabled: !p.inStock }, p.inStock ? 'Add to ledger' : 'Sold out');

  const stepper = qtyStepper({ value: 1, max: 10, label: p.title, onChange: (n) => (qty = n) });

  const group = h('fieldset', { class: 'variants' },
    h('legend', null, 'Option'),
    p.variants.map((v) => {
      const id = `v-${v.id}`;
      return h('span', { class: 'variant' },
        h('input', { type: 'radio', name: 'variant', id, value: v.id, checked: v.id === variantId, disabled: v.available === 0, 'data-testid': 'variant-radio', onChange: () => (variantId = v.id) }),
        h('label', { for: id }, v.label, v.available === 0 && h('small', null, ' · sold out'), v.available > 0 && v.available <= 5 && h('small', { class: 'low' }, ` · only ${v.available} left`)));
    }));

  addBtn.addEventListener('click', async () => {
    errorBox.textContent = '';
    addBtn.disabled = true;
    const before = state.cart?.itemCount ?? 0;
    const ok = await cartActions.add(variantId, qty);
    addBtn.disabled = !p.inStock;
    if (ok) openDrawer();
    else if ((state.cart?.itemCount ?? 0) === before) errorBox.textContent = 'Could not add that. It may be out of stock.';
  });

  return h('div', { class: 'page pdp', 'data-testid': 'pdp' },
    h('nav', { class: 'crumbs', 'aria-label': 'Breadcrumb' }, h('a', { href: '#/' }, 'Home'), ' / ', h('a', { href: `#/collections/${p.collection}` }, p.collection.replaceAll('-', ' ')), ' / ', p.title),
    h('div', { class: 'pdp__grid' },
      h('div', { class: 'pdp__fig' }, art(p.glyph, p.hue, { label: `Illustration of ${p.title}` }), h('p', { class: 'figcap' }, `Fig. — ${p.title}, shown at 1:1 scale (not to scale).`)),
      h('div', { class: 'pdp__info' },
        h('p', { class: 'eyebrow' }, p.tags.length ? p.tags.join(' · ') : 'specimen'),
        h('h1', { tabindex: '-1', 'data-testid': 'pdp-title' }, p.title),
        h('p', { class: 'pdp__tagline' }, p.tagline),
        h('p', { class: 'pdp__price', 'data-testid': 'pdp-price' }, money(p.price)),
        p.inStock ? group : h('p', { class: 'soldout', 'data-testid': 'sold-out-note' }, 'Out of stock. A rare event, observed.'),
        p.inStock && h('div', { class: 'pdp__buy' }, h('div', null, h('span', { class: 'label' }, 'Qty'), stepper), addBtn),
        errorBox,
        h('p', { class: 'pdp__desc' }, p.description),
        h('table', { class: 'spec' }, h('tbody', null, specSheet(p).map(([k, v]) => h('tr', null, h('th', { scope: 'row' }, k), h('td', null, v))))),
      )),
  );
}
