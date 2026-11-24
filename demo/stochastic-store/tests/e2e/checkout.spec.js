import { test, expect, addToCart, chooseOption, fillCheckout, CARD } from './fixtures.js';

async function toCheckout(page, handle = 'two-headed-coin', opts) {
  await addToCart(page, handle, opts);
  await page.getByTestId('drawer-checkout').click();
  await expect(page.getByTestId('checkout')).toBeVisible();
}

test.describe('checkout', () => {
  test('guest happy path: browse, add, pay, confirmation', async ({ page }) => {
    await page.goto('/');
    await page.getByTestId('shop-all').click();
    await page.locator('[data-handle="bayesian-prior-candle"]').click();
    await chooseOption(page, 'Strong prior');
    await page.getByTestId('add-to-cart').click();
    await page.getByTestId('drawer-checkout').click();

    await fillCheckout(page);
    await expect(page.getByTestId('checkout-summary').getByTestId('tax')).toHaveText('$1.95'); // $22 * 8.875%
    await page.getByTestId('place-order').click();

    await expect(page.getByTestId('confirmation')).toBeVisible();
    await expect(page.getByTestId('order-id')).toHaveText(/^SS-[0-9A-F]{6}$/);
    await expect(page.getByTestId('order-line')).toContainText('Bayesian Prior Candle');
    await expect(page.getByTestId('order-total')).toHaveText('$29.90'); // 22.00 + 5.95 + 1.95
    await expect(page.getByText('card ending 4242')).toBeVisible();
    await expect(page.getByTestId('cart-count')).toHaveText('0');
  });

  test('summary reprices for shipping method and destination state', async ({ page }) => {
    await toCheckout(page, 'central-limit-tea'); // $14
    const summary = page.getByTestId('checkout-summary');
    await page.getByTestId('state').fill('OR');
    await expect(summary.getByTestId('tax')).toHaveText('$0.00');
    await page.getByTestId('ship-express').check();
    await expect(summary.getByTestId('shipping')).toHaveText('$14.95');
    await expect(summary.getByTestId('total')).toHaveText('$28.95');
    await page.getByTestId('state').fill('CA');
    await expect(summary.getByTestId('tax')).toHaveText('$1.02');
  });

  test('submitting an empty form shows every field error, focuses the first, and keeps the cart', async ({ page }) => {
    await toCheckout(page);
    await page.getByTestId('place-order').click();
    await expect(page.getByTestId('form-error')).toHaveText(/fix the highlighted fields/i);
    for (const id of ['email', 'name', 'address1', 'city', 'state', 'zip', 'cardNumber', 'expiry', 'cvc']) {
      await expect(page.getByTestId(`${id}-error`)).not.toBeEmpty();
      await expect(page.getByTestId(id)).toHaveAttribute('aria-invalid', 'true');
    }
    await expect(page.getByTestId('email')).toBeFocused();
    await expect(page.getByTestId('cart-count')).toHaveText('1');
  });

  test('errors clear once the form is corrected', async ({ page }) => {
    await toCheckout(page);
    await page.getByTestId('place-order').click();
    await expect(page.getByTestId('email-error')).not.toBeEmpty();
    await fillCheckout(page);
    await page.getByTestId('place-order').click();
    await expect(page.getByTestId('confirmation')).toBeVisible();
  });

  test('invalid card number is rejected inline', async ({ page }) => {
    await toCheckout(page);
    await fillCheckout(page, { cardNumber: '4242424242424241' });
    await page.getByTestId('place-order').click();
    await expect(page.getByTestId('cardNumber-error')).toHaveText(/valid card number/i);
    await expect(page.getByTestId('email-error')).toBeEmpty();
  });

  test('declined card shows an error, keeps the cart, and allows retry with another card', async ({ page }) => {
    await toCheckout(page);
    await fillCheckout(page, { cardNumber: CARD.declined });
    await page.getByTestId('place-order').click();
    await expect(page.getByTestId('form-error')).toHaveText(/declined/i);
    await expect(page.getByTestId('place-order')).toBeEnabled();
    await expect(page.getByTestId('cart-count')).toHaveText('1');
    await page.getByTestId('cardNumber').fill(CARD.ok);
    await page.getByTestId('place-order').click();
    await expect(page.getByTestId('confirmation')).toBeVisible();
  });

  test('a discount carries through to the confirmation', async ({ page }) => {
    await addToCart(page, 'markov-chain-hoodie', { option: 'M' }); // $64
    const drawer = page.locator('#drawer');
    await drawer.getByTestId('discount-input').fill('SHENANIGANS10');
    await drawer.getByTestId('discount-apply').click();
    await drawer.getByTestId('drawer-checkout').click();
    await fillCheckout(page, { state: 'OR' }); // no tax
    await page.getByTestId('place-order').click();
    await expect(page.getByTestId('order-total')).toHaveText('$63.55'); // 64 - 6.40 + 5.95
    await expect(page.getByTestId('confirmation').getByText('Discount (SHENANIGANS10)')).toBeVisible();
  });

  test('empty cart cannot be checked out', async ({ page }) => {
    await page.goto('/#/checkout');
    await expect(page.getByTestId('checkout-empty')).toBeVisible();
  });

  test('order confirmation for an unknown id is a 404 page', async ({ page }) => {
    await page.goto('/#/orders/SS-NOPE00');
    await expect(page.getByTestId('not-found')).toBeVisible();
  });

  test('stock is really consumed: the last units sell out on the product page', async ({ page }) => {
    await toCheckout(page, 'allegedly-fair-die', { option: 'D100', qty: 6 }); // all 6 in stock
    await fillCheckout(page);
    await page.getByTestId('place-order').click();
    await expect(page.getByTestId('confirmation')).toBeVisible();
    await page.goto('/#/products/allegedly-fair-die');
    await expect(page.getByRole('radio', { name: /D100/ })).toBeDisabled();
  });
});
