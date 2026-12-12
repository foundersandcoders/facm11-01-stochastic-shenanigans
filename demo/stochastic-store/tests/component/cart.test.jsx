import { beforeEach, describe, expect, test, vi } from 'vitest';
import { render } from 'vitest-browser-react';
import { CartLines, DiscountBox, FreeShippingMeter, TotalsTable } from '../../client/src/components/Cart.jsx';
import QtyStepper from '../../client/src/components/QtyStepper.jsx';
import { api } from '../../client/src/api.js';
import { state } from '../../client/src/state.js';
import { cart, emptyCart, line } from './fixtures.js';

vi.mock('../../client/src/api.js', async (importOriginal) => {
  const real = await importOriginal();
  return {
    ...real,
    api: { setQuantity: vi.fn(), removeItem: vi.fn(), applyDiscount: vi.fn(), removeDiscount: vi.fn(), cart: vi.fn() },
  };
});

beforeEach(() => {
  vi.clearAllMocks();
  state.set(cart());
});

describe('QtyStepper', () => {
  test('buttons step and clamp to min..max', async () => {
    const onChange = vi.fn();
    const screen = await render(<QtyStepper value={1} max={2} label="Die" onChange={onChange} />);
    await screen.getByTestId('qty-dec').click();
    await screen.getByTestId('qty-inc').click();
    await screen.getByTestId('qty-inc').click();
    expect(onChange.mock.calls.map(([n]) => n)).toEqual([1, 2, 2]);
    await expect.element(screen.getByTestId('qty-input')).toHaveValue(2);
  });

  test('typing commits only on change, clamped', async () => {
    const onChange = vi.fn();
    const screen = await render(<QtyStepper value={1} max={3} label="Die" onChange={onChange} />);
    const input = screen.getByTestId('qty-input');
    await input.fill('9');
    expect(onChange).not.toHaveBeenCalled();
    input.element().dispatchEvent(new Event('change', { bubbles: true }));
    await expect.element(input).toHaveValue(3);
    expect(onChange).toHaveBeenCalledWith(3);
  });

  test('labels its buttons for screen readers', async () => {
    const screen = await render(<QtyStepper value={1} label="Resin Die (D20)" onChange={() => {}} />);
    await expect.element(screen.getByRole('button', { name: 'Increase quantity of Resin Die (D20)' })).toBeVisible();
  });
});

describe('CartLines', () => {
  test('an empty cart says so', async () => {
    const screen = await render(<CartLines cart={emptyCart()} />);
    await expect.element(screen.getByTestId('cart-empty')).toBeVisible();
  });

  test('changing a quantity and removing a line call the API', async () => {
    vi.mocked(api.setQuantity).mockResolvedValue(cart({ lines: [line({ quantity: 2, lineTotal: 2400 })] }));
    vi.mocked(api.removeItem).mockResolvedValue(emptyCart());
    const screen = await render(<CartLines cart={cart()} />);
    await screen.getByTestId('qty-inc').click();
    expect(api.setQuantity).toHaveBeenCalledWith('v1', 2);
    await screen.getByRole('button', { name: 'Remove Resin Die (D20)' }).click();
    expect(api.removeItem).toHaveBeenCalledWith('v1');
  });
});

describe('TotalsTable', () => {
  test('shows FREE shipping, the discount and VAT', async () => {
    const c = cart({
      discount: { code: 'SHENANIGANS10', label: '10% off' },
      totals: { subtotal: 8000, discount: 800, shipping: 0, total: 7200, vat: 1200 },
    });
    const screen = await render(<TotalsTable cart={c} />);
    await expect.element(screen.getByTestId('shipping')).toHaveTextContent('FREE');
    await expect.element(screen.getByTestId('discount')).toHaveTextContent('-£8.00');
    await expect.element(screen.getByTestId('vat')).toHaveTextContent('£12.00');
  });

  test('an empty cart has no VAT line and shipping reads £0.00', async () => {
    const screen = await render(<TotalsTable cart={emptyCart()} />);
    await expect.element(screen.getByTestId('shipping')).toHaveTextContent('£0.00');
    expect(screen.container.querySelector('[data-testid="vat"]')).toBeNull();
  });
});

describe('FreeShippingMeter', () => {
  test('counts down to the threshold, after the discount', async () => {
    const c = cart({ totals: { subtotal: 5000, discount: 500, shipping: 595, total: 5095, vat: 849 } });
    const screen = await render(<FreeShippingMeter cart={c} />);
    await expect.element(screen.getByTestId('shipping-meter')).toHaveTextContent("You're £30.00 from free standard shipping.");
    await expect.element(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '60');
  });
});

describe('DiscountBox', () => {
  test('applies a typed code', async () => {
    vi.mocked(api.applyDiscount).mockResolvedValue(cart());
    const screen = await render(<DiscountBox cart={cart()} />);
    await screen.getByLabelText('Discount code').fill('shenanigans10');
    await screen.getByTestId('discount-apply').click();
    expect(api.applyDiscount).toHaveBeenCalledWith('shenanigans10');
  });

  test('a blank code is not sent', async () => {
    const screen = await render(<DiscountBox cart={cart()} />);
    await screen.getByLabelText('Discount code').fill('   ');
    await screen.getByTestId('discount-apply').click();
    expect(api.applyDiscount).not.toHaveBeenCalled();
  });

  test('an applied discount can be removed', async () => {
    vi.mocked(api.removeDiscount).mockResolvedValue(cart());
    const screen = await render(<DiscountBox cart={cart({ discount: { code: 'ROLLTHEDIE', label: 'Rolled 15% off' } })} />);
    await expect.element(screen.getByTestId('discount-applied')).toHaveTextContent('Rolled 15% off (ROLLTHEDIE) Remove');
    await screen.getByTestId('discount-remove').click();
    expect(api.removeDiscount).toHaveBeenCalled();
  });
});
