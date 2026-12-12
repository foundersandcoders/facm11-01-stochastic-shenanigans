import { useState } from 'react';
import { api } from '../api.js';
import Art from '../components/Art.jsx';
import QtyStepper from '../components/QtyStepper.jsx';
import { money } from '../money.js';
import { cartActions, openDrawer, state } from '../state.js';

export const load = ({ params }) => api.product(params.handle);

// Deterministic "expected delight" figures so the spec sheet is stable per product.
function specSheet(p) {
  let seed = 0;
  for (const ch of p.handle) seed = (seed * 31 + ch.charCodeAt(0)) % 1000;
  const mu = (6 + (seed % 30) / 10).toFixed(1);
  const sigma = (0.8 + ((seed * 7) % 25) / 10).toFixed(1);
  return [['Expected delight (μ)', mu], ['Std. deviation (σ)', sigma], ['Sample size', 'n = 1'], ['Fig. ref', p.handle]];
}

export default function ProductPage({ data: p }) {
  const [variantId, setVariantId] = useState(() => (p.variants.find((v) => v.available > 0) ?? p.variants[0]).id);
  const [qty, setQty] = useState(1);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function add() {
    setError('');
    setBusy(true);
    const before = state.cart?.itemCount ?? 0;
    const ok = await cartActions.add(variantId, qty);
    setBusy(false);
    if (ok) openDrawer();
    else if ((state.cart?.itemCount ?? 0) === before) setError('Could not add that. It may be out of stock.');
  }

  return (
    <div className="page pdp" data-testid="pdp">
      <nav className="crumbs" aria-label="Breadcrumb">
        <a href="#/">Home</a> / <a href={`#/collections/${p.collection}`}>{p.collection.replaceAll('-', ' ')}</a> / {p.title}
      </nav>
      <div className="pdp__grid">
        <div className="pdp__fig">
          <Art glyph={p.glyph} hue={p.hue} label={`Illustration of ${p.title}`} />
          <p className="figcap">Fig. — {p.title}, shown at 1:1 scale (not to scale).</p>
        </div>
        <div className="pdp__info">
          <p className="eyebrow">{p.tags.length ? p.tags.join(' · ') : 'specimen'}</p>
          <h1 tabIndex={-1} data-testid="pdp-title">{p.title}</h1>
          <p className="pdp__tagline">{p.tagline}</p>
          <p className="pdp__price" data-testid="pdp-price">{money(p.price)}</p>
          {p.inStock ? (
            <fieldset className="variants">
              <legend>Option</legend>
              {p.variants.map((v) => (
                <span key={v.id} className="variant">
                  <input
                    type="radio"
                    name="variant"
                    id={`v-${v.id}`}
                    value={v.id}
                    checked={v.id === variantId}
                    disabled={v.available === 0}
                    data-testid="variant-radio"
                    onChange={() => setVariantId(v.id)}
                  />
                  <label htmlFor={`v-${v.id}`}>
                    {v.label}
                    {v.available === 0 && <small> · sold out</small>}
                    {v.available > 0 && v.available <= 5 && <small className="low"> · only {v.available} left</small>}
                  </label>
                </span>
              ))}
            </fieldset>
          ) : (
            <p className="soldout" data-testid="sold-out-note">Out of stock. A rare event, observed.</p>
          )}
          {p.inStock && (
            <div className="pdp__buy">
              <div>
                <span className="label">Qty</span>
                <QtyStepper value={qty} max={10} label={p.title} onChange={setQty} />
              </div>
              <button type="button" className="btn btn--big" data-testid="add-to-cart" disabled={busy} onClick={add}>
                Add to ledger
              </button>
            </div>
          )}
          <p className="form-error" role="alert" data-testid="pdp-error">{error}</p>
          <p className="pdp__desc">{p.description}</p>
          <table className="spec">
            <tbody>
              {specSheet(p).map(([k, v]) => (
                <tr key={k}><th scope="row">{k}</th><td>{v}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
