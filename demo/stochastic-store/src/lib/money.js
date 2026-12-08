// All money in the system is integer pence (GBP). Never floats.

const GBP = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP' });
const GBP_WHOLE = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP', trailingZeroDisplay: 'stripIfInteger' });

/** £1,234.56. With { whole: true }, whole pounds drop the pence: £30 rather than £30.00. */
export function formatMoney(pence, { whole = false } = {}) {
  if (!Number.isInteger(pence)) throw new TypeError('money must be integer pence');
  return (whole ? GBP_WHOLE : GBP).format(pence / 100);
}
