// Hash routes. Each page module has a default component and an optional async
// load({ params, query }); the app keeps showing the current page until the next
// one's data has loaded, like the original client.
import Home, { load as loadHome } from './pages/Home.jsx';
import CollectionPage, { load as loadCollection } from './pages/CollectionPage.jsx';
import ProductPage, { load as loadProduct } from './pages/ProductPage.jsx';
import CartPage from './pages/CartPage.jsx';
import Checkout, { load as loadCheckout } from './pages/Checkout.jsx';
import Confirmation, { load as loadConfirmation } from './pages/Confirmation.jsx';

export const routes = [
  { pattern: /^\/$/, Page: Home, load: loadHome, title: 'Home' },
  { pattern: /^\/collections\/(?<handle>[\w-]+)$/, Page: CollectionPage, load: loadCollection, title: 'Collection' },
  { pattern: /^\/search$/, Page: CollectionPage, load: (ctx) => loadCollection({ ...ctx, params: { handle: 'search' } }), title: 'Search', params: { handle: 'search' } },
  { pattern: /^\/products\/(?<handle>[\w-]+)$/, Page: ProductPage, load: loadProduct, title: 'Product' },
  { pattern: /^\/cart$/, Page: CartPage, title: 'Your ledger' },
  { pattern: /^\/checkout$/, Page: Checkout, load: loadCheckout, title: 'Checkout' },
  { pattern: /^\/orders\/(?<id>[\w-]+)$/, Page: Confirmation, load: loadConfirmation, title: 'Order confirmed' },
];

export function parseHash(hash = location.hash) {
  const raw = hash.slice(1) || '/';
  const [path, qs = ''] = raw.split('?');
  return { path, query: new URLSearchParams(qs) };
}

export function matchRoute(path) {
  for (const route of routes) {
    const match = route.pattern.exec(path);
    if (match) return { route, params: { ...match.groups, ...route.params } };
  }
  return null;
}
