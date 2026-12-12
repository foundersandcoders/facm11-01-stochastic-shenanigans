# Stochastic Shenanigans Emporium

A demo storefront: the codebase the `qa_harness` gets pointed at. It is a small but realistic
Shopify-style shop (browse, product, cart, checkout, confirmation) selling everyday goods
(a resin die, a hoodie, breakfast tea and 14 more), priced in pounds sterling (£) with 20% VAT included, as UK prices are.

The example tickets the harness is developed and demoed against are in [`../tickets`](../tickets).

**Look:** a risograph-printed statistics lab notebook. Cream dot-grid paper, ink navy, vermilion and
acid yellow, hard offset shadows, tilted "specimen cards", and an SVG illustration for every product
drawn in code (`client/js/art.js`).

## Stack

| Layer    | Choice |
|----------|--------|
| Frontend | Vite + vanilla JS modules, hash router, no framework (`client/`) |
| Backend  | Express 5 JSON API with in-memory state (`src/`) |
| Tests    | Vitest + Supertest (unit, API), Playwright + axe (e2e, a11y, mobile) |
| Quality  | ESLint, V8 coverage thresholds, GitHub Actions workflow |

## Run it

```bash
cd demo/stochastic-store
npm install
npm run dev        # API on :3000 + Vite dev server with HMR on http://localhost:5173
npm run preview    # production build served by Express on http://localhost:3000
```

Test card: `4242 4242 4242 4242` (any future expiry, any CVC). `4000 0000 0000 0002` is declined.
Discount codes: `SHENANIGANS10`, `MEANREVERT` (£5 off £30+), `FREESHIP`, and `ROLLTHEDIE` (random 5-25%).

## QA

```bash
npm run lint       # ESLint
npm test           # 127 unit + API tests, ~1s
npm run coverage   # same, enforcing >=95% lines/functions, >=90% branches
npm run test:e2e   # builds with Vite, then 41 Playwright tests (first: npx playwright install chromium)
npm run qa         # all of the above
```

| Suite | Location | What it covers |
|-------|----------|----------------|
| Unit | `tests/unit` | pricing, included VAT, shipping thresholds, discounts, Luhn/expiry validation, seeded RNG, money formatting, including a randomised "total = sum of parts" property check |
| API | `tests/api` | every endpoint: catalogue filters/sorting, cart rules, stock limits, checkout validation, declined cards, oversell race, no card data leaking, malformed JSON, 404/500 shapes, data integrity of the catalogue |
| E2E | `tests/e2e` | guest purchase flow, cart drawer, steppers, discounts, form errors, declined-card retry, sold-out states, XSS-through-search, 404s |
| Accessibility | `tests/e2e/a11y-mobile.spec.js` | axe WCAG 2.1 A/AA on home, collection, product, drawer, checkout (incl. error state); keyboard-only purchase; skip link |
| Mobile | same file, `@mobile` | Pixel 7 viewport: no horizontal overflow, full purchase on a phone |

### Design decisions that make it testable

- **Randomness is injected.** The shop is "stochastic", but every random draw (the `ROLLTHEDIE` discount)
  goes through a seedable RNG. Tests build a store with a fixed seed and clock (`tests/helpers.js`);
  the e2e server runs with `SEED=42`.
- **Isolated state.** `createStore()` owns all mutable state; each test gets its own shop.
- **Money is integer pence** end to end; one `formatMoney` (server and client) formats GBP and throws on floats.
- **Stable selectors.** UI elements carry `data-testid`; forms use real labels and `aria-*` so
  role-based locators work.
- **The server is the source of truth** for validation, stock and pricing; the UI renders what the API says.

### Bugs the suite has already caught during development

Kept here as a worked example of what the layers are for:
colour-contrast failures on the brand red and teal (axe), unlabelled decorative SVGs (axe),
a modal cart drawer left open after a route change (e2e), focus-stealing on first load that broke the
skip link (a11y), literal `"null"` text in the checkout summary and a stray empty toast (visual check),
and 2px of horizontal scroll on phones (mobile).

## Layout

```
client/            Vite root: index.html, css/styles.css, js/ (router, pages, components, art)
src/               Express app, server entry, domain logic in lib/, catalogue in data/products.json
tests/             unit/, api/, e2e/, shared helpers
vite.config.js     dev proxy (/api -> :3000) and build to dist/
```

## React client and component tests

The storefront UI is React 19 (`client/src/`): `App.jsx` routes the hash URLs, `pages/` holds one component per route (each with an async `load()`), `components/` the shared pieces, and `api.js` is the only module that calls `/api`. Vitest runs three projects: `unit` and `api` in Node, and `component` in Chromium (browser mode, `vitest-browser-react`, API stubbed with `vi.mock`). `npm run test:component` runs only the component tests; `npm run qa` runs lint, coverage for all three, then e2e.
