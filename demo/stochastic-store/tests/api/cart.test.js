import { describe, it, expect } from 'vitest';
import request from 'supertest';
import { makeShop } from '../helpers.js';
import { createApp } from '../../src/app.js';
import { MAX_LINE_QTY } from '../../src/lib/store.js';

const add = (agent, variantId, quantity) => agent.post('/api/cart/items').send({ variantId, quantity });

describe('cart', () => {
  it('starts empty and sets a cart cookie', async () => {
    const { agent } = makeShop();
    const res = await agent.get('/api/cart').expect(200);
    expect(res.body.cart.lines).toEqual([]);
    expect(res.body.cart.itemCount).toBe(0);
    expect(res.headers['set-cookie'].join(';')).toMatch(/ss_cart=.*HttpOnly/i);
  });

  it('adds an item and prices it', async () => {
    const { agent } = makeShop();
    const res = await add(agent, 'die-d6', 2).expect(201);
    expect(res.body.cart.lines[0]).toMatchObject({ variantId: 'die-d6', quantity: 2, unitPrice: 1200, lineTotal: 2400 });
    expect(res.body.cart.totals.subtotal).toBe(2400);
    expect(res.body.cart.itemCount).toBe(2);
  });

  it('defaults quantity to 1 and merges repeat adds into one line', async () => {
    const { agent } = makeShop();
    await agent.post('/api/cart/items').send({ variantId: 'coin-std' }).expect(201);
    const res = await add(agent, 'coin-std', 2).expect(201);
    expect(res.body.cart.lines).toHaveLength(1);
    expect(res.body.cart.lines[0].quantity).toBe(3);
  });

  it('persists across requests via the cookie but isolates visitors', async () => {
    const { store, agent } = makeShop();
    await add(agent, 'coin-std', 1).expect(201);
    expect((await agent.get('/api/cart')).body.cart.itemCount).toBe(1);
    const stranger = request.agent(createApp({ store, staticDir: '.' }));
    expect((await stranger.get('/api/cart')).body.cart.itemCount).toBe(0);
  });

  it('mints a fresh cart when the cookie points at nothing', async () => {
    const { agent } = makeShop();
    const res = await agent.get('/api/cart').set('Cookie', 'ss_cart=cart_bogus').expect(200);
    expect(res.body.cart.id).not.toBe('cart_bogus');
  });

  it('updates and removes lines', async () => {
    const { agent } = makeShop();
    await add(agent, 'die-d6', 1);
    const updated = await agent.patch('/api/cart/items/die-d6').send({ quantity: 4 }).expect(200);
    expect(updated.body.cart.lines[0].quantity).toBe(4);
    const removed = await agent.delete('/api/cart/items/die-d6').expect(200);
    expect(removed.body.cart.lines).toEqual([]);
  });

  describe('rejections', () => {
    it('unknown variant -> 404', async () => {
      const { agent } = makeShop();
      expect((await add(agent, 'ghost', 1).expect(404)).body.error.code).toBe('variant_not_found');
    });

    it.each([[0], [-1], [1.5], ['2'], [null]])('quantity %j -> 400', async (q) => {
      const { agent } = makeShop();
      const res = await agent.post('/api/cart/items').send({ variantId: 'die-d6', quantity: q }).expect(400);
      expect(res.body.error.code).toBe('bad_quantity');
    });

    it('sold-out variant -> 409', async () => {
      const { agent } = makeShop();
      const res = await add(agent, 'hoodie-xl', 1).expect(409);
      expect(res.body.error).toMatchObject({ code: 'insufficient_stock', message: expect.stringMatching(/sold out/) });
    });

    it('more than the stock on hand -> 409 naming what is left', async () => {
      const { agent } = makeShop();
      const res = await add(agent, 'die-d100', 7).expect(409);
      expect(res.body.error.message).toMatch(/Only 6/);
    });

    it('stock limit applies across repeated adds, not just per request', async () => {
      const { agent } = makeShop();
      await add(agent, 'boots-10', 3).expect(201);
      await add(agent, 'boots-10', 1).expect(409);
    });

    it(`more than ${MAX_LINE_QTY} of one item -> 409`, async () => {
      const { agent } = makeShop();
      expect((await add(agent, 'coin-std', MAX_LINE_QTY + 1).expect(409)).body.error.code).toBe('max_quantity');
    });

    it('patch/delete of an item not in the cart -> 404', async () => {
      const { agent } = makeShop();
      await agent.patch('/api/cart/items/die-d6').send({ quantity: 2 }).expect(404);
      await agent.delete('/api/cart/items/die-d6').expect(404);
    });

    it('malformed JSON -> 400, oversize body -> 413', async () => {
      const { agent } = makeShop();
      const bad = await agent.post('/api/cart/items').set('Content-Type', 'application/json').send('{nope').expect(400);
      expect(bad.body.error.code).toBe('bad_json');
      const big = await agent.post('/api/cart/items').send({ variantId: 'x'.repeat(30000) }).expect(413);
      expect(big.body.error.code).toBe('too_large');
    });
  });
});

describe('cart discounts', () => {
  it('applies a code and reflects it in totals', async () => {
    const { agent } = makeShop();
    await add(agent, 'tea-30', 2); // $28.00
    const res = await agent.post('/api/cart/discount').send({ code: 'shenanigans10' }).expect(200);
    expect(res.body.cart.discount.code).toBe('SHENANIGANS10');
    expect(res.body.cart.totals.discount).toBe(280);
  });

  it('rejects an invalid code with 422 and leaves the cart untouched', async () => {
    const { agent } = makeShop();
    await add(agent, 'tea-30', 1);
    const res = await agent.post('/api/cart/discount').send({ code: 'BOGUS' }).expect(422);
    expect(res.body.error.code).toBe('bad_discount');
    expect((await agent.get('/api/cart')).body.cart.discount).toBeNull();
  });

  it('removes a code', async () => {
    const { agent } = makeShop();
    await add(agent, 'tea-30', 1);
    await agent.post('/api/cart/discount').send({ code: 'SHENANIGANS10' });
    const res = await agent.delete('/api/cart/discount').expect(200);
    expect(res.body.cart.discount).toBeNull();
  });

  it('drops a minimum-spend code when the cart falls below the minimum', async () => {
    const { agent } = makeShop();
    await add(agent, 'tea-30', 3); // $42
    await agent.post('/api/cart/discount').send({ code: 'MEANREVERT' }).expect(200);
    const res = await agent.patch('/api/cart/items/tea-30').send({ quantity: 1 }).expect(200);
    expect(res.body.cart.discount).toBeNull();
  });

  it('is deterministic under a seeded RNG: same seed, same roll', async () => {
    const roll = async (seed) => {
      const { agent } = makeShop({ seed });
      await add(agent, 'tea-30', 1);
      return (await agent.post('/api/cart/discount').send({ code: 'ROLLTHEDIE' }).expect(200)).body.cart.discount.value;
    };
    expect(await roll(42)).toBe(await roll(42));
    const v = await roll(42);
    expect(v).toBeGreaterThanOrEqual(5);
    expect(v).toBeLessThanOrEqual(25);
  });
});

describe('checkout quote', () => {
  it('prices shipping and tax for a destination', async () => {
    const { agent } = makeShop();
    await add(agent, 'tea-30', 1); // $14
    const res = await agent.post('/api/checkout/quote').send({ shippingMethod: 'express', state: 'CA' }).expect(200);
    expect(res.body.cart.totals).toEqual({ subtotal: 1400, discount: 0, shipping: 1495, tax: 102, total: 2997 }); // 1400 * 7.25% = 101.5, rounds up
  });

  it('rejects an unknown shipping method', async () => {
    const { agent } = makeShop();
    await agent.post('/api/checkout/quote').send({ shippingMethod: 'pigeon' }).expect(400);
  });
});
