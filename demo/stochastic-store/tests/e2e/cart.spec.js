import { test, expect, addToCart } from './fixtures.js';

test.describe('cart', () => {
  test('adding an item opens the ledger drawer and updates the badge', async ({ page }) => {
    await addToCart(page, 'two-headed-coin');
    const drawer = page.locator('#drawer');
    await expect(drawer.getByTestId('cart-line')).toHaveCount(1);
    await expect(drawer.getByTestId('total')).toHaveText('$13.95'); // 8.00 + 5.95 shipping
    await expect(page.getByTestId('cart-count')).toHaveText('1');
    await expect(page.getByTestId('cart-count')).toHaveAttribute('aria-label', '1 item');
  });

  test('drawer closes with Escape and the close button', async ({ page }) => {
    await addToCart(page, 'two-headed-coin');
    await page.keyboard.press('Escape');
    await expect(page.locator('#drawer')).not.toHaveAttribute('open', '');
    await page.getByTestId('cart-count').click();
    await expect(page.locator('#drawer[open]')).toBeVisible();
    await page.getByTestId('drawer-close').click();
    await expect(page.locator('#drawer')).not.toHaveAttribute('open', '');
  });

  test('quantity stepper updates line total and cart badge', async ({ page }) => {
    await addToCart(page, 'allegedly-fair-die');
    await page.goto('/#/cart');
    const line = page.locator('main').getByTestId('cart-line');
    await line.getByTestId('qty-inc').click();
    await expect(line.getByTestId('line-total')).toHaveText('$24.00');
    await expect(page.getByTestId('cart-count')).toHaveText('2');
    await line.getByTestId('qty-dec').click();
    await expect(line.getByTestId('line-total')).toHaveText('$12.00');
  });

  test('quantity cannot go below 1; removing is explicit', async ({ page }) => {
    await addToCart(page, 'allegedly-fair-die');
    await page.goto('/#/cart');
    const main = page.locator('main');
    await main.getByTestId('qty-dec').click();
    await expect(main.getByTestId('qty-input')).toHaveValue('1');
    await main.getByTestId('remove-line').click();
    await expect(main.getByTestId('cart-empty')).toBeVisible();
    await expect(page.getByTestId('cart-count')).toHaveText('0');
  });

  test('stock limits surface a message and keep the cart consistent', async ({ page }) => {
    await addToCart(page, 'random-walk-boots', { option: 'UK 10' }); // 3 in stock
    await page.goto('/#/cart');
    const qty = page.locator('main').getByTestId('qty-input');
    await expect(qty).toHaveAttribute('max', '3');
    await qty.fill('9');
    await qty.dispatchEvent('change');
    await expect(qty).toHaveValue('3'); // clamped to what is available
    await expect(page.locator('main').getByTestId('line-total')).toHaveText('$360.00');
  });

  test('cart persists across reloads', async ({ page }) => {
    await addToCart(page, 'two-headed-coin');
    await page.reload();
    await expect(page.getByTestId('cart-count')).toHaveText('1');
  });

  test('a fresh browser context starts with an empty cart', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByTestId('cart-count')).toHaveText('0');
  });

  test('free shipping meter tracks the threshold', async ({ page }) => {
    await addToCart(page, 'two-headed-coin');
    await expect(page.getByTestId('shipping-meter')).toContainText('$67.00 from free standard shipping');
    await page.keyboard.press('Escape');
    await addToCart(page, 'markov-chain-hoodie', { option: 'M' }); // +64 => 72
    await page.keyboard.press('Escape');
    await addToCart(page, 'two-headed-coin');
    await expect(page.getByTestId('shipping-meter')).toContainText('Free standard shipping unlocked');
    await expect(page.locator('#drawer').getByTestId('shipping')).toHaveText('FREE');
  });
});

test.describe('discounts', () => {
  test('a valid code applies, shows in totals, and can be removed', async ({ page }) => {
    await addToCart(page, 'central-limit-tea', { qty: 2 }); // $28
    const drawer = page.locator('#drawer');
    await drawer.getByTestId('discount-input').fill('shenanigans10');
    await drawer.getByTestId('discount-apply').click();
    await expect(drawer.getByTestId('discount-applied')).toContainText('SHENANIGANS10');
    await expect(drawer.getByTestId('discount')).toHaveText('-$2.80');
    await drawer.getByTestId('discount-remove').click();
    await expect(drawer.getByTestId('discount')).toHaveCount(0);
  });

  test('an invalid code explains itself and changes nothing', async ({ page }) => {
    await addToCart(page, 'central-limit-tea');
    const drawer = page.locator('#drawer');
    await drawer.getByTestId('discount-input').fill('NOPE');
    await drawer.getByTestId('discount-apply').click();
    await expect(page.getByRole('status')).toContainText('not a valid code');
    await expect(drawer.getByTestId('discount')).toHaveCount(0);
  });

  test('rolling the die applies a 5-25% discount', async ({ page }) => {
    await addToCart(page, 'markov-chain-hoodie', { option: 'M' }); // $64
    await page.locator('#drawer').getByTestId('roll-die').click();
    const applied = page.locator('#drawer').getByTestId('discount-applied');
    await expect(applied).toContainText('ROLLTHEDIE');
    const pct = Number((await applied.textContent()).match(/Rolled (\d+)%/)[1]);
    expect(pct).toBeGreaterThanOrEqual(5);
    expect(pct).toBeLessThanOrEqual(25);
    const off = Number((await page.locator('#drawer').getByTestId('discount').textContent()).replace(/[-$]/g, '')) * 100;
    expect(off).toBe(Math.round((6400 * pct) / 100));
  });
});
