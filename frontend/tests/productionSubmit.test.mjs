import test from 'node:test';
import assert from 'node:assert/strict';
import { createDraftAttempt, isDefinitiveRejection } from '../src/utils/productionSubmit.js';

const counter = () => { let n = 0; return () => `key-${++n}`; };
const SIG = JSON.stringify({ output_quantity: '10' });

test('two separate identical drafts get different keys', () => {
  const attempt = createDraftAttempt(counter());
  attempt.begin();
  const first = attempt.keyFor(SIG);
  attempt.created(11);
  attempt.begin();
  const second = attempt.keyFor(SIG);
  assert.notEqual(first, second);
});

test('retry and double submit within one attempt reuse the key', () => {
  const attempt = createDraftAttempt(counter());
  attempt.begin();
  const first = attempt.keyFor(SIG);
  assert.equal(attempt.keyFor(SIG), first); // double submit before any response
  attempt.createFailed(undefined); // network error / lost response
  assert.equal(attempt.keyFor(SIG), first);
  attempt.createFailed(503);
  assert.equal(attempt.keyFor(JSON.stringify({ output_quantity: '11' })), first,
    'ambiguous failure keeps the key even if the payload changed');
});

test('a definitive rejection followed by a payload edit gets a new key', () => {
  const attempt = createDraftAttempt(counter());
  attempt.begin();
  const first = attempt.keyFor(SIG);
  attempt.createFailed(400);
  assert.equal(attempt.keyFor(SIG), first, 'unchanged payload keeps the key');
  attempt.createFailed(422);
  const edited = attempt.keyFor(JSON.stringify({ output_quantity: '12' }));
  assert.notEqual(edited, first);
});

test('409 is not treated as a definitive rejection', () => {
  assert.equal(isDefinitiveRejection(409), false);
  assert.equal(isDefinitiveRejection(400), true);
  assert.equal(isDefinitiveRejection(500), false);
  assert.equal(isDefinitiveRejection(undefined), false);
});

test('after create, save-then-post-failure retries route to the stored draft', () => {
  const attempt = createDraftAttempt(counter());
  attempt.begin();
  attempt.keyFor(SIG);
  attempt.created(42);
  assert.equal(attempt.draftId, 42);
  assert.throws(() => attempt.keyFor(SIG));
});

test('editing an existing draft never creates a key', () => {
  const attempt = createDraftAttempt(counter());
  attempt.begin(7);
  assert.equal(attempt.draftId, 7);
  assert.throws(() => attempt.keyFor(SIG));
  attempt.begin();
  assert.equal(attempt.draftId, null);
});
