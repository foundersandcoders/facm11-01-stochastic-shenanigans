import { useCallback, useEffect, useRef, useState } from 'react';
import { api, ApiError } from '../api.js';
import Art from '../components/Art.jsx';
import { TotalsTable } from '../components/Cart.jsx';
import { money } from '../money.js';
import { state } from '../state.js';
import { shippingCost } from '../../../src/lib/pricing.js';

export async function load() {
  const cart = state.cart;
  if (!cart.lines.length) return { empty: true };
  const methods = await api.shippingMethods();
  let quote = cart;
  try {
    quote = await api.quote(methods[0]?.id ?? 'standard');
  } catch { /* keep the last known cart */ }
  return { empty: false, methods, quote };
}

const FIELD_FOR = {
  'contact.email': 'email', 'shipping.name': 'name', 'shipping.address1': 'address1', 'shipping.city': 'city',
  'shipping.postcode': 'postcode', 'payment.cardNumber': 'cardNumber', 'payment.expiry': 'expiry', 'payment.cvc': 'cvc',
};

function Field({ id, label, error, type = 'text', ...input }) {
  const errId = `${id}-err`;
  return (
    <div className={`field${error ? ' field--bad' : ''}`} data-field={id}>
      <label htmlFor={id}>{label}</label>
      <input id={id} name={id} type={type} aria-describedby={errId} aria-invalid={error ? 'true' : undefined} data-testid={id} {...input} />
      <p className="field__error" id={errId} data-testid={`${id}-error`}>{error}</p>
    </div>
  );
}

function EmptyCheckout() {
  return (
    <div className="page" data-testid="checkout-empty">
      <header className="page-head"><h1 tabIndex={-1}>Nothing to check out</h1></header>
      <p className="muted">Your ledger is empty.</p>
      <a className="btn" href="#/collections/all">Browse the shop</a>
    </div>
  );
}

function Summary({ cart }) {
  return (
    <aside className="summary" data-testid="checkout-summary" aria-label="Order summary">
      <h2>Order summary</h2>
      <ul className="mini">
        {cart.lines.map((l) => (
          <li key={l.variantId} data-testid="summary-line">
            <span className="mini__art"><Art glyph={l.glyph} hue={l.hue} /><b>{l.quantity}</b></span>
            <span className="mini__t">{l.title}<small>{l.variantLabel}</small></span>
            <span>{money(l.lineTotal)}</span>
          </li>
        ))}
      </ul>
      {cart.discount && <p className="applied">{cart.discount.label} ({cart.discount.code})</p>}
      <TotalsTable cart={cart} />
      <a className="linkbtn" href="#/cart">← Edit ledger</a>
    </aside>
  );
}

function CheckoutForm({ methods, initialQuote }) {
  const form = useRef(null);
  const [quote, setQuote] = useState(initialQuote);
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState('');
  const [placing, setPlacing] = useState(false);
  const value = (name) => form.current.elements[name].value;

  const refreshSummary = useCallback(async () => {
    try {
      setQuote(await api.quote(value('shippingMethod') || 'standard'));
    } catch {
      setQuote(state.cart); // keep the last known cart
    }
  }, []);

  // Reprice on the native `change` event (radio picked, field left), not on every keystroke.
  useEffect(() => {
    const el = form.current;
    el.addEventListener('change', refreshSummary);
    return () => el.removeEventListener('change', refreshSummary);
  }, [refreshSummary]);

  // Focus the first invalid field after the errors render.
  useEffect(() => {
    const first = Object.keys(FIELD_FOR).map((k) => FIELD_FOR[k]).find((name) => errors[name]);
    if (first) form.current.elements[first].focus();
  }, [errors]);

  async function submit(e) {
    e.preventDefault();
    setFormError('');
    setErrors({});
    setPlacing(true);
    try {
      const order = await api.checkout({
        contact: { email: value('email') },
        shipping: { name: value('name'), address1: value('address1'), address2: value('address2'), city: value('city'), county: value('county'), postcode: value('postcode') },
        shippingMethod: value('shippingMethod'),
        payment: { cardNumber: value('cardNumber'), expiry: value('expiry'), cvc: value('cvc') },
      });
      await state.refresh();
      location.hash = `#/orders/${order.id}`;
    } catch (err) {
      if (err instanceof ApiError && err.code === 'validation_failed') {
        setFormError(err.message);
        const next = {};
        for (const [key, message] of Object.entries(err.details ?? {})) if (FIELD_FOR[key]) next[FIELD_FOR[key]] = message;
        setErrors(next);
      } else {
        setFormError(err instanceof ApiError ? err.message : 'Something went sideways.');
        await state.refresh().catch(() => {});
      }
      setPlacing(false);
    }
  }

  // Each option shows what it would cost for this cart, so a free option says FREE.
  const priceFor = (method) => {
    const cost = shippingCost({ method, discountedSubtotal: quote.totals.subtotal - quote.totals.discount, discount: quote.discount });
    return cost === 0 ? 'FREE' : money(cost);
  };

  return (
    <div className="checkout__grid">
      <form className="checkout__form" noValidate data-testid="checkout-form" ref={form} onSubmit={submit}>
        <fieldset>
          <legend>1 · Contact</legend>
          <Field id="email" label="Email" type="email" autoComplete="email" error={errors.email} />
        </fieldset>
        <fieldset>
          <legend>2 · Ship to</legend>
          <Field id="name" label="Full name" autoComplete="name" error={errors.name} />
          <Field id="address1" label="Street address" autoComplete="address-line1" error={errors.address1} />
          <Field id="address2" label="Flat, building (optional)" autoComplete="address-line2" />
          <div className="field-row">
            <Field id="city" label="Town or city" autoComplete="address-level2" error={errors.city} />
            <Field id="county" label="County (optional)" autoComplete="address-level1" />
            <Field id="postcode" label="Postcode" autoComplete="postal-code" autoCapitalize="characters" maxLength={8} placeholder="SW1A 1AA" error={errors.postcode} />
          </div>
        </fieldset>
        <fieldset>
          <legend>3 · Delivery</legend>
          {methods.map((m, i) => (
            <label key={m.id} className="ship">
              <input type="radio" name="shippingMethod" value={m.id} defaultChecked={i === 0} data-testid={`ship-${m.id}`} />
              <span>{m.label}</span>
              <strong data-testid={`ship-${m.id}-price`}>{priceFor(m.id)}</strong>
            </label>
          ))}
        </fieldset>
        <fieldset>
          <legend>4 · Payment</legend>
          <p className="muted small">Demo only. Use 4242 4242 4242 4242. (4000 0000 0000 0002 is declined.)</p>
          <Field id="cardNumber" label="Card number" autoComplete="cc-number" inputMode="numeric" placeholder="4242 4242 4242 4242" error={errors.cardNumber} />
          <div className="field-row">
            <Field id="expiry" label="Expiry (MM/YY)" autoComplete="cc-exp" placeholder="12/30" error={errors.expiry} />
            <Field id="cvc" label="CVC" autoComplete="cc-csc" inputMode="numeric" maxLength={4} error={errors.cvc} />
          </div>
        </fieldset>
        <p className="form-error" role="alert" data-testid="form-error">{formError}</p>
        <button type="submit" className="btn btn--big" data-testid="place-order" disabled={placing}>
          {placing ? 'Placing order…' : 'Place order'}
        </button>
      </form>
      <Summary cart={quote} />
    </div>
  );
}

export default function Checkout({ data }) {
  if (data.empty) return <EmptyCheckout />;
  return (
    <div className="page checkout" data-testid="checkout">
      <header className="page-head">
        <p className="eyebrow">Almost certainly</p>
        <h1 tabIndex={-1}>Checkout</h1>
      </header>
      <CheckoutForm methods={data.methods} initialQuote={data.quote} />
    </div>
  );
}
