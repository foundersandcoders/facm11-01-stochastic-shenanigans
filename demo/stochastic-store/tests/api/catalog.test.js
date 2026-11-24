import { describe, it, expect, vi } from 'vitest';
import request from 'supertest';
import { createApp } from '../../src/app.js';
import { createStore } from '../../src/lib/store.js';
import { createRequire } from 'node:module';
import { makeShop } from '../helpers.js';

const require = createRequire(import.meta.url);
const data = require('../../src/data/products.json');

describe('catalog data integrity', () => {
  it('has unique product handles and variant ids', () => {
    const handles = data.products.map((p) => p.handle);
    const variantIds = data.products.flatMap((p) => p.variants.map((v) => v.id));
    expect(new Set(handles).size).toBe(handles.length);
    expect(new Set(variantIds).size).toBe(variantIds.length);
  });

  it('only references collections that exist', () => {
    const known = new Set(data.collections.map((c) => c.handle));
    for (const p of data.products) expect(known.has(p.collection), p.handle).toBe(true);
  });

  it('has integer-cent prices, at least one variant and non-negative stock', () => {
    for (const p of data.products) {
      expect(Number.isInteger(p.price) && p.price > 0, `${p.handle} price`).toBe(true);
      expect(p.variants.length, `${p.handle} variants`).toBeGreaterThan(0);
      for (const v of p.variants) expect(v.stock).toBeGreaterThanOrEqual(0);
    }
  });

  it('keeps at least one sold-out product and one sold-out variant for edge-case coverage', () => {
    expect(data.products.some((p) => p.variants.every((v) => v.stock === 0))).toBe(true);
    expect(data.products.some((p) => p.variants.some((v) => v.stock === 0) && p.variants.some((v) => v.stock > 0))).toBe(true);
  });
});

describe('GET /api/products', () => {
  it('lists every product with availability flags', async () => {
    const { agent } = makeShop();
    const res = await agent.get('/api/products').expect(200);
    expect(res.body.products).toHaveLength(data.products.length);
    const swan = res.body.products.find((p) => p.handle === 'black-swan-plush');
    expect(swan.inStock).toBe(false);
  });

  it('filters by collection', async () => {
    const { agent } = makeShop();
    const res = await agent.get('/api/products?collection=snacks').expect(200);
    expect(res.body.products.length).toBeGreaterThan(0);
    expect(res.body.products.every((p) => p.collection === 'snacks')).toBe(true);
  });

  it('searches title, tagline and tags case-insensitively', async () => {
    const { agent } = makeShop();
    const byTitle = await agent.get('/api/products?q=MARKOV').expect(200);
    expect(byTitle.body.products.map((p) => p.handle)).toEqual(['markov-chain-hoodie']);
    const byTag = await agent.get('/api/products?q=bestseller').expect(200);
    expect(byTag.body.products.length).toBeGreaterThan(1);
  });

  it('returns an empty list, not an error, when nothing matches', async () => {
    const { agent } = makeShop();
    const res = await agent.get('/api/products?q=zzzzzz').expect(200);
    expect(res.body.products).toEqual([]);
  });

  it('hides sold-out products with inStock=true', async () => {
    const { agent } = makeShop();
    const res = await agent.get('/api/products?inStock=true').expect(200);
    expect(res.body.products.every((p) => p.inStock)).toBe(true);
    expect(res.body.products.find((p) => p.handle === 'black-swan-plush')).toBeUndefined();
  });

  it.each([
    ['price-asc', (a, b) => a.price <= b.price],
    ['price-desc', (a, b) => a.price >= b.price],
    ['title-asc', (a, b) => a.title.localeCompare(b.title) <= 0],
  ])('sorts by %s', async (sort, inOrder) => {
    const { agent } = makeShop();
    const { products } = (await agent.get(`/api/products?sort=${sort}`).expect(200)).body;
    for (let i = 1; i < products.length; i++) expect(inOrder(products[i - 1], products[i])).toBe(true);
  });

  it('rejects an unknown sort key', async () => {
    const { agent } = makeShop();
    const res = await agent.get('/api/products?sort=chaos').expect(400);
    expect(res.body.error.code).toBe('bad_sort');
  });

  it('treats a blank query as no filter', async () => {
    const { agent } = makeShop();
    const all = await agent.get('/api/products').expect(200);
    const blank = await agent.get('/api/products?q=%20%20&sort=featured').expect(200);
    expect(blank.body.products).toHaveLength(all.body.products.length);
  });
});

describe('GET /api/products/:handle', () => {
  it('returns one product', async () => {
    const { agent } = makeShop();
    const res = await agent.get('/api/products/allegedly-fair-die').expect(200);
    expect(res.body.product.title).toBe('The Allegedly Fair Die');
    expect(res.body.product.variants).toHaveLength(3);
  });

  it('404s for an unknown handle', async () => {
    const { agent } = makeShop();
    const res = await agent.get('/api/products/nope').expect(404);
    expect(res.body.error.code).toBe('not_found');
  });
});

describe('misc endpoints', () => {
  it('serves collections, shipping methods and health', async () => {
    const { agent } = makeShop();
    expect((await agent.get('/api/collections').expect(200)).body.collections).toHaveLength(data.collections.length);
    expect((await agent.get('/api/shipping-methods').expect(200)).body.methods.map((m) => m.id)).toEqual(['standard', 'express']);
    expect((await agent.get('/api/health').expect(200)).body).toEqual({ status: 'ok' });
  });

  it('returns JSON 404 for unknown API routes', async () => {
    const { agent } = makeShop();
    const res = await agent.get('/api/nothing-here').expect(404);
    expect(res.body.error.code).toBe('not_found');
  });

  it('serves the storefront shell', async () => {
    const { agent } = makeShop();
    const res = await agent.get('/').expect(200);
    expect(res.text).toContain('Stochastic Shenanigans');
  });

  it('does not advertise the framework', async () => {
    const { agent } = makeShop();
    const res = await agent.get('/api/health');
    expect(res.headers['x-powered-by']).toBeUndefined();
  });
});

describe('unexpected failures', () => {
  it('returns an opaque JSON 500 and never leaks internals', async () => {
    const store = createStore();
    store.listProducts = () => {
      throw new Error('db password is hunter2');
    };
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {});
    const res = await request(createApp({ store, staticDir: '.' })).get('/api/products').expect(500);
    expect(res.body.error.code).toBe('internal');
    expect(JSON.stringify(res.body)).not.toContain('hunter2');
    expect(spy).toHaveBeenCalled();
    spy.mockRestore();
  });
});
