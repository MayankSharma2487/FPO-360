// Preview helpers for the Shareholder form. The backend remains the authority
// for total share capital; these only mirror its count x value rule exactly.

const COUNT_PATTERN = /^\d+$/;
const VALUE_PATTERN = /^\d+(?:\.\d{1,2})?$/;
// shareholders.total_share_capital is Numeric(12, 2).
const MAX_CAPITAL_PAISE = 999999999999n;

export function isPositiveWholeNumber(value) {
  const text = String(value ?? '').trim();
  return COUNT_PATTERN.test(text) && BigInt(text) > 0n;
}

export function isPositiveShareValue(value) {
  const text = String(value ?? '').trim();
  return VALUE_PATTERN.test(text) && /[1-9]/.test(text);
}

function toPaise(value) {
  const [whole, fraction = ''] = String(value).trim().split('.');
  return BigInt(whole) * 100n + BigInt((fraction + '00').slice(0, 2));
}

/**
 * Returns count x value as a fixed 2-decimal string, or null when either
 * input is invalid or the result exceeds the database column limit.
 */
export function calculateShareCapital(shareCount, shareValue) {
  if (!isPositiveWholeNumber(shareCount) || !isPositiveShareValue(shareValue)) {
    return null;
  }
  const paise = BigInt(String(shareCount).trim()) * toPaise(shareValue);
  if (paise > MAX_CAPITAL_PAISE) {
    return null;
  }
  const rupees = paise / 100n;
  const remainder = (paise % 100n).toString().padStart(2, '0');
  return `${rupees}.${remainder}`;
}

/** Formats a decimal amount (string or number) as Indian-grouped rupees. */
export function formatRupees(value) {
  const text = String(value ?? '').trim();
  if (!/^-?\d+(?:\.\d+)?$/.test(text)) {
    return '₹0.00';
  }
  const negative = text.startsWith('-');
  const [whole, fraction = ''] = text.replace('-', '').split('.');
  const grouped = whole.length > 3
    ? `${whole.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ',')},${whole.slice(-3)}`
    : whole;
  const paise = (fraction + '00').slice(0, 2);
  return `${negative ? '-' : ''}₹${grouped}.${paise}`;
}
