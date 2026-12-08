import { describe, it, expect } from 'vitest';
import { makeShop, validCheckoutBody } from '../helpers.js';
import { DECLINED_CARD } from '../../src/lib/store.js';

const add = (agent, variantId, quantity = 1) => agent.post('/api/cart/items').send({ variantId, quantity }).expect(201);

describe('POST /api/checkout', () => {
  it('places an order, decrements stock and empties the cart', async () => {
    const { agent, store } = makeShop();
    await add(agent, 'die-d100', 2);
    const res = await agent.post('/api/checkout').send(validCheckoutBody()).expect(201);
    const { order } = res.body;
    expect(order.id).toMatch(/^SS-[0-9A-F]{6}$/);
    expect(order.lines).toHaveLength(1);
    expect(order.totals).toEqual({ subtotal: 2400, discount: 0, shipping: 595, vat: 499, total: 2995 }); // VAT included
    expect(order.createdAt).toBe('2026-06-15T12:00:00.000Z');
    expect(store.stockOf('die-d100')).toBe(4);
    expect((await agent.get('/api/cart')).body.cart.lines).toEqual([]);
  });

  it('applies discount, free-shipping threshold and express together', async () => {
    const { agent } = makeShop();
    await add(agent, 'hoodie-m', 2); // £128
    await agent.post('/api/cart/discount').send({ code: 'SHENANIGANS10' }).expect(200);
    const std = await agent.post('/api/checkout/quote').send({ shippingMethod: 'standard' }).expect(200);
    expect(std.body.cart.totals).toMatchObject({ discount: 1280, shipping: 0, vat: 1920, total: 11520 });
    const exp = await agent.post('/api/checkout').send(validCheckoutBody({ shippingMethod: 'express' })).expect(201);
    expect(exp.body.order.totals.shipping).toBe(1495);
  });

  it('stores a UK address with the postcode tidied', async () => {
    const { agent } = makeShop();
    await add(agent, 'coin-std');
    const body = validCheckoutBody({ shipping: { ...validCheckoutBody().shipping, county: ' Greater London ', postcode: 'n19gu' } });
    const { order } = (await agent.post('/api/checkout').send(body).expect(201)).body;
    expect(order.shippingAddress).toMatchObject({ city: 'London', county: 'Greater London', postcode: 'N1 9GU' });
  });

  it('never stores or returns the full card number or CVC', async () => {
    const { agent } = makeShop();
    await add(agent, 'coin-std');
    const res = await agent.post('/api/checkout').send(validCheckoutBody()).expect(201);
    const text = JSON.stringify(res.body);
    expect(res.body.order.paymentLast4).toBe('4242');
    expect(text).not.toMatch(/4242 ?4242 ?4242/);
    expect(text).not.toContain('"cvc"');
    const fetched = await agent.get(`/api/orders/${res.body.order.id}`).expect(200);
    expect(JSON.stringify(fetched.body)).not.toMatch(/4242 ?4242 ?4242/);
  });

  it('rejects an empty cart with 409', async () => {
    const { agent } = makeShop();
    const res = await agent.post('/api/checkout').send(validCheckoutBody()).expect(409);
    expect(res.body.error.code).toBe('empty_cart');
  });

  it('returns field-level errors with 422 and keeps the cart and stock intact', async () => {
    const { agent, store } = makeShop();
    await add(agent, 'coin-std', 2);
    const body = validCheckoutBody({ contact: { email: 'nope' }, payment: { cardNumber: '1', expiry: '01/20', cvc: '' } });
    const res = await agent.post('/api/checkout').send(body).expect(422);
    expect(res.body.error.code).toBe('validation_failed');
    expect(Object.keys(res.body.error.details).sort()).toEqual(['contact.email', 'payment.cardNumber', 'payment.cvc', 'payment.expiry']);
    expect(store.stockOf('coin-std')).toBe(60);
    expect((await agent.get('/api/cart')).body.cart.itemCount).toBe(2);
  });

  it('rejects an unknown shipping method', async () => {
    const { agent } = makeShop();
    await add(agent, 'coin-std');
    const res = await agent.post('/api/checkout').send(validCheckoutBody({ shippingMethod: 'pigeon' })).expect(422);
    expect(res.body.error.details.shippingMethod).toBeTruthy();
  });

  it('handles a declined card with 402 without taking stock or clearing the cart', async () => {
    const { agent, store } = makeShop();
    await add(agent, 'coin-std');
    const body = validCheckoutBody({ payment: { cardNumber: DECLINED_CARD, expiry: '12/30', cvc: '123' } });
    const res = await agent.post('/api/checkout').send(body).expect(402);
    expect(res.body.error.code).toBe('card_declined');
    expect(store.stockOf('coin-std')).toBe(60);
    expect((await agent.get('/api/cart')).body.cart.itemCount).toBe(1);
  });

  it('cannot oversell: the last unit goes to whoever checks out first', async () => {
    const { agent, store } = makeShop();
    const { default: request } = await import('supertest');
    const { createApp } = await import('../../src/app.js');
    const rival = request.agent(createApp({ store, staticDir: '.' }));
    await add(agent, 'boots-10', 3);
    await rival.post('/api/cart/items').send({ variantId: 'boots-10', quantity: 3 }).expect(201);
    await agent.post('/api/checkout').send(validCheckoutBody()).expect(201);
    const res = await rival.post('/api/checkout').send(validCheckoutBody()).expect(409);
    expect(res.body.error.code).toBe('insufficient_stock');
    expect(store.stockOf('boots-10')).toBe(0);
  });

  it('a placed order cannot be placed twice (double submit)', async () => {
    const { agent } = makeShop();
    await add(agent, 'coin-std');
    await agent.post('/api/checkout').send(validCheckoutBody()).expect(201);
    await agent.post('/api/checkout').send(validCheckoutBody()).expect(409);
  });

  it('survives a missing body', async () => {
    const { agent } = makeShop();
    await add(agent, 'coin-std');
    await agent.post('/api/checkout').expect(422);
  });
});

describe('GET /api/orders/:id', () => {
  it('returns a placed order', async () => {
    const { agent } = makeShop();
    await add(agent, 'tea-30');
    const placed = (await agent.post('/api/checkout').send(validCheckoutBody()).expect(201)).body.order;
    const res = await agent.get(`/api/orders/${placed.id}`).expect(200);
    expect(res.body.order).toEqual(placed);
  });

  it('404s on an unknown order', async () => {
    const { agent } = makeShop();
    const res = await agent.get('/api/orders/SS-000000').expect(404);
    expect(res.body.error.code).toBe('order_not_found');
  });
});
