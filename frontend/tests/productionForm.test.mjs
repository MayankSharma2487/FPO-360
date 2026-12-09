import test from 'node:test';
import assert from 'node:assert/strict';
import { validateProductionForm } from '../src/utils/productionForm.js';

const base = {
  kind: 'PROCESSING', production_date: '2026-12-01', finished_item_id: 3,
  output_quantity: '10', wastage_quantity: '0', wastage_reason: '',
  inputs: [{ item_id: 1, quantity: '12', unit: 'KG' }],
};

test('valid processing form has no errors; zero wastage needs no reason', () => {
  assert.deepEqual(validateProductionForm(base), {});
});

test('wastage is mandatory and a positive wastage needs a reason', () => {
  assert.ok(validateProductionForm({ ...base, wastage_quantity: '' }).wastage_quantity);
  assert.ok(validateProductionForm({ ...base, wastage_quantity: '1.5' }).wastage_reason);
  assert.deepEqual(validateProductionForm({ ...base, wastage_quantity: '1.5', wastage_reason: 'Spillage' }), {});
});

test('quantities must be positive decimals with at most 6 places', () => {
  assert.ok(validateProductionForm({ ...base, output_quantity: '0' }).output_quantity);
  assert.ok(validateProductionForm({ ...base, output_quantity: '1.1234567' }).output_quantity);
  assert.ok(validateProductionForm({ ...base, inputs: [{ item_id: 1, quantity: '-1', unit: 'KG' }] })['inputs.0.quantity']);
});

test('duplicate inputs and same bulk/packed product are rejected', () => {
  const dup = { ...base, inputs: [{ item_id: 1, quantity: '1', unit: 'KG' }, { item_id: 1, quantity: '2', unit: 'KG' }] };
  assert.ok(validateProductionForm(dup).inputs);
  const packing = { ...base, kind: 'PACKING', finished_item_id: 1 };
  assert.ok(validateProductionForm(packing).finished_item_id);
});
