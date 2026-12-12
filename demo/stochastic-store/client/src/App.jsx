import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ApiError } from './api.js';
import CartDrawer from './components/CartDrawer.jsx';
import Header, { Footer, Ticker } from './components/Header.jsx';
import Toast from './components/Toast.jsx';
import NotFound, { ErrorPage } from './pages/NotFound.jsx';
import { matchRoute, parseHash } from './router.js';
import { state, toast } from './state.js';

/** Resolve the current hash to a page and its data. Never throws. */
async function resolve() {
  const { path, query } = parseHash();
  const hit = matchRoute(path);
  if (!hit) return { path, title: 'Not found', render: () => <NotFound /> };
  const { route, params } = hit;
  const ctx = { params, query };
  try {
    const data = route.load ? await route.load(ctx) : null;
    return { path, title: route.title, render: () => <route.Page data={data} ctx={ctx} /> };
  } catch (err) {
    if (err?.status === 404) return { path, title: 'Not found', render: () => <NotFound message={err.message} /> };
    return { path, title: route.title, render: () => <ErrorPage message={err instanceof ApiError ? err.message : undefined} /> };
  }
}

export default function App() {
  const [view, setView] = useState(null);
  const [busy, setBusy] = useState(true);
  const navToken = useRef(0);
  const firstRender = useRef(true);
  const main = useRef(null);

  useEffect(() => {
    let alive = true;
    async function render() {
      const token = ++navToken.current;
      setBusy(true);
      const next = await resolve();
      if (!alive || token !== navToken.current) return; // a newer navigation superseded this one
      setView({ ...next, key: token });
      setBusy(false);
    }
    window.addEventListener('hashchange', render);
    (async () => {
      try {
        await state.refresh();
      } catch {
        toast('The shop is having a moment. Try refreshing.');
      }
      render();
    })();
    return () => {
      alive = false;
      window.removeEventListener('hashchange', render);
    };
  }, []);

  useLayoutEffect(() => {
    if (!view) return;
    document.title = `${view.title} · Stochastic Shenanigans`;
    window.scrollTo(0, 0);
    // Move focus to the new page heading on client-side navigations (screen readers announce it),
    // but not on first load, where it would skip past the "Skip to content" link.
    if (!firstRender.current) (main.current.querySelector('h1') ?? main.current).focus({ preventScroll: true });
    firstRender.current = false;
  }, [view]);

  const sub = view?.path.startsWith('/collections/') ? view.path.split('/')[2] : null;

  return (
    <>
      <a className="skip-link" href="#main">Skip to content</a>
      <Ticker />
      <Header activeCollection={sub} />
      <main id="main" tabIndex={-1} ref={main} aria-busy={busy ? 'true' : undefined}>
        {view && <view.render key={view.key} />}
      </main>
      <Footer />
      <CartDrawer />
      <Toast />
    </>
  );
}
