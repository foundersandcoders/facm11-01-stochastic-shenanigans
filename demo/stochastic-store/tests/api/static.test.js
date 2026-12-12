import { describe, it, expect } from 'vitest';
import request from 'supertest';
import { createApp } from '../../src/app.js';
import { createStore } from '../../src/lib/store.js';
import { makeShop } from '../helpers.js';

describe('static storefront', () => {
  it('serves index.html at / when the client is available', async () => {
    const { agent } = makeShop();
    const res = await agent.get('/').expect(200);
    expect(res.text).not.toContain('not been built');
  });

  it('explains how to reach the storefront when there is no build', async () => {
    const res = await request(createApp({ store: createStore(), staticDir: '/nonexistent-dist' }))
      .get('/')
      .expect(503);
    expect(res.text).toContain('not been built');
    expect(res.text).toContain('http://localhost:5173');
  });
});
