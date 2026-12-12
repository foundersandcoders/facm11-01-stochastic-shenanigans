import { beforeEach, describe, expect, test, vi } from 'vitest';
import { render } from 'vitest-browser-react';
import Checkout, { load } from '../../client/src/pages/Checkout.jsx';
import CollectionPage from '../../client/src/pages/CollectionPage.jsx';
import { api, ApiError } from '../../client/src/api.js';
import { state } from '../../client/src/state.js';
import { cart, emptyCart, product } from './fixtures.js';

vi.mock('../../client/src/api.js', async (importOriginal) => {
  const real = await importOriginal();
  return { ...real, api: { shippingMethods: vi.fn(), quote: vi.fn(), checkout: vi.fn(), cart: vi.fn() } };
});

const METHODS = [{ id: 'standard', label: 'Standard' }, { id: 'express', label: 'Express' }];

beforeEach(() => {
  vi.clearAllMocks();
  state.set(cart());
  location.hash = '';
});

describe('Checkout', () => {
  test('an empty cart has nothing to check out', async () => {
    state.set(emptyCart());
    const data = await load();
    const screen = await render(<Checkout data={data} />);
    await expect.element(screen.getByTestId('checkout-empty')).toBeVisible();
    expect(api.shippingMethods).not.toHaveBeenCalled();
  });

  test('each delivery option shows its price for this cart', async () => {
    vi.mocked(api.shippingMethods).mockResolvedValue(METHODS);
    vi.mocked(api.quote).mockResolvedValue(cart());
    const screen = await render(<Checkout data={await load()} />);
    await expect.element(screen.getByTestId('ship-standard-price')).toHaveTextContent('£5.95');
    await expect.element(screen.getByTestId('ship-express-price')).toHaveTextContent('£14.95');
    await expect.element(screen.getByTestId('checkout-summary').getByTestId('total')).toHaveTextContent('£17.95');
  });

  test('choosing a delivery option reprices the summary', async () => {
    vi.mocked(api.shippingMethods).mockResolvedValue(METHODS);
    vi.mocked(api.quote).mockResolvedValueOnce(cart());
    vi.mocked(api.quote).mockResolvedValueOnce(cart({ totals: { subtotal: 1200, discount: 0, shipping: 1495, total: 2695, vat: 449 } }));
    const screen = await render(<Checkout data={await load()} />);
    await screen.getByTestId('ship-express').click();
    await expect.element(screen.getByTestId('checkout-summary').getByTestId('total')).toHaveTextContent('£26.95');
    expect(api.quote).toHaveBeenLastCalledWith('express');
  });

  test('validation errors mark each field and focus the first', async () => {
    vi.mocked(api.shippingMethods).mockResolvedValue(METHODS);
    vi.mocked(api.quote).mockResolvedValue(cart());
    vi.mocked(api.checkout).mockRejectedValue(new ApiError(422, 'validation_failed', 'Please fix the highlighted fields.', {
      'contact.email': 'Enter an email', 'payment.cvc': 'Enter the CVC',
    }));
    const screen = await render(<Checkout data={await load()} />);
    await screen.getByTestId('place-order').click();
    await expect.element(screen.getByTestId('form-error')).toHaveTextContent('Please fix the highlighted fields.');
    await expect.element(screen.getByTestId('email')).toHaveAttribute('aria-invalid', 'true');
    await expect.element(screen.getByTestId('cvc-error')).toHaveTextContent('Enter the CVC');
    await expect.element(screen.getByTestId('email')).toHaveFocus();
    await expect.element(screen.getByTestId('place-order')).toBeEnabled();
  });

  test('a successful order refreshes the cart and goes to the confirmation', async () => {
    vi.mocked(api.shippingMethods).mockResolvedValue(METHODS);
    vi.mocked(api.quote).mockResolvedValue(cart());
    vi.mocked(api.checkout).mockResolvedValue({ id: 'SS-ABC123' });
    vi.mocked(api.cart).mockResolvedValue(emptyCart());
    const screen = await render(<Checkout data={await load()} />);
    await screen.getByTestId('email').fill('ada@example.com');
    await screen.getByTestId('place-order').click();
    await vi.waitFor(() => expect(location.hash).toBe('#/orders/SS-ABC123'));
    expect(api.checkout.mock.calls[0][0]).toMatchObject({ contact: { email: 'ada@example.com' }, shippingMethod: 'standard' });
    expect(state.cart.itemCount).toBe(0);
  });
});

describe('CollectionPage', () => {
  const data = { isSearch: false, handle: 'all', sort: 'featured', inStock: false, q: '', meta: undefined, products: [product()] };

  test('sorting and the stock filter change the route', async () => {
    const screen = await render(<CollectionPage data={data} />);
    await expect.element(screen.getByTestId('result-count')).toHaveTextContent('1 specimen');
    await screen.getByTestId('sort').selectOptions('price-asc');
    expect(location.hash).toBe('#/collections/all?sort=price-asc');
    await screen.getByTestId('instock').click();
    expect(location.hash).toBe('#/collections/all?inStock=true');
  });

  test('a search with no results says so, and its title is text, not markup', async () => {
    const screen = await render(<CollectionPage data={{ ...data, isSearch: true, handle: 'search', q: '<b>x</b>', products: [] }} />);
    await expect.element(screen.getByTestId('no-results')).toBeVisible();
    await expect.element(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Results for “<b>x</b>”');
  });
});
