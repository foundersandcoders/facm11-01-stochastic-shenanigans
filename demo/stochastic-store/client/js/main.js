import { h, clear, toast } from './ui.js';
import { ApiError } from './api.js';
import { state } from './state.js';
import { initDrawer } from './drawer.js';

import home from './pages/home.js';
import collection from './pages/collection.js';
import product from './pages/product.js';
import cartPage from './pages/cart.js';
import checkout from './pages/checkout.js';
import confirmation from './pages/confirmation.js';

const routes = [
  [/^\/$/, home, 'Home'],
  [/^\/collections\/(?<handle>[\w-]+)$/, collection, 'Collection'],
  [/^\/search$/, (ctx) => collection({ ...ctx, params: { handle: 'search' } }), 'Search'],
  [/^\/products\/(?<handle>[\w-]+)$/, product, 'Product'],
  [/^\/cart$/, cartPage, 'Your ledger'],
  [/^\/checkout$/, checkout, 'Checkout'],
  [/^\/orders\/(?<id>[\w-]+)$/, confirmation, 'Order confirmed'],
];

const main = document.getElementById('main');
let cleanup = null;
let navToken = 0;
let firstRender = true;

function notFound(message = 'That page fell outside the sample space.') {
  return h('div', { class: 'page', 'data-testid': 'not-found' },
    h('header', { class: 'page-head' }, h('p', { class: 'eyebrow' }, '404'), h('h1', { tabindex: '-1' }, 'Outlier detected.')),
    h('p', { class: 'muted' }, message), h('a', { class: 'btn', href: '#/' }, 'Return to the mean'));
}

async function render() {
  const token = ++navToken;
  const raw = location.hash.slice(1) || '/';
  const [path, qs = ''] = raw.split('?');
  const query = new URLSearchParams(qs);

  cleanup?.();
  cleanup = null;
  let view;
  let title = 'Not found';
  main.setAttribute('aria-busy', 'true');
  try {
    const hit = routes.map(([re, fn, t]) => [re.exec(path), fn, t]).find(([m]) => m);
    if (hit) {
      const [match, fn, t] = hit;
      title = t;
      view = await fn({ params: { ...match.groups }, query });
    } else view = notFound();
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) view = notFound(err.message);
    else if (err?.status === 404) view = notFound(err.message);
    else view = h('div', { class: 'page', 'data-testid': 'error-page', role: 'alert' }, h('h1', null, 'Something went sideways.'), h('p', { class: 'muted' }, err instanceof ApiError ? err.message : 'Please try again.'), h('a', { class: 'btn', href: '#/' }, 'Home'));
  }
  if (token !== navToken) return; // a newer navigation superseded this one

  cleanup = view.__cleanup ?? null;
  clear(main).append(view);
  main.removeAttribute('aria-busy');
  document.title = `${title} · Stochastic Shenanigans`;
  const sub = path.split('/')[2];
  document.querySelectorAll('.nav a').forEach((a) => a.classList.toggle('active', path.startsWith('/collections/') && a.dataset.nav === sub));
  window.scrollTo(0, 0);
  // Move focus to the new page heading on client-side navigations (screen readers announce it),
  // but not on first load, where it would skip past the "Skip to content" link.
  if (!firstRender) (view.querySelector('h1') ?? main).focus({ preventScroll: true });
  firstRender = false;
}

function syncCartBadge(cart) {
  const n = cart?.itemCount ?? 0;
  const el = document.getElementById('cart-count');
  el.textContent = n;
  el.setAttribute('aria-label', `${n} ${n === 1 ? 'item' : 'items'}`);
  el.classList.toggle('cart-btn__count--has', n > 0);
}

document.getElementById('search-form').addEventListener('submit', (e) => {
  e.preventDefault();
  const q = new FormData(e.currentTarget).get('q').trim();
  if (q) location.hash = `#/search?q=${encodeURIComponent(q)}`;
});

state.subscribe(syncCartBadge);
initDrawer();
window.addEventListener('hashchange', render);

try {
  await state.refresh();
} catch {
  toast('The shop is having a moment. Try refreshing.');
}
render();
