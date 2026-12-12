import express from 'express';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createStore, ShopError } from './lib/store.js';
import { SHIPPING_METHODS } from './lib/pricing.js';

// Production build output from `vite build`.
export const DEFAULT_STATIC_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'dist');
const CART_COOKIE = 'ss_cart';

function readCookie(req, name) {
  const header = req.headers.cookie ?? '';
  for (const part of header.split(';')) {
    const [k, ...rest] = part.trim().split('=');
    if (k === name) return decodeURIComponent(rest.join('='));
  }
  return null;
}

export function createApp({ store = createStore(), staticDir = DEFAULT_STATIC_DIR } = {}) {
  const app = express();
  app.disable('x-powered-by');
  app.use(express.json({ limit: '20kb' }));

  // Resolve (or lazily mint) the visitor's cart.
  function cartId(req, res) {
    let id = readCookie(req, CART_COOKIE);
    if (!id || !store.hasCart(id)) {
      id = store.createCart();
      res.cookie(CART_COOKIE, id, { httpOnly: true, sameSite: 'lax', path: '/', maxAge: 7 * 864e5 });
    }
    return id;
  }

  const api = express.Router();

  api.get('/health', (_req, res) => res.json({ status: 'ok' }));
  api.get('/collections', (_req, res) => res.json({ collections: store.collections() }));
  api.get('/shipping-methods', (_req, res) => res.json({ methods: Object.values(SHIPPING_METHODS) }));

  api.get('/products', (req, res) => {
    const { collection, q, sort, inStock } = req.query;
    res.json({ products: store.listProducts({ collection, q, sort, inStock: inStock === 'true' }) });
  });
  api.get('/products/:handle', (req, res) => res.json({ product: store.getProduct(req.params.handle) }));

  api.get('/cart', (req, res) => res.json({ cart: store.getCart(cartId(req, res)) }));
  api.post('/cart/items', (req, res) => {
    const { variantId, quantity = 1 } = req.body ?? {};
    res.status(201).json({ cart: store.addItem(cartId(req, res), variantId, quantity) });
  });
  api.patch('/cart/items/:variantId', (req, res) => {
    res.json({ cart: store.setQuantity(cartId(req, res), req.params.variantId, req.body?.quantity) });
  });
  api.delete('/cart/items/:variantId', (req, res) => {
    res.json({ cart: store.removeItem(cartId(req, res), req.params.variantId) });
  });
  api.post('/cart/discount', (req, res) => {
    res.json({ cart: store.applyDiscount(cartId(req, res), req.body?.code) });
  });
  api.delete('/cart/discount', (req, res) => res.json({ cart: store.removeDiscount(cartId(req, res)) }));

  api.post('/checkout/quote', (req, res) => {
    const { shippingMethod } = req.body ?? {};
    res.json({ cart: store.quote(cartId(req, res), { method: shippingMethod }) });
  });
  api.post('/checkout', (req, res) => {
    const order = store.checkout(cartId(req, res), req.body);
    res.status(201).json({ order });
  });
  api.get('/orders/:id', (req, res) => res.json({ order: store.getOrder(req.params.id) }));

  api.use((_req, _res, next) => next(new ShopError(404, 'not_found', 'No such API route.')));
  app.use('/api', api);

  app.use(express.static(staticDir));

  // No build yet (e.g. `node src/server.js` before `vite build`, or opening the API port during
  // `npm run dev`): explain how to reach the storefront instead of Express's bare "Cannot GET /".
  if (!fs.existsSync(path.join(staticDir, 'index.html'))) {
    app.get('/', (_req, res) => {
      res.status(503).type('html').send(
        '<!doctype html><meta charset="utf-8"><title>Storefront not built</title>' +
          '<h1>The storefront has not been built yet</h1>' +
          '<p>This port serves the JSON API (try <a href="/api/health">/api/health</a>).</p>' +
          '<ul><li>Developing? Run <code>npm run dev</code> and open ' +
          '<a href="http://localhost:5173">http://localhost:5173</a>.</li>' +
          '<li>Want the production build? Run <code>npm run preview</code> (or <code>npm run build</code> first).</li></ul>',
      );
    });
  }

  app.use((err, _req, res, _next) => {
    if (err instanceof ShopError) {
      return res.status(err.status).json({ error: { code: err.code, message: err.message, details: err.details } });
    }
    if (err.type === 'entity.parse.failed') {
      return res.status(400).json({ error: { code: 'bad_json', message: 'Request body is not valid JSON.' } });
    }
    if (err.type === 'entity.too.large') {
      return res.status(413).json({ error: { code: 'too_large', message: 'Request body too large.' } });
    }
    console.error(err);
    res.status(500).json({ error: { code: 'internal', message: 'Something went sideways.' } });
  });

  return app;
}
