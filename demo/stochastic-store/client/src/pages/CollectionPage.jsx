import { api } from '../api.js';
import ProductCard from '../components/ProductCard.jsx';

const SORTS = [
  ['featured', 'Featured'],
  ['price-asc', 'Price: low to high'],
  ['price-desc', 'Price: high to low'],
  ['title-asc', 'Name A–Z'],
];

function setQuery(handle, query) {
  const qs = new URLSearchParams(Object.entries(query).filter(([, v]) => v && v !== 'featured'));
  const base = handle === 'search' ? '#/search' : `#/collections/${handle}`;
  location.hash = qs.size ? `${base}?${qs}` : base;
}

export async function load({ params, query }) {
  const isSearch = params.handle === 'search';
  const handle = params.handle ?? 'all';
  const sort = query.get('sort') ?? 'featured';
  const inStock = query.get('inStock') === 'true';
  const q = query.get('q') ?? '';
  const [collections, products] = await Promise.all([
    api.collections(),
    api.products({ collection: isSearch || handle === 'all' ? '' : handle, q: isSearch ? q : '', sort, inStock }),
  ]);
  const meta = collections.find((c) => c.handle === handle);
  if (!isSearch && handle !== 'all' && !meta) throw Object.assign(new Error('Collection not found'), { status: 404 });
  return { isSearch, handle, sort, inStock, q, meta, products };
}

// The checkbox and select are uncontrolled: they change the route, and the page
// is rebuilt from the new route once its products load. Controlled, they would
// snap back to the old value while that load is in flight.
export default function CollectionPage({ data }) {
  const { isSearch, handle, sort, inStock, q, meta, products } = data;
  const title = isSearch ? `Results for “${q}”` : meta?.title ?? 'Everything';
  const blurb = isSearch ? 'Matches by title, tagline and tag.' : meta?.blurb ?? 'The entire sample space.';
  return (
    <div className="page" data-testid="collection">
      <header className="page-head">
        <p className="eyebrow">{isSearch ? 'Search' : 'Collection'}</p>
        <h1 tabIndex={-1}>{title}</h1>
        <p className="muted">{blurb}</p>
      </header>
      <div className="toolbar">
        <p className="toolbar__count" data-testid="result-count" aria-live="polite">
          {products.length} {products.length === 1 ? 'specimen' : 'specimens'}
        </p>
        <label className="check" htmlFor="instock">
          <input
            type="checkbox"
            id="instock"
            data-testid="instock"
            defaultChecked={inStock}
            onChange={(e) => setQuery(handle, { q, sort, inStock: e.target.checked ? 'true' : '' })}
          />{' '}
          In stock only
        </label>
        <label className="select" htmlFor="sort">
          Sort{' '}
          <select id="sort" data-testid="sort" defaultValue={sort} onChange={(e) => setQuery(handle, { q, sort: e.target.value, inStock: inStock || '' })}>
            {SORTS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
      </div>
      {products.length ? (
        <div className="grid" data-testid="product-grid">
          {products.map((p, i) => <ProductCard key={p.handle} product={p} index={i} />)}
        </div>
      ) : (
        <div className="emptystate" data-testid="no-results">
          <p className="big">No results.</p>
          <p className="muted">Not statistically significant, anyway.</p>
          <a className="btn" href="#/collections/all">Back to everything</a>
        </div>
      )}
    </div>
  );
}
