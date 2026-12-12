import { CartLines, DiscountBox, FreeShippingMeter, TotalsTable } from '../components/Cart.jsx';
import { useCart } from '../hooks.js';

export default function CartPage() {
  const cart = useCart();
  return (
    <div className="page cartpage" data-testid="cart-page">
      <header className="page-head">
        <p className="eyebrow">Review</p>
        <h1 tabIndex={-1}>The Ledger</h1>
      </header>
      <div className="cartpage__body">
        {!cart.lines.length ? (
          <>
            <CartLines cart={cart} />
            <a className="btn" href="#/collections/all">Go find something</a>
          </>
        ) : (
          <>
            <div className="cartpage__lines">
              <FreeShippingMeter cart={cart} />
              <CartLines cart={cart} />
            </div>
            <aside className="summary">
              <h2>Summary</h2>
              <DiscountBox cart={cart} />
              <TotalsTable cart={cart} />
              <a className="btn btn--big" href="#/checkout" data-testid="proceed-checkout">Proceed to checkout</a>
            </aside>
          </>
        )}
      </div>
    </div>
  );
}
