import { test, expect } from './fixtures.js';

test.describe('browsing', () => {
  test('home page presents the brand and real catalogue content', async ({ page }) => {
    await page.goto('/');
    await expect(page).toHaveTitle(/Home · Stochastic Shenanigans/);
    await expect(page.getByRole('heading', { level: 1 })).toContainText('Buy things.');
    await expect(page.getByTestId('collection-tile')).toHaveCount(4);
    await expect(page.getByTestId('bestsellers').getByTestId('product-card')).toHaveCount(4);
  });

  test('navigates from a collection tile to its products', async ({ page }) => {
    await page.goto('/');
    await page.getByTestId('collection-tile').filter({ hasText: 'Statistical Snacks' }).click();
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Statistical Snacks');
    const cards = page.getByTestId('product-card');
    await expect(cards).toHaveCount(3);
    await expect(page.getByTestId('result-count')).toHaveText('3 specimens');
  });

  test('sorts by price, both directions', async ({ page }) => {
    await page.goto('/#/collections/all');
    await page.getByTestId('sort').selectOption('price-asc');
    await expect(page).toHaveURL(/sort=price-asc/);
    const prices = async () => (await page.locator('.card__price').allTextContents()).map((t) => Number(t.replace(/[$,]/g, '')));
    const asc = await prices();
    expect(asc).toEqual([...asc].sort((a, b) => a - b));
    await page.getByTestId('sort').selectOption('price-desc');
    await expect(page).toHaveURL(/sort=price-desc/);
    const desc = await prices();
    expect(desc).toEqual([...desc].sort((a, b) => b - a));
  });

  test('"in stock only" hides sold-out products', async ({ page }) => {
    await page.goto('/#/collections/all');
    await expect(page.locator('[data-handle="black-swan-plush"]')).toBeVisible();
    await page.getByTestId('instock').check();
    await expect(page.locator('[data-handle="black-swan-plush"]')).toHaveCount(0);
    await expect(page.getByTestId('instock')).toBeChecked(); // state survives the re-render
  });

  test('search finds products and handles no results', async ({ page }) => {
    await page.goto('/');
    await page.getByRole('searchbox', { name: /search/i }).fill('hoodie');
    await page.getByRole('searchbox', { name: /search/i }).press('Enter');
    await expect(page.getByRole('heading', { level: 1 })).toContainText('hoodie');
    await expect(page.getByTestId('product-card')).toHaveCount(1);

    await page.getByRole('searchbox', { name: /search/i }).fill('zzzzzz');
    await page.getByRole('searchbox', { name: /search/i }).press('Enter');
    await expect(page.getByTestId('no-results')).toBeVisible();
  });

  test('search input is treated as text, not markup', async ({ page }) => {
    await page.goto('/#/search?q=%3Cimg%20src%3Dx%20onerror%3Dwindow.__xss%3D1%3E');
    await expect(page.getByTestId('no-results')).toBeVisible();
    expect(await page.evaluate(() => window.__xss)).toBeUndefined();
    await expect(page.getByRole('heading', { level: 1 })).toContainText('<img src=x');
  });

  test('unknown routes and products show a friendly 404', async ({ page }) => {
    await page.goto('/#/nope/nothing');
    await expect(page.getByTestId('not-found')).toBeVisible();
    await page.goto('/#/products/does-not-exist');
    await expect(page.getByTestId('not-found')).toBeVisible();
    await page.goto('/#/collections/ghost');
    await expect(page.getByTestId('not-found')).toBeVisible();
  });
});

test.describe('product page', () => {
  test('shows price, options and spec sheet', async ({ page }) => {
    await page.goto('/#/products/allegedly-fair-die');
    await expect(page.getByTestId('pdp-title')).toHaveText('The Allegedly Fair Die');
    await expect(page.getByTestId('pdp-price')).toHaveText('$12.00');
    await expect(page.getByTestId('variant-radio')).toHaveCount(3);
    await expect(page.getByRole('table')).toContainText('Expected delight');
  });

  test('sold-out variants are disabled but the rest of the product is buyable', async ({ page }) => {
    await page.goto('/#/products/markov-chain-hoodie');
    await expect(page.getByRole('radio', { name: 'XL' })).toBeDisabled();
    await expect(page.getByTestId('add-to-cart')).toBeEnabled();
  });

  test('fully sold-out products cannot be added', async ({ page }) => {
    await page.goto('/#/products/black-swan-plush');
    await expect(page.getByTestId('sold-out-note')).toBeVisible();
    await expect(page.getByTestId('add-to-cart')).toHaveCount(0); // nothing to buy
  });

  test('low stock is flagged', async ({ page }) => {
    await page.goto('/#/products/random-walk-boots');
    await expect(page.getByText(/only \d left/i).first()).toBeVisible();
  });
});
