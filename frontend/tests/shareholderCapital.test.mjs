import test from 'node:test';
import assert from 'node:assert/strict';
import {
  calculateShareCapital,
  formatRupees,
  isPositiveShareValue,
  isPositiveWholeNumber,
} from '../src/utils/shareholderCapital.js';

test('capital is share count multiplied by share value with exact paise', () => {
  assert.equal(calculateShareCapital(10, 100), '1000.00');
  assert.equal(calculateShareCapital('3', '0.10'), '0.30');
  assert.equal(calculateShareCapital('7', '33.33'), '233.31');
  assert.equal(calculateShareCapital(1, '0.01'), '0.01');
});

test('invalid share count or value yields no capital preview', () => {
  for (const count of [0, -1, '1.5', '', null, 'abc']) {
    assert.equal(calculateShareCapital(count, 100), null, `count ${count}`);
  }
  for (const value of [0, '0.00', -5, '1.234', '', null, 'x']) {
    assert.equal(calculateShareCapital(10, value), null, `value ${value}`);
  }
});

test('capital above the Numeric(12,2) column limit is rejected', () => {
  assert.equal(calculateShareCapital(1, '9999999999.99'), '9999999999.99');
  assert.equal(calculateShareCapital(2, '9999999999.99'), null);
});

test('validators accept only positive whole counts and positive 2-decimal values', () => {
  assert.equal(isPositiveWholeNumber('12'), true);
  assert.equal(isPositiveWholeNumber('0'), false);
  assert.equal(isPositiveWholeNumber('2.0'), false);
  assert.equal(isPositiveShareValue('10.5'), true);
  assert.equal(isPositiveShareValue('0.00'), false);
});

test('rupee formatting uses Indian digit grouping and two decimals', () => {
  assert.equal(formatRupees('175500'), '₹1,75,500.00');
  assert.equal(formatRupees('12345678.5'), '₹1,23,45,678.50');
  assert.equal(formatRupees(999), '₹999.00');
  assert.equal(formatRupees(null), '₹0.00');
});
