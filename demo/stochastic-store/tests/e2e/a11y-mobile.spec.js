import AxeBuilder from '@axe-core/playwright';
import { test, expect, addToCart } from './fixtures.js';

/** Wait until every finite animation has finished, so contrast is measured on final colours. */
async function settle(page) {
  await page.waitForFunction(() =>
    document.getAnimations().every((a) => a.effect?.getTiming().iterations === Infinity || a.playState === 'finished'));
}

async function expectNoViolations(page) {
  const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze();
  expect(
    violations.map((v) => `${v.id}: ${v.help} (${v.nodes.length}) e.g. ${v.nodes[0]?.target}`),
    'axe violations',
  ).toEqual([]);
}

test.describe('accessibility (axe, WCAG 2.1 AA)', () => {
  test('home', async ({ page }) => {
    await page.goto('/');
    await page.getByTestId('bestsellers').waitFor();
    await settle(page);
    await expectNoViolations(page);
  });

  test('collection', async ({ page }) => {
    await page.goto('/#/collections/all');
    await page.getByTestId('product-grid').waitFor();
    await settle(page);
    await expectNoViolations(page);
  });

  test('product', async ({ page }) => {
    await page.goto('/#/products/everyday-hoodie');
    await page.getByTestId('pdp').waitFor();
    await settle(page);
    await expectNoViolations(page);
  });

  test('cart drawer', async ({ page }) => {
    await addToCart(page, 'brass-coin');
    await settle(page);
    await expectNoViolations(page);
  });

  test('checkout, including its error state', async ({ page }) => {
    await addToCart(page, 'brass-coin');
    await page.getByTestId('drawer-checkout').click();
    await page.getByTestId('checkout').waitFor();
    await settle(page);
    await expectNoViolations(page);
    await page.getByTestId('place-order').click();
    await expect(page.getByTestId('email-error')).not.toBeEmpty();
    await expectNoViolations(page);
  });
});

test.describe('keyboard', () => {
  test('skip link jumps to main content', async ({ page }) => {
    await page.goto('/');
    await page.keyboard.press('Tab');
    await expect(page.getByRole('link', { name: 'Skip to content' })).toBeFocused();
  });

  test('a purchase option can be chosen and added without a mouse', async ({ page }) => {
    await page.goto('/#/products/resin-die');
    await page.getByLabel('D20').focus();
    await page.keyboard.press('Space');
    await expect(page.getByLabel('D20')).toBeChecked();
    await page.getByTestId('add-to-cart').focus();
    await page.keyboard.press('Enter');
    await expect(page.locator('#drawer[open]')).toBeVisible();
    await expect(page.locator('#drawer').getByTestId('cart-line')).toContainText('D20');
  });
});

test.describe('mobile @mobile', () => {
  test('home has no horizontal overflow', async ({ page }) => {
    await page.goto('/');
    await page.getByTestId('bestsellers').waitFor();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBeLessThanOrEqual(1);
  });

  test('a phone can complete a purchase', async ({ page }) => {
    await addToCart(page, 'brass-coin');
    await page.getByTestId('drawer-checkout').click();
    const f = { email: 'm@example.com', name: 'Mo Bile', address1: '5 Pocket St', city: 'Manchester', postcode: 'M1 1AE', cardNumber: '4242424242424242', expiry: '12/30', cvc: '123' };
    for (const [id, v] of Object.entries(f)) await page.getByTestId(id).fill(v);
    await page.getByTestId('place-order').click();
    await expect(page.getByTestId('confirmation')).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBeLessThanOrEqual(1);
  });
});
