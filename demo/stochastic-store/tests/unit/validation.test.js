import { describe, it, expect } from 'vitest';
import { luhnValid, expiryValid, validateCheckout, normalisePostcode } from '../../src/lib/validation.js';
import { validCheckoutBody as validBody, FIXED_NOW as NOW } from '../helpers.js';

describe('luhnValid', () => {
  it.each(['4242424242424242', '5555555555554444', '378282246310005'])('accepts %s', (n) => {
    expect(luhnValid(n)).toBe(true);
  });
  it.each(['4242424242424241', '1234', 'abcd efgh ijkl mnop', '', '42424242424242424242'])('rejects %j', (n) => {
    expect(luhnValid(n)).toBe(false);
  });
});

describe('expiryValid', () => {
  it('accepts the current month (valid through month end)', () => {
    expect(expiryValid('06/26', NOW)).toBe(true);
  });
  it('rejects last month', () => {
    expect(expiryValid('05/26', NOW)).toBe(false);
  });
  it.each(['13/30', '00/30', '1/30', '12-30', '', undefined])('rejects malformed %j', (v) => {
    expect(expiryValid(v, NOW)).toBe(false);
  });
  it('defaults to the real clock', () => {
    expect(expiryValid('01/20')).toBe(false);
  });
});

describe('validateCheckout', () => {
  it('passes a fully valid body', () => {
    expect(validateCheckout(validBody(), NOW)).toEqual({});
  });

  it('reports every missing field on an empty body', () => {
    const errors = validateCheckout({}, NOW);
    expect(Object.keys(errors).sort()).toEqual([
      'contact.email',
      'payment.cardNumber',
      'payment.cvc',
      'payment.expiry',
      'shipping.address1',
      'shipping.city',
      'shipping.name',
      'shipping.postcode',
    ].sort());
  });

  it('tolerates a null body', () => {
    expect(Object.keys(validateCheckout(null, NOW)).length).toBeGreaterThan(0);
  });

  it.each([
    ['contact.email', (b) => (b.contact.email = 'not-an-email')],
    ['shipping.name', (b) => (b.shipping.name = '   ')],
    ['shipping.postcode', (b) => (b.shipping.postcode = '10001')],
    ['shipping.postcode', (b) => (b.shipping.postcode = 'SW1A 1A')],
    ['payment.cardNumber', (b) => (b.payment.cardNumber = '4242 4242 4242 4243')],
    ['payment.expiry', (b) => (b.payment.expiry = '01/20')],
    ['payment.cvc', (b) => (b.payment.cvc = '12')],
  ])('flags %s', (field, mutate) => {
    const body = validBody();
    mutate(body);
    expect(Object.keys(validateCheckout(body, NOW))).toEqual([field]);
  });

  it.each(['SW1A 1AA', 'sw1a1aa', 'M1 1AE', 'B33 8TH', 'CR2 6XH', 'DN55 1PT', 'EC1A 1BB'])('accepts the postcode %s', (postcode) => {
    const body = validBody();
    body.shipping.postcode = postcode;
    expect(validateCheckout(body, NOW)).toEqual({});
  });

  it.each([['sw1a1aa', 'SW1A 1AA'], [' m1  1ae ', 'M1 1AE'], ['B338TH', 'B33 8TH']])('normalises %j to %s', (raw, tidy) => {
    expect(normalisePostcode(raw)).toBe(tidy);
  });

  it('accepts an optional county, dashes in card numbers and 4-digit CVC', () => {
    const body = validBody();
    body.shipping.county = 'Greater London';
    body.payment.cardNumber = '4242-4242-4242-4242';
    body.payment.cvc = '1234';
    expect(validateCheckout(body, NOW)).toEqual({});
  });

  it('does not coerce non-string input', () => {
    const body = validBody();
    body.contact.email = { $ne: null };
    body.payment.cvc = 123;
    expect(Object.keys(validateCheckout(body, NOW)).sort()).toEqual(['contact.email', 'payment.cvc']);
  });
});
