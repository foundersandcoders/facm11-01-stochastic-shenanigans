import { useCart } from '../hooks.js';
import { openDrawer } from '../state.js';

const NAV = [
  ['all', 'Everything'],
  ['dice-and-chance', 'Dice'],
  ['wearables', 'Wear'],
  ['home-and-hearth', 'Home'],
  ['snacks', 'Snacks'],
];

const TICKER = ['p < 0.05 or your money back', 'free standard shipping over £75', 'n = 1 customer reviews', 'results may vary', 'code SHENANIGANS10 takes 10% off', 'no refunds on bad luck'];

export function Ticker() {
  return (
    <div className="ticker" aria-hidden="true">
      <div className="ticker__track">
        {[...TICKER, ...TICKER].map((text, i) => <span key={i}>{text}</span>)}
      </div>
    </div>
  );
}

function onSearch(e) {
  e.preventDefault();
  const q = String(new FormData(e.currentTarget).get('q') ?? '').trim();
  if (q) location.hash = `#/search?q=${encodeURIComponent(q)}`;
}

export default function Header({ activeCollection }) {
  const cart = useCart();
  const n = cart?.itemCount ?? 0;
  return (
    <header className="site-header">
      <a className="brand" href="#/" aria-label="Stochastic Shenanigans, home">
        <svg className="brand__die" viewBox="0 0 32 32" aria-hidden="true"><rect x="3" y="3" width="26" height="26" rx="6" /><circle cx="11" cy="11" r="2.4" /><circle cx="21" cy="21" r="2.4" /><circle cx="16" cy="16" r="2.4" /></svg>
        <span className="brand__name">Stochastic <em>Shenanigans</em></span>
      </a>
      <nav className="nav" aria-label="Main">
        {NAV.map(([handle, label]) => (
          <a key={handle} href={`#/collections/${handle}`} data-nav={handle} className={activeCollection === handle ? 'active' : undefined}>{label}</a>
        ))}
      </nav>
      <form className="search" role="search" id="search-form" onSubmit={onSearch}>
        <label className="sr-only" htmlFor="search-input">Search the emporium</label>
        <input id="search-input" name="q" type="search" placeholder="Search…" autoComplete="off" />
      </form>
      <button className="cart-btn" id="cart-btn" type="button" aria-haspopup="dialog" onClick={openDrawer}>
        Ledger{' '}
        <span className={`cart-btn__count${n > 0 ? ' cart-btn__count--has' : ''}`} id="cart-count" data-testid="cart-count" aria-label={`${n} ${n === 1 ? 'item' : 'items'}`}>{n}</span>
      </button>
    </header>
  );
}

export function Footer() {
  return (
    <footer className="site-footer">
      <div className="site-footer__bell" aria-hidden="true" />
      <p><strong>Stochastic Shenanigans Emporium.</strong> Est. at random. Sample size: n&nbsp;=&nbsp;1.</p>
      <p className="muted">A demo storefront. No real orders, no real payments. Test card <code>4242 4242 4242 4242</code>.</p>
    </footer>
  );
}
