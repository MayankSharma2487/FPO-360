import test from 'node:test';
import assert from 'node:assert/strict';
import { sourceLink } from '../src/utils/inventorySource.js';

test('ledger movements link to their source record', () => {
  assert.equal(sourceLink('PROCUREMENT', 4), '/procurement/4');
  assert.equal(sourceLink('PRODUCTION', 9), '/production?id=9');
  assert.equal(sourceLink('SALE', 3), '/sales');
  assert.equal(sourceLink('MANUAL', 1), null);
  assert.equal(sourceLink('PRODUCTION', null), null);
});
