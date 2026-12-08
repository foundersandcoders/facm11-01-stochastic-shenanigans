// All money in the system is integer cents. Never floats.

export function formatMoney(cents) {
  if (!Number.isInteger(cents)) throw new TypeError('money must be integer cents');
  const sign = cents < 0 ? '-' : '';
  const abs = Math.abs(cents);
  const pounds = Math.floor(abs / 100).toLocaleString('en-GB');
  return `${sign}£${pounds}.${String(abs % 100).padStart(2, '0')}`;
}
