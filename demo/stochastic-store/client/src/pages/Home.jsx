import { api } from '../api.js';
import Art from '../components/Art.jsx';
import HeroPlot from '../components/HeroPlot.jsx';
import ProductCard from '../components/ProductCard.jsx';

export async function load() {
  const [collections, products] = await Promise.all([api.collections(), api.products()]);
  return { collections, products };
}

const TINT = ['--c1', '--c2', '--c3', '--c4'];

export default function Home({ data: { collections, products } }) {
  const bestsellers = products.filter((p) => p.tags.includes('bestseller')).slice(0, 4);
  const fresh = products.filter((p) => p.tags.includes('new')).slice(0, 4);
  return (
    <div className="page home" data-testid="home">
      <section className="hero">
        <div className="hero__copy">
          <p className="eyebrow">Instruments of controlled uncertainty</p>
          <h1 tabIndex={-1}>Buy things.<br /><em>Probably.</em></h1>
          <p className="hero__lede">Dice, hoodies, tea and other small things for everyday life.</p>
          <div className="hero__cta">
            <a className="btn" href="#/collections/all" data-testid="shop-all">Shop the whole distribution</a>
            <a className="btn btn--ghost" href="#/collections/dice-and-chance">Start with dice</a>
          </div>
        </div>
        <div className="hero__fig">
          <HeroPlot />
          <div className="hero__die"><Art glyph="die" hue={18} /></div>
          <div className="sticker" aria-hidden="true">p &lt; 0.05<br />or your<br />money back</div>
        </div>
      </section>

      <section className="collections" aria-labelledby="cols-h">
        <h2 id="cols-h" className="section-title"><span>The</span> Collections</h2>
        <ul className="collections__grid">
          {collections.map((c, i) => (
            <li key={c.handle}>
              <a className="tile" href={`#/collections/${c.handle}`} style={{ background: `var(${TINT[i % 4]})` }} data-testid="collection-tile">
                <span className="tile__num">0{i + 1}</span>
                <span className="tile__title">{c.title}</span>
                <span className="tile__blurb">{c.blurb}</span>
              </a>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="best-h">
        <h2 id="best-h" className="section-title"><span>Most</span> Likely to Be Bought</h2>
        <div className="grid" data-testid="bestsellers">
          {bestsellers.map((p, i) => <ProductCard key={p.handle} product={p} index={i} />)}
        </div>
      </section>

      <section className="quote">
        <blockquote>“I bought one of everything and the average experience was fine.”<footer>— Customer, n = 1</footer></blockquote>
      </section>

      <section aria-labelledby="new-h">
        <h2 id="new-h" className="section-title"><span>Fresh</span> Samples</h2>
        <div className="grid">
          {fresh.map((p, i) => <ProductCard key={p.handle} product={p} index={i + 4} />)}
        </div>
      </section>
    </div>
  );
}
