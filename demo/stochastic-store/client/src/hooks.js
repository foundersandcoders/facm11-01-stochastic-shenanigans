import { useSyncExternalStore } from 'react';
import { cartStore, drawerStore, toastStore } from './state.js';

export const useCart = () => useSyncExternalStore(cartStore.subscribe, cartStore.get);
export const useDrawerOpen = () => useSyncExternalStore(drawerStore.subscribe, drawerStore.get);
export const useToast = () => useSyncExternalStore(toastStore.subscribe, toastStore.get);
