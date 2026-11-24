export class ApiError extends Error {
  constructor(status, code, message, details) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function request(method, url, body) {
  let res;
  try {
    res = await fetch(url, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, 'network', 'Could not reach the shop. Check your connection.');
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const e = data.error ?? {};
    throw new ApiError(res.status, e.code ?? 'unknown', e.message ?? 'Something went sideways.', e.details);
  }
  return data;
}

export const api = {
  collections: () => request('GET', '/api/collections').then((d) => d.collections),
  products: (params = {}) => {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v !== undefined && v !== false));
    return request('GET', `/api/products?${qs}`).then((d) => d.products);
  },
  product: (handle) => request('GET', `/api/products/${encodeURIComponent(handle)}`).then((d) => d.product),
  cart: () => request('GET', '/api/cart').then((d) => d.cart),
  addItem: (variantId, quantity) => request('POST', '/api/cart/items', { variantId, quantity }).then((d) => d.cart),
  setQuantity: (variantId, quantity) =>
    request('PATCH', `/api/cart/items/${encodeURIComponent(variantId)}`, { quantity }).then((d) => d.cart),
  removeItem: (variantId) => request('DELETE', `/api/cart/items/${encodeURIComponent(variantId)}`).then((d) => d.cart),
  applyDiscount: (code) => request('POST', '/api/cart/discount', { code }).then((d) => d.cart),
  removeDiscount: () => request('DELETE', '/api/cart/discount').then((d) => d.cart),
  shippingMethods: () => request('GET', '/api/shipping-methods').then((d) => d.methods),
  quote: (shippingMethod, state) => request('POST', '/api/checkout/quote', { shippingMethod, state }).then((d) => d.cart),
  checkout: (payload) => request('POST', '/api/checkout', payload).then((d) => d.order),
  order: (id) => request('GET', `/api/orders/${encodeURIComponent(id)}`).then((d) => d.order),
};
