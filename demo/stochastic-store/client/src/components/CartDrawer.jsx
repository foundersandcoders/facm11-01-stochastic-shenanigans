import { useEffect, useRef } from 'react';
import { CartLines, DiscountBox, FreeShippingMeter, TotalsTable } from './Cart.jsx';
import { useCart, useDrawerOpen } from '../hooks.js';
import { closeDrawer } from '../state.js';

// A native modal <dialog>: the browser handles focus trapping, Escape and the
// backdrop. React state says whether it should be open; the dialog's own
// `close` event (Escape) feeds back into that state.
export default function CartDrawer() {
  const cart = useCart();
  const open = useDrawerOpen();
  const dialog = useRef(null);

  useEffect(() => {
    const el = dialog.current;
    if (open && !el.open) el.showModal();
    if (!open && el.open) el.close();
  }, [open]);

  useEffect(() => {
    // Back/forward or any route change must not leave a modal drawer stranded open.
    window.addEventListener('hashchange', closeDrawer);
    return () => window.removeEventListener('hashchange', closeDrawer);
  }, []);

  return (
    <dialog
      className="drawer"
      id="drawer"
      aria-labelledby="drawer-title"
      ref={dialog}
      onClose={closeDrawer}
      onClick={(e) => e.target === e.currentTarget && closeDrawer()} // the backdrop is the dialog itself
    >
      {cart && (
        <div className="drawer__inner">
          <header className="drawer__head">
            <h2 id="drawer-title">The Ledger</h2>
            <button type="button" className="linkbtn" data-testid="drawer-close" aria-label="Close cart" onClick={closeDrawer}>
              Close ✕
            </button>
          </header>
          <div className="drawer__body">
            {cart.lines.length > 0 && <FreeShippingMeter cart={cart} />}
            <CartLines cart={cart} />
          </div>
          {cart.lines.length > 0 && (
            <footer className="drawer__foot">
              <DiscountBox cart={cart} />
              <TotalsTable cart={cart} />
              <div className="drawer__cta">
                <a className="btn btn--ghost" href="#/cart" data-testid="view-cart" onClick={closeDrawer}>View ledger</a>
                <a className="btn" href="#/checkout" data-testid="drawer-checkout" onClick={closeDrawer}>Checkout</a>
              </div>
            </footer>
          )}
        </div>
      )}
    </dialog>
  );
}
