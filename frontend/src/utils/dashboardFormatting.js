const KILOGRAMS_PER_UNIT = Object.freeze({
  KG: 1,
  QT: 100,
  MT: 1000,
});

export const PROCUREMENT_DISPLAY_UNITS = Object.freeze([
  { value: 'KG', label: 'KG' },
  { value: 'QT', label: 'Quintal' },
  { value: 'MT', label: 'Metric Ton' },
]);

function finiteNumber(value) {
  const number = Number(value ?? 0);
  return Number.isFinite(number) ? number : 0;
}

export function toKilograms(quantity, unit) {
  const factor = KILOGRAMS_PER_UNIT[unit];
  if (!factor) throw new RangeError(`Unsupported procurement unit: ${unit}`);
  return finiteNumber(quantity) * factor;
}

export function formatProcurementQuantity(totalKilograms, unit) {
  const factor = KILOGRAMS_PER_UNIT[unit];
  if (!factor) throw new RangeError(`Unsupported procurement unit: ${unit}`);
  const formatted = new Intl.NumberFormat('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(finiteNumber(totalKilograms) / factor);
  return `${formatted} ${unit}`;
}

export function formatINRCurrency(value) {
  const formatted = new Intl.NumberFormat('en-IN', {
    maximumFractionDigits: 2,
  }).format(finiteNumber(value));
  return `\u20B9${formatted}`;
}
