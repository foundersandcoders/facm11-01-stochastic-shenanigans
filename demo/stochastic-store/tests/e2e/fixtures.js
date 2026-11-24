import { test as base, expect } from '@playwright/test';

export { expect };

export const test = base.extend({
  // Fail any test that throws an uncaught page error or logs an unexpected console error.
  page: async ({ page }, use) => {
    const problems = [];
    page.on('pageerror', (e) => problems.push(`pageerror: ${e.message}`));
    page.on('console', (m) => {
      // Expected: our own API returning 4xx during negative-path tests.
      if (m.type() === 'error' && !/status of 4\d\d/.test(m.text())) problems.push(`console: ${m.text()}`);
    });
    await use(page);
    expect(problems, 'browser errors').toEqual([]);
  },
});

export const CARD = { ok: '4242424242424242', declined: '4000000000000002' };

/** Pick a product option by the start of its label (labels may carry stock notes). */
export async function chooseOption(page, option) {
  await page.locator('.variant label').filter({ hasText: new RegExp(`^${option}`) }).click();
}

/** Add a product to the cart through the UI and leave the drawer open. */
export async function addToCart(page, handle, { option, qty } = {}) {
  await page.goto(`/#/products/${handle}`);
  await page.getByTestId('pdp-title').waitFor();
  if (option) await chooseOption(page, option);
  const qtyInput = page.locator('main').getByTestId('qty-input');
  if (qty) await qtyInput.fill(String(qty));
  await qtyInput.dispatchEvent('change');
  await page.getByTestId('add-to-cart').click();
  await page.locator('#drawer[open]').waitFor();
}

export async function fillCheckout(page, overrides = {}) {
  const v = { email: 'ada@example.com', name: 'Ada Lovelace', address1: '1 Analytical Way', city: 'New York', state: 'NY', zip: '10001', cardNumber: CARD.ok, expiry: '12/30', cvc: '123', ...overrides };
  for (const [id, value] of Object.entries(v)) await page.getByTestId(id).fill(value);
}
