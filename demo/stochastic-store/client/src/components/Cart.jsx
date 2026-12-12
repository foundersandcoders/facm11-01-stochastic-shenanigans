// Cart building blocks shared by the drawer, the cart page and checkout.
import { useId, useState } from 'react';
import Art from './Art.jsx';
import QtyStepper from './QtyStepper.jsx';
import { money } from '../money.js';
import { cartActions } from '../state.js';
import { FREE_SHIPPING_THRESHOLD as FREE_SHIPPING } from '../../../src/lib/pricing.js';

export function CartLines({ cart }) {
  if (!cart.lines.length) {
    return <p className="empty" data-testid="cart-empty">Your ledger is empty. Nothing has happened yet.</p>;
  }
  return (
    <ul className="lines">
      {cart.lines.map((l) => {
        const name = `${l.title} (${l.variantLabel})`;
        return (
          <li key={l.variantId} className="line" data-testid="cart-line" data-variant={l.variantId}>
            <a className="line__art" href={`#/products/${l.handle}`} aria-hidden="true" tabIndex={-1}>
              <Art glyph={l.glyph} hue={l.hue} />
            </a>
            <div className="line__info">
              <a className="line__title" href={`#/products/${l.handle}`}>{l.title}</a>
              <p className="muted">{l.variantLabel} · {money(l.unitPrice)}</p>
              <div className="line__actions">
                <QtyStepper
                  value={l.quantity}
                  max={Math.max(1, l.maxQty)}
                  label={name}
                  onChange={(n) => n !== l.quantity && cartActions.setQty(l.variantId, n)}
                />
                <button type="button" className="linkbtn" data-testid="remove-line" aria-label={`Remove ${name}`} onClick={() => cartActions.remove(l.variantId)}>
                  Remove
                </button>
              </div>
            </div>
            <p className="line__total" data-testid="line-total">{money(l.lineTotal)}</p>
          </li>
        );
      })}
    </ul>
  );
}

function Row({ label, value, testid, className = '' }) {
  return (
    <div className={`totals__row ${className}`}>
      <dt>{label}</dt>
      <dd data-testid={testid}>{value}</dd>
    </div>
  );
}

export function TotalsTable({ cart }) {
  const t = cart.totals;
  return (
    <dl className="totals">
      <Row label="Subtotal" value={money(t.subtotal)} testid="subtotal" />
      {cart.discount && <Row label={`Discount (${cart.discount.code})`} value={`-${money(t.discount)}`} testid="discount" className="totals__row--good" />}
      <Row label="Shipping" value={t.shipping === 0 && t.subtotal > 0 ? 'FREE' : money(t.shipping)} testid="shipping" />
      <Row label="Total" value={money(t.total)} testid="total" className="totals__row--grand" />
      {t.total > 0 && <Row label="Includes VAT" value={money(t.vat)} testid="vat" className="totals__row--note" />}
    </dl>
  );
}

export function FreeShippingMeter({ cart }) {
  const net = cart.totals.subtotal - cart.totals.discount;
  const pct = Math.min(100, Math.round((net / FREE_SHIPPING) * 100));
  const left = FREE_SHIPPING - net;
  return (
    <div className="meter" data-testid="shipping-meter">
      <p>{left > 0 ? `You're ${money(left)} from free standard shipping.` : 'Free standard shipping unlocked. The odds are in your favour.'}</p>
      <div className="meter__bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow={String(pct)} aria-label="Progress to free shipping">
        <span style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

const reducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

export function DiscountBox({ cart }) {
  const id = useId();
  const [code, setCode] = useState('');
  const [rolling, setRolling] = useState(false);

  if (cart.discount) {
    return (
      <div className="discountbox">
        <p className="applied" data-testid="discount-applied">
          <strong>{cart.discount.label}</strong> ({cart.discount.code}){' '}
          <button type="button" className="linkbtn" data-testid="discount-remove" onClick={() => cartActions.clearDiscount()}>
            Remove
          </button>
        </p>
      </div>
    );
  }

  async function roll() {
    setRolling(true);
    await new Promise((resolve) => setTimeout(resolve, reducedMotion() ? 0 : 600));
    await cartActions.discount('ROLLTHEDIE');
    setRolling(false);
  }

  return (
    <div className="discountbox">
      <form
        className="discount"
        onSubmit={(e) => {
          e.preventDefault();
          if (code.trim()) cartActions.discount(code);
        }}
      >
        <label className="sr-only" htmlFor={id}>Discount code</label>
        <input id={id} name="code" type="text" placeholder="SHENANIGANS10" autoComplete="off" data-testid="discount-input" value={code} onChange={(e) => setCode(e.target.value)} />
        <button type="submit" className="btn btn--small" data-testid="discount-apply">Apply</button>
      </form>
      <button type="button" className={`btn btn--small btn--ghost${rolling ? ' rolling' : ''}`} data-testid="roll-die" onClick={roll}>
        <span className="die-emoji" aria-hidden="true">⚄</span> Roll for a discount
      </button>
    </div>
  );
}
