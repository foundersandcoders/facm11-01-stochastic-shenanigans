const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const ZIP_RE = /^\d{5}(-\d{4})?$/;
const STATE_RE = /^[A-Za-z]{2}$/;

/** Luhn checksum for card numbers. */
export function luhnValid(digits) {
  if (!/^\d{12,19}$/.test(digits)) return false;
  let sum = 0;
  let double = false;
  for (let i = digits.length - 1; i >= 0; i--) {
    let n = Number(digits[i]);
    if (double) {
      n *= 2;
      if (n > 9) n -= 9;
    }
    sum += n;
    double = !double;
  }
  return sum % 10 === 0;
}

/** Expiry in MM/YY; valid through the last day of the stated month. */
export function expiryValid(value, now = new Date()) {
  const m = /^(\d{2})\/(\d{2})$/.exec(String(value ?? ''));
  if (!m) return false;
  const month = Number(m[1]);
  const year = 2000 + Number(m[2]);
  if (month < 1 || month > 12) return false;
  const endOfMonth = new Date(Date.UTC(year, month, 1));
  return endOfMonth > now;
}

const str = (v) => (typeof v === 'string' ? v.trim() : '');

/** Returns an object of field -> message. Empty object means valid. */
export function validateCheckout(body, now = new Date()) {
  const errors = {};
  const { contact, shipping, payment } = body ?? {};

  if (!EMAIL_RE.test(str(contact?.email))) errors['contact.email'] = 'Enter a valid email address.';

  if (!str(shipping?.name)) errors['shipping.name'] = 'Enter your full name.';
  if (!str(shipping?.address1)) errors['shipping.address1'] = 'Enter your street address.';
  if (!str(shipping?.city)) errors['shipping.city'] = 'Enter your city.';
  if (!STATE_RE.test(str(shipping?.state))) errors['shipping.state'] = 'Use a 2-letter state code.';
  if (!ZIP_RE.test(str(shipping?.zip))) errors['shipping.zip'] = 'Enter a valid ZIP code.';

  const card = str(payment?.cardNumber).replace(/[\s-]/g, '');
  if (!luhnValid(card)) errors['payment.cardNumber'] = 'Enter a valid card number.';
  if (!expiryValid(str(payment?.expiry), now)) errors['payment.expiry'] = 'Enter a future expiry (MM/YY).';
  if (!/^\d{3,4}$/.test(str(payment?.cvc))) errors['payment.cvc'] = 'Enter the 3 or 4 digit security code.';

  return errors;
}
