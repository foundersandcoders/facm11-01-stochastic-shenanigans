// Shared client state as tiny stores (cart, drawer, toast), so plain modules and
// React components read the same data. Components subscribe with the hooks in
// hooks.js; actions here call the API and surface errors as a toast.
import { api, ApiError } from './api.js';

function createStore(initial) {
  let value = initial;
  const subscribers = new Set();
  return {
    get: () => value,
    set(next) {
      value = next;
      subscribers.forEach((fn) => fn(value));
    },
    subscribe(fn) {
      subscribers.add(fn);
      return () => subscribers.delete(fn);
    },
  };
}

export const cartStore = createStore(null);
export const drawerStore = createStore(false);
export const toastStore = createStore({ message: '', id: 0 });

export const state = {
  get cart() {
    return cartStore.get();
  },
  set: (cart) => cartStore.set(cart),
  async refresh() {
    cartStore.set(await api.cart());
    return cartStore.get();
  },
  subscribe: (fn) => cartStore.subscribe(fn),
};

export function toast(message) {
  toastStore.set({ message, id: toastStore.get().id + 1 });
}

export const openDrawer = () => drawerStore.set(true);
export const closeDrawer = () => drawerStore.set(false);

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
