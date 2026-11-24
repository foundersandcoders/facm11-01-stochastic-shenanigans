import { randomBytes } from 'node:crypto';
import { createRequire } from 'node:module';
import { createRng } from './rng.js';
import { resolveDiscount, discountStillValid } from './discounts.js';
import { computeTotals, SHIPPING_METHODS } from './pricing.js';
import { validateCheckout } from './validation.js';

const require = createRequire(import.meta.url);
const SEED_DATA = require('../data/products.json');

export const MAX_LINE_QTY = 10;
export const DECLINED_CARD = '4000000000000002';

export class ShopError extends Error {
  constructor(status, code, message, details) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const slug = () => randomBytes(4).toString('hex');

/**
 * All mutable shop state lives in one store instance, built from injected
 * dependencies (rng, clock, seed data) so tests get isolated, deterministic shops.
 */
export function createStore({ rng = createRng(), now = () => new Date(), data = SEED_DATA } = {}) {
  const products = structuredClone(data.products);
  const collections = structuredClone(data.collections);
  const stock = new Map();
  const variantIndex = new Map();
  for (const p of products) {
    for (const v of p.variants) {
      stock.set(v.id, v.stock);
      variantIndex.set(v.id, { product: p, variant: v });
    }
  }
  const carts = new Map();
  const orders = new Map();

  const available = (variantId) => stock.get(variantId) ?? 0;

  function productView(p) {
    const variants = p.variants.map((v) => ({ id: v.id, label: v.label, available: available(v.id) }));
    return {
      handle: p.handle,
      title: p.title,
      tagline: p.tagline,
      description: p.description,
      collection: p.collection,
      glyph: p.glyph,
      hue: p.hue,
      price: p.price,
      tags: p.tags,
      variants,
      inStock: variants.some((v) => v.available > 0),
    };
  }

  function listProducts({ collection, q, sort, inStock } = {}) {
    let list = products.map(productView);
    if (collection) list = list.filter((p) => p.collection === collection);
    if (q) {
      const needle = String(q).trim().toLowerCase();
      if (needle) {
        list = list.filter((p) =>
          [p.title, p.tagline, p.description, ...p.tags].join(' ').toLowerCase().includes(needle),
        );
      }
    }
    if (inStock) list = list.filter((p) => p.inStock);
    const sorters = {
      'price-asc': (a, b) => a.price - b.price,
      'price-desc': (a, b) => b.price - a.price,
      'title-asc': (a, b) => a.title.localeCompare(b.title),
    };
    if (sort !== undefined && sort !== '' && sort !== 'featured') {
      if (!sorters[sort]) throw new ShopError(400, 'bad_sort', `Unknown sort "${sort}".`);
      list = [...list].sort(sorters[sort]);
    }
    return list;
  }

  function getProduct(handle) {
    const p = products.find((x) => x.handle === handle);
    if (!p) throw new ShopError(404, 'not_found', 'Product not found.');
    return productView(p);
  }

  // ---- carts -------------------------------------------------------------
  function createCart() {
    const id = `cart_${slug()}${slug()}`;
    carts.set(id, { id, items: new Map(), discount: null });
    return id;
  }

  const requireCart = (id) => {
    const cart = carts.get(id);
    if (!cart) throw new ShopError(404, 'cart_not_found', 'Cart not found.');
    return cart;
  };

  function linesOf(cart) {
    return [...cart.items].map(([variantId, quantity]) => {
      const { product, variant } = variantIndex.get(variantId);
      return {
        variantId,
        handle: product.handle,
        title: product.title,
        variantLabel: variant.label,
        glyph: product.glyph,
        hue: product.hue,
        unitPrice: product.price,
        quantity,
        lineTotal: product.price * quantity,
        maxQty: Math.min(MAX_LINE_QTY, available(variantId)),
      };
    });
  }

  function cartView(cart, { method = 'standard', state = null } = {}) {
    const lines = linesOf(cart);
    return {
      id: cart.id,
      lines,
      itemCount: lines.reduce((n, l) => n + l.quantity, 0),
      discount: cart.discount,
      totals: computeTotals({ lines, discount: cart.discount, method, state }),
    };
  }

  function getCart(id) {
    return cartView(requireCart(id));
  }

  function assertQty(quantity) {
    if (!Number.isInteger(quantity) || quantity < 1) {
      throw new ShopError(400, 'bad_quantity', 'Quantity must be a whole number of at least 1.');
    }
  }

  function guardQty(variantId, wanted, product) {
    if (wanted > MAX_LINE_QTY) {
      throw new ShopError(409, 'max_quantity', `You can buy at most ${MAX_LINE_QTY} of one item.`);
    }
    if (wanted > available(variantId)) {
      const left = available(variantId);
      throw new ShopError(
        409,
        'insufficient_stock',
        left === 0 ? `${product.title} is sold out.` : `Only ${left} of ${product.title} left.`,
      );
    }
  }

  function revalidateDiscount(cart) {
    const subtotal = linesOf(cart).reduce((s, l) => s + l.lineTotal, 0);
    if (!discountStillValid(cart.discount, subtotal)) cart.discount = null;
  }

  function addItem(cartId, variantId, quantity = 1) {
    const cart = requireCart(cartId);
    const entry = variantIndex.get(variantId);
    if (!entry) throw new ShopError(404, 'variant_not_found', 'That product option does not exist.');
    assertQty(quantity);
    const wanted = (cart.items.get(variantId) ?? 0) + quantity;
    guardQty(variantId, wanted, entry.product);
    cart.items.set(variantId, wanted);
    return cartView(cart);
  }

  function setQuantity(cartId, variantId, quantity) {
    const cart = requireCart(cartId);
    if (!cart.items.has(variantId)) throw new ShopError(404, 'not_in_cart', 'Item is not in your cart.');
    assertQty(quantity);
    guardQty(variantId, quantity, variantIndex.get(variantId).product);
    cart.items.set(variantId, quantity);
    revalidateDiscount(cart);
    return cartView(cart);
  }

  function removeItem(cartId, variantId) {
    const cart = requireCart(cartId);
    if (!cart.items.delete(variantId)) throw new ShopError(404, 'not_in_cart', 'Item is not in your cart.');
    revalidateDiscount(cart);
    return cartView(cart);
  }

  function applyDiscount(cartId, code) {
    const cart = requireCart(cartId);
    const subtotal = linesOf(cart).reduce((s, l) => s + l.lineTotal, 0);
    const res = resolveDiscount(code, subtotal, rng);
    if (!res.ok) throw new ShopError(422, 'bad_discount', res.error);
    cart.discount = res.discount;
    return cartView(cart);
  }

  function removeDiscount(cartId) {
    const cart = requireCart(cartId);
    cart.discount = null;
    return cartView(cart);
  }

  function quote(cartId, { method = 'standard', state = null } = {}) {
    if (!SHIPPING_METHODS[method]) throw new ShopError(400, 'bad_shipping', `Unknown shipping method "${method}".`);
    return cartView(requireCart(cartId), { method, state });
  }

  // ---- checkout ----------------------------------------------------------
  function checkout(cartId, body) {
    const cart = requireCart(cartId);
    if (cart.items.size === 0) throw new ShopError(409, 'empty_cart', 'Your cart is empty.');

    const errors = validateCheckout(body, now());
    const method = body?.shippingMethod ?? 'standard';
    if (!SHIPPING_METHODS[method]) errors.shippingMethod = 'Choose a shipping method.';
    if (Object.keys(errors).length) {
      throw new ShopError(422, 'validation_failed', 'Please fix the highlighted fields.', errors);
    }

    // Stock may have moved since items were added.
    for (const [variantId, qty] of cart.items) {
      guardQty(variantId, qty, variantIndex.get(variantId).product);
    }

    const card = body.payment.cardNumber.replace(/[\s-]/g, '');
    if (card === DECLINED_CARD) {
      throw new ShopError(402, 'card_declined', 'Your card was declined. Try a different card.');
    }

    const view = cartView(cart, { method, state: body.shipping.state });
    for (const [variantId, qty] of cart.items) stock.set(variantId, available(variantId) - qty);

    const order = {
      id: `SS-${randomBytes(3).toString('hex').toUpperCase()}`,
      createdAt: now().toISOString(),
      email: body.contact.email.trim(),
      shippingAddress: {
        name: body.shipping.name.trim(),
        address1: body.shipping.address1.trim(),
        address2: (body.shipping.address2 ?? '').trim(),
        city: body.shipping.city.trim(),
        state: body.shipping.state.trim().toUpperCase(),
        zip: body.shipping.zip.trim(),
      },
      shippingMethod: method,
      lines: view.lines,
      discount: view.discount,
      totals: view.totals,
      paymentLast4: card.slice(-4), // never persist the full PAN or CVC
    };
    orders.set(order.id, order);
    carts.delete(cartId);
    return order;
  }

  function getOrder(id) {
    const order = orders.get(id);
    if (!order) throw new ShopError(404, 'order_not_found', 'Order not found.');
    return order;
  }

  return {
    collections: () => collections,
    listProducts,
    getProduct,
    createCart,
    hasCart: (id) => carts.has(id),
    getCart,
    addItem,
    setQuantity,
    removeItem,
    applyDiscount,
    removeDiscount,
    quote,
    checkout,
    getOrder,
    stockOf: available,
  };
}
