import { beforeEach, describe, expect, test, vi } from 'vitest';
import { render } from 'vitest-browser-react';
import CartDrawer from '../../client/src/components/CartDrawer.jsx';
import Header from '../../client/src/components/Header.jsx';
import Toast from '../../client/src/components/Toast.jsx';
import { closeDrawer, drawerStore, openDrawer, state, toast } from '../../client/src/state.js';
import { cart, emptyCart } from './fixtures.js';

vi.mock('../../client/src/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: {} }));

beforeEach(() => {
  state.set(cart({ itemCount: 3 }));
  closeDrawer();
  location.hash = '';
});

describe('Header', () => {
  test('the badge counts items for sighted and screen-reader users', async () => {
    const screen = await render(<Header />);
    await expect.element(screen.getByTestId('cart-count')).toHaveTextContent('3');
    await expect.element(screen.getByTestId('cart-count')).toHaveAttribute('aria-label', '3 items');
  });

  test('marks the active collection', async () => {
    const screen = await render(<Header activeCollection="snacks" />);
    await expect.element(screen.getByRole('link', { name: 'Snacks' })).toHaveClass('active');
  });

  test('search goes to the search route, and a blank search does nothing', async () => {
    const screen = await render(<Header />);
    const box = screen.getByRole('searchbox', { name: /search/i });
    await box.fill('   ');
    await box.element().form.requestSubmit();
    expect(location.hash).toBe('');
    await box.fill('tea & cake');
    await box.element().form.requestSubmit();
    expect(location.hash).toBe('#/search?q=tea%20%26%20cake');
  });

  test('the ledger button opens the drawer', async () => {
    const screen = await render(<Header />);
    await screen.getByRole('button', { name: /ledger/i }).click();
    expect(drawerStore.get()).toBe(true);
  });
});

describe('CartDrawer', () => {
  test('opens as a modal dialog and closes with its button', async () => {
    const screen = await render(<CartDrawer />);
    const dialog = screen.container.querySelector('#drawer');
    expect(dialog.open).toBe(false);
    openDrawer();
    await vi.waitFor(() => expect(dialog.open).toBe(true));
    await expect.element(screen.getByTestId('cart-line')).toBeVisible();
    await screen.getByTestId('drawer-close').click();
    await vi.waitFor(() => expect(dialog.open).toBe(false));
  });

  test('a route change closes it', async () => {
    const screen = await render(<CartDrawer />);
    const dialog = screen.container.querySelector('#drawer');
    openDrawer();
    await vi.waitFor(() => expect(dialog.open).toBe(true));
    location.hash = '#/cart';
    await vi.waitFor(() => expect(dialog.open).toBe(false));
  });

  test('an empty cart has no checkout button', async () => {
    state.set(emptyCart());
    const screen = await render(<CartDrawer />);
    openDrawer();
    await expect.element(screen.getByTestId('cart-empty')).toBeVisible();
    expect(screen.container.querySelector('[data-testid="drawer-checkout"]')).toBeNull();
  });
});

describe('Toast', () => {
  test('shows the latest message in a live region', async () => {
    const screen = await render(<Toast />);
    toast('Not a valid code');
    await expect.element(screen.getByRole('status')).toHaveTextContent('Not a valid code');
    await expect.element(screen.getByRole('status')).toHaveClass('toast--show');
  });
});
