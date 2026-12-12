// Shared test data for component tests. Shapes match the API's JSON.
export const line = (over = {}) => ({
  variantId: 'v1', handle: 'resin-die', title: 'Resin Die', variantLabel: 'D20', glyph: 'die', hue: 18,
  quantity: 1, maxQty: 5, unitPrice: 1200, lineTotal: 1200, ...over,
});

export const cart = (over = {}) => ({
  itemCount: 1,
  lines: [line()],
  discount: null,
  totals: { subtotal: 1200, discount: 0, shipping: 595, total: 1795, vat: 299 },
  ...over,
});

export const emptyCart = () => cart({ itemCount: 0, lines: [], totals: { subtotal: 0, discount: 0, shipping: 0, total: 0, vat: 0 } });

export const product = (over = {}) => ({
  handle: 'resin-die', title: 'Resin Die', tagline: 'Rolls true, mostly.', description: 'A die.', price: 1200,
  glyph: 'die', hue: 18, collection: 'dice-and-chance', tags: ['bestseller'], inStock: true,
  variants: [
    { id: 'd6', label: 'D6', available: 0 },
    { id: 'd20', label: 'D20', available: 3 },
    { id: 'd100', label: 'D100', available: 10 },
  ],
  ...over,
});
