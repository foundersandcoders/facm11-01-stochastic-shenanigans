import { Fragment } from 'react';
import { api } from '../api.js';
import Art from '../components/Art.jsx';
import { money } from '../money.js';

export const load = ({ params }) => api.order(params.id);

const CONFETTI = Array.from({ length: 28 }, (_, i) => ({ '--x': `${(i * 37) % 100}%`, '--d': `${(i % 9) * 0.15}s`, '--h': (i * 47) % 360 }));

export default function Confirmation({ data: o }) {
  const a = o.shippingAddress;
  const addressLines = [a.name, a.address1, a.address2, a.city, a.county, a.postcode].filter(Boolean);
  return (
    <div className="page confirm" data-testid="confirmation">
      <div className="confetti-field" aria-hidden="true">
        {CONFETTI.map((style, i) => <i key={i} className="confetti" style={style} />)}
      </div>
      <header className="page-head">
        <p className="eyebrow">Outcome observed</p>
        <h1 tabIndex={-1}>Order drawn from the distribution.</h1>
        <p className="confirm__id">Order <strong data-testid="order-id">{o.id}</strong></p>
        <p className="muted">A receipt is on its way to {o.email}. Probably.</p>
      </header>
      <div className="confirm__grid">
        <section className="summary">
          <h2>What you got</h2>
          <ul className="mini">
            {o.lines.map((l) => (
              <li key={l.variantId ?? `${l.title}-${l.variantLabel}`} data-testid="order-line">
                <span className="mini__art"><Art glyph={l.glyph} hue={l.hue} /><b>{l.quantity}</b></span>
                <span className="mini__t">{l.title}<small>{l.variantLabel}</small></span>
                <span>{money(l.lineTotal)}</span>
              </li>
            ))}
          </ul>
          <dl className="totals">
            <div className="totals__row"><dt>Subtotal</dt><dd>{money(o.totals.subtotal)}</dd></div>
            {o.discount && <div className="totals__row totals__row--good"><dt>Discount ({o.discount.code})</dt><dd>-{money(o.totals.discount)}</dd></div>}
            <div className="totals__row"><dt>Shipping</dt><dd>{o.totals.shipping ? money(o.totals.shipping) : 'FREE'}</dd></div>
            <div className="totals__row totals__row--grand"><dt>Total paid</dt><dd data-testid="order-total">{money(o.totals.total)}</dd></div>
            <div className="totals__row totals__row--note"><dt>Includes VAT</dt><dd data-testid="order-vat">{money(o.totals.vat)}</dd></div>
          </dl>
        </section>
        <section className="summary">
          <h2>Where it goes</h2>
          <address>
            {addressLines.map((line, i) => <Fragment key={i}>{i > 0 && <br />}{line}</Fragment>)}
          </address>
          <p className="muted">{o.shippingMethod === 'express' ? 'Express' : 'Standard'} delivery · card ending {o.paymentLast4}</p>
          <a className="btn" href="#/collections/all">Keep sampling</a>
        </section>
      </div>
    </div>
  );
}
