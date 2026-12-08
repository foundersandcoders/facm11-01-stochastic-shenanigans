import { h, money } from '../ui.js';
import { api } from '../api.js';
import { art } from '../art.js';

export default async function confirmation({ params }) {
  const o = await api.order(params.id);
  const confetti = Array.from({ length: 28 }, (_, i) =>
    h('i', { class: 'confetti', style: `--x:${(i * 37) % 100}%;--d:${(i % 9) * 0.15}s;--h:${(i * 47) % 360}` }));
  const a = o.shippingAddress;

  return h('div', { class: 'page confirm', 'data-testid': 'confirmation' },
    h('div', { class: 'confetti-field', 'aria-hidden': 'true' }, confetti),
    h('header', { class: 'page-head' },
      h('p', { class: 'eyebrow' }, 'Outcome observed'),
      h('h1', { tabindex: '-1' }, 'Order drawn from the distribution.'),
      h('p', { class: 'confirm__id' }, 'Order ', h('strong', { 'data-testid': 'order-id' }, o.id)),
      h('p', { class: 'muted' }, `A receipt is on its way to ${o.email}. Probably.`)),
    h('div', { class: 'confirm__grid' },
      h('section', { class: 'summary' },
        h('h2', null, 'What you got'),
        h('ul', { class: 'mini' }, o.lines.map((l) => h('li', { 'data-testid': 'order-line' },
          h('span', { class: 'mini__art' }, art(l.glyph, l.hue), h('b', null, l.quantity)),
          h('span', { class: 'mini__t' }, l.title, h('small', null, l.variantLabel)), h('span', null, money(l.lineTotal))))),
        h('dl', { class: 'totals' },
          h('div', { class: 'totals__row' }, h('dt', null, 'Subtotal'), h('dd', null, money(o.totals.subtotal))),
          o.discount && h('div', { class: 'totals__row totals__row--good' }, h('dt', null, `Discount (${o.discount.code})`), h('dd', null, `-${money(o.totals.discount)}`)),
          h('div', { class: 'totals__row' }, h('dt', null, 'Shipping'), h('dd', null, o.totals.shipping ? money(o.totals.shipping) : 'FREE')),
          h('div', { class: 'totals__row totals__row--grand' }, h('dt', null, 'Total paid'), h('dd', { 'data-testid': 'order-total' }, money(o.totals.total))),
          h('div', { class: 'totals__row totals__row--note' }, h('dt', null, 'Includes VAT'), h('dd', { 'data-testid': 'order-vat' }, money(o.totals.vat))))),
      h('section', { class: 'summary' },
        h('h2', null, 'Where it goes'),
        h('address', null, a.name, h('br'), a.address1, h('br'), a.address2 && [a.address2, h('br')], a.city, h('br'), a.county && [a.county, h('br')], a.postcode),
        h('p', { class: 'muted' }, `${o.shippingMethod === 'express' ? 'Express' : 'Standard'} delivery · card ending ${o.paymentLast4}`),
        h('a', { class: 'btn', href: '#/collections/all' }, 'Keep sampling'))),
  );
}
