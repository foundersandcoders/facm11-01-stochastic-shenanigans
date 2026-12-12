import { beforeEach, describe, expect, test, vi } from 'vitest';
import { render } from 'vitest-browser-react';
import ProductCard from '../../client/src/components/ProductCard.jsx';
import ProductPage from '../../client/src/pages/ProductPage.jsx';
import { api } from '../../client/src/api.js';
import { drawerStore, state } from '../../client/src/state.js';
import { cart, emptyCart, product } from './fixtures.js';

vi.mock('../../client/src/api.js', async (importOriginal) => {
  const real = await importOriginal();
  return { ...real, api: { addItem: vi.fn(), cart: vi.fn() } };
});

beforeEach(() => {
  vi.mocked(api.addItem).mockReset();
  vi.mocked(api.cart).mockReset();
  state.set(emptyCart());
  drawerStore.set(false);
});

describe('ProductCard', () => {
  test('links to the product and shows its price and badge', async () => {
    const screen = await render(<ProductCard product={product()} index={2} />);
    const card = screen.getByTestId('product-card');
    await expect.element(card).toHaveAttribute('href', '#/products/resin-die');
    await expect.element(card.getByText('£12.00')).toBeVisible();
    await expect.element(screen.getByText('bestseller')).toBeVisible();
    await expect.element(screen.getByText('Fig. 03')).toBeVisible();
  });

  test('a sold-out product says so instead of any other badge', async () => {
    const screen = await render(<ProductCard product={product({ inStock: false, tags: ['new'] })} />);
    await expect.element(screen.getByText('sold out')).toBeVisible();
    expect(screen.container.textContent).not.toContain('new');
  });
});

describe('ProductPage', () => {
  test('preselects the first available option and disables sold-out ones', async () => {
    const screen = await render(<ProductPage data={product()} />);
    await expect.element(screen.getByRole('radio', { name: /^D6/ })).toBeDisabled();
    await expect.element(screen.getByRole('radio', { name: /D20/ })).toBeChecked();
    await expect.element(screen.getByText('· only 3 left')).toBeVisible();
  });

  test('adding the chosen option and quantity opens the drawer', async () => {
    vi.mocked(api.addItem).mockResolvedValue(cart({ itemCount: 2 }));
    const screen = await render(<ProductPage data={product()} />);
    await screen.getByRole('radio', { name: /D100/ }).click();
    await screen.getByTestId('qty-inc').click();
    await screen.getByTestId('add-to-cart').click();
    await vi.waitFor(() => expect(drawerStore.get()).toBe(true));
    expect(api.addItem).toHaveBeenCalledWith('d100', 2);
    expect(state.cart.itemCount).toBe(2);
  });

  test('a failed add explains itself and keeps the drawer shut', async () => {
    vi.mocked(api.addItem).mockRejectedValue(new Error('boom'));
    vi.mocked(api.cart).mockResolvedValue(emptyCart());
    const screen = await render(<ProductPage data={product()} />);
    await screen.getByTestId('add-to-cart').click();
    await expect.element(screen.getByTestId('pdp-error')).toHaveTextContent('Could not add that. It may be out of stock.');
    expect(drawerStore.get()).toBe(false);
  });

  test('a fully sold-out product has nothing to buy', async () => {
    const screen = await render(<ProductPage data={product({ inStock: false })} />);
    await expect.element(screen.getByTestId('sold-out-note')).toBeVisible();
    expect(screen.container.querySelector('[data-testid="add-to-cart"]')).toBeNull();
  });
});
