import { fileURLToPath } from 'node:url';
import request from 'supertest';
import { createApp } from '../src/app.js';
import { createStore } from '../src/lib/store.js';
import { createRng } from '../src/lib/rng.js';

const CLIENT_DIR = fileURLToPath(new URL('../client', import.meta.url));

export const FIXED_NOW = new Date('2026-06-15T12:00:00Z');

export const validCheckoutBody = (overrides = {}) => ({
  contact: { email: 'ada@example.com' },
  shipping: { name: 'Ada Lovelace', address1: '1 Analytical Way', city: 'New York', state: 'NY', zip: '10001' },
  shippingMethod: 'standard',
  payment: { cardNumber: '4242 4242 4242 4242', expiry: '12/30', cvc: '123' },
  ...overrides,
});

/** A fresh, isolated, deterministic shop plus a cookie-keeping HTTP agent. */
export function makeShop({ seed = 42, data } = {}) {
  const store = createStore({ rng: createRng(seed), now: () => FIXED_NOW, data });
  // API tests serve the un-built client source so they don't depend on `vite build`.
  const agent = request.agent(createApp({ store, staticDir: CLIENT_DIR }));
  return { store, agent };
}
