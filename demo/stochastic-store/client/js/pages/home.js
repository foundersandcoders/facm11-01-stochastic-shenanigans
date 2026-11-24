import { h } from '../ui.js';
import { api } from '../api.js';
import { productCard } from '../components.js';
import { art } from '../art.js';

// A bell curve with sample dots "dropping" into it.
function heroPlot() {
  const dots = Array.from({ length: 46 }, (_, i) => {
    const x = 20 + ((i * 97) % 360);
    const t = (x - 200) / 70;
    const ceiling = 170 - 120 * Math.exp(-(t * t) / 2);
    const y = ceiling + ((i * 13) % 9) - 4;
    return `<circle class="plot__dot" style="--d:${(i % 12) * 0.12}s" cx="${x}" cy="${y.toFixed(1)}" r="${3 + (i % 3)}"/>`;
  }).join('');
  const path = Array.from({ length: 81 }, (_, i) => {
    const x = 20 + i * 4.5;
    const t = (x - 200) / 70;
    return `${i ? 'L' : 'M'}${x.toFixed(1)} ${(170 - 120 * Math.exp(-(t * t) / 2)).toFixed(1)}`;
  }).join(' ');
  const tpl = document.createElement('template');
  tpl.innerHTML = `<svg class="plot" viewBox="0 0 400 200" role="img" aria-label="A bell curve with scattered samples">
    <path class="plot__area" d="${path} L380 170 L20 170 Z"/><path class="plot__line" d="${path}"/>
    <path class="plot__axis" d="M20 170H380"/>${dots}
    <text x="200" y="192" text-anchor="middle" class="plot__label">μ = you, probably</text></svg>`;
  return tpl.content.firstElementChild;
}

export default async function home() {
  const [collections, products] = await Promise.all([api.collections(), api.products()]);
  const bestsellers = products.filter((p) => p.tags.includes('bestseller')).slice(0, 4);
  const fresh = products.filter((p) => p.tags.includes('new')).slice(0, 4);
  const tint = ['--c1', '--c2', '--c3', '--c4'];

  return h('div', { class: 'page home', 'data-testid': 'home' },
    h('section', { class: 'hero' },
      h('div', { class: 'hero__copy' },
        h('p', { class: 'eyebrow' }, 'Instruments of controlled uncertainty'),
        h('h1', { tabindex: '-1' }, 'Buy things.', h('br'), h('em', null, 'Probably.')),
        h('p', { class: 'hero__lede' }, 'Dice that are allegedly fair, hoodies with no memory and snacks with enormous variance. Every product ships with a 95% confidence interval.'),
        h('div', { class: 'hero__cta' },
          h('a', { class: 'btn', href: '#/collections/all', 'data-testid': 'shop-all' }, 'Shop the whole distribution'),
          h('a', { class: 'btn btn--ghost', href: '#/collections/dice-and-chance' }, 'Start with dice')),
      ),
      h('div', { class: 'hero__fig' }, heroPlot(),
        h('div', { class: 'hero__die' }, art('die', 18)),
        h('div', { class: 'sticker', 'aria-hidden': 'true' }, 'p < 0.05', h('br'), 'or your', h('br'), 'money back')),
    ),

    h('section', { class: 'collections', 'aria-labelledby': 'cols-h' },
      h('h2', { id: 'cols-h', class: 'section-title' }, h('span', null, 'The'), ' Collections'),
      h('ul', { class: 'collections__grid' }, collections.map((c, i) =>
        h('li', null, h('a', { class: 'tile', href: `#/collections/${c.handle}`, style: `background:var(${tint[i % 4]})`, 'data-testid': 'collection-tile' },
          h('span', { class: 'tile__num' }, `0${i + 1}`), h('span', { class: 'tile__title' }, c.title), h('span', { class: 'tile__blurb' }, c.blurb)))),
      ),
    ),

    h('section', { 'aria-labelledby': 'best-h' },
      h('h2', { id: 'best-h', class: 'section-title' }, h('span', null, 'Most'), ' Likely to Be Bought'),
      h('div', { class: 'grid', 'data-testid': 'bestsellers' }, bestsellers.map((p, i) => productCard(p, i))),
    ),

    h('section', { class: 'quote' },
      h('blockquote', null, '“I bought one of everything and the average experience was fine.”', h('footer', null, '— Customer, n = 1')),
    ),

    h('section', { 'aria-labelledby': 'new-h' },
      h('h2', { id: 'new-h', class: 'section-title' }, h('span', null, 'Fresh'), ' Samples'),
      h('div', { class: 'grid' }, fresh.map((p, i) => productCard(p, i + 4))),
    ),
  );
}
