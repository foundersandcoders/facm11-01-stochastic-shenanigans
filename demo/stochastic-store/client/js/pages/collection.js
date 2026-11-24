import { h } from '../ui.js';
import { api } from '../api.js';
import { productCard } from '../components.js';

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

export default async function collection({ params, query }) {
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
  const title = isSearch ? `Results for “${q}”` : meta?.title ?? 'Everything';
  const blurb = isSearch ? 'Matches by title, tagline and tag.' : meta?.blurb ?? 'The entire sample space.';
  if (!isSearch && handle !== 'all' && !meta) throw Object.assign(new Error('Collection not found'), { status: 404 });

  const sortSelect = h('select', { id: 'sort', 'data-testid': 'sort', onChange: (e) => setQuery(handle, { q, sort: e.target.value, inStock: inStock || '' }) },
    SORTS.map(([v, label]) => h('option', { value: v, selected: v === sort }, label)));
  const stockToggle = h('input', { type: 'checkbox', id: 'instock', 'data-testid': 'instock', checked: inStock,
    onChange: (e) => setQuery(handle, { q, sort, inStock: e.target.checked ? 'true' : '' }) });

  return h('div', { class: 'page', 'data-testid': 'collection' },
    h('header', { class: 'page-head' },
      h('p', { class: 'eyebrow' }, isSearch ? 'Search' : 'Collection'),
      h('h1', { tabindex: '-1' }, title),
      h('p', { class: 'muted' }, blurb)),
    h('div', { class: 'toolbar' },
      h('p', { class: 'toolbar__count', 'data-testid': 'result-count', 'aria-live': 'polite' }, `${products.length} ${products.length === 1 ? 'specimen' : 'specimens'}`),
      h('label', { class: 'check', for: 'instock' }, stockToggle, ' In stock only'),
      h('label', { class: 'select', for: 'sort' }, 'Sort ', sortSelect)),
    products.length
      ? h('div', { class: 'grid', 'data-testid': 'product-grid' }, products.map((p, i) => productCard(p, i)))
      : h('div', { class: 'emptystate', 'data-testid': 'no-results' }, h('p', { class: 'big' }, 'No results.'), h('p', { class: 'muted' }, 'Not statistically significant, anyway.'),
          h('a', { class: 'btn', href: '#/collections/all' }, 'Back to everything')),
  );
}
