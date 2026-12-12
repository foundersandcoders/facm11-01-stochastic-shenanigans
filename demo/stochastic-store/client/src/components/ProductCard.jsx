import Art from './Art.jsx';
import { money } from '../money.js';

function badgeFor(p) {
  if (!p.inStock) return ['sold out', 'badge--out'];
  if (p.tags.includes('new')) return ['new', 'badge--new'];
  if (p.tags.includes('bestseller')) return ['bestseller', 'badge--hot'];
  return null;
}

export default function ProductCard({ product: p, index = 0 }) {
  const tilt = ((index * 7) % 5) - 2; // deterministic -2..2 deg "randomness"
  const badge = badgeFor(p);
  return (
    <a className="card" href={`#/products/${p.handle}`} data-testid="product-card" data-handle={p.handle} style={{ '--tilt': `${tilt}deg` }}>
      <div className="card__fig">
        <Art glyph={p.glyph} hue={p.hue} />
        {badge && <span className={`badge ${badge[1]}`}>{badge[0]}</span>}
      </div>
      <div className="card__body">
        <p className="card__fignum">Fig. {String(index + 1).padStart(2, '0')}</p>
        <h3 className="card__title">{p.title}</h3>
        <p className="card__tag">{p.tagline}</p>
        <p className="card__price">{money(p.price)}</p>
      </div>
    </a>
  );
}
