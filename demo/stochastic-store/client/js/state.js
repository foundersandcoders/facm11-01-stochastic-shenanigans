import { api, ApiError } from './api.js';
import { toast } from './ui.js';

let cart = null;
const subscribers = new Set();

export const state = {
  get cart() {
    return cart;
  },
  set(next) {
    cart = next;
    subscribers.forEach((fn) => fn(cart));
  },
  async refresh() {
    state.set(await api.cart());
    return cart;
  },
  subscribe(fn) {
    subscribers.add(fn);
    return () => subscribers.delete(fn);
  },
};

/** Run a cart mutation; surface API errors as a toast and resync with the server. */
export async function mutateCart(action) {
  try {
    state.set(await action());
    return true;
  } catch (err) {
    toast(err instanceof ApiError ? err.message : 'Something went sideways.');
    await state.refresh().catch(() => {});
    return false;
  }
}

export const cartActions = {
  add: (variantId, quantity) => mutateCart(() => api.addItem(variantId, quantity)),
  setQty: (variantId, quantity) => mutateCart(() => api.setQuantity(variantId, quantity)),
  remove: (variantId) => mutateCart(() => api.removeItem(variantId)),
  discount: (code) => mutateCart(() => api.applyDiscount(code)),
  clearDiscount: () => mutateCart(() => api.removeDiscount()),
};
