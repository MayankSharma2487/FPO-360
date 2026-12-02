import test from 'node:test';
import assert from 'node:assert/strict';
import {
  formatINRCurrency,
  formatProcurementQuantity,
  toKilograms,
} from '../src/utils/dashboardFormatting.js';

test('formats procurement value in Indian grouping with the rupee symbol', () => {
  assert.equal(formatINRCurrency(175500), '\u20B91,75,500');
  assert.equal(formatINRCurrency(175500.5), '\u20B91,75,500.5');
  assert.equal(formatINRCurrency(null), '\u20B90');
  assert.equal(formatINRCurrency(Number.NaN), '\u20B90');
});

test('converts mixed procurement units through canonical kilograms', () => {
  const records = [
    { quantity: 5, unit: 'QT' },
    { quantity: 2, unit: 'MT' },
    { quantity: 150, unit: 'KG' },
  ];
  const totalKilograms = records.reduce(
    (total, record) => total + toKilograms(record.quantity, record.unit),
    0,
  );

  assert.equal(totalKilograms, 2650);
  assert.equal(formatProcurementQuantity(totalKilograms, 'KG'), '2,650.00 KG');
  assert.equal(formatProcurementQuantity(totalKilograms, 'QT'), '26.50 QT');
  assert.equal(formatProcurementQuantity(totalKilograms, 'MT'), '2.65 MT');
});

test('formats empty and zero procurement totals as zero in the selected unit', () => {
  assert.equal(formatProcurementQuantity(0, 'KG'), '0.00 KG');
  assert.equal(formatProcurementQuantity(null, 'QT'), '0.00 QT');
  assert.equal(formatProcurementQuantity(Number.NaN, 'MT'), '0.00 MT');
});
