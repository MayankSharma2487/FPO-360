// Idempotency-key bookkeeping for one "New draft" form session.
//
// Each time the form is opened for a new record a fresh attempt begins, so two
// separate but identical drafts get different keys and become two records.
// Within one attempt a retry or double submit reuses the same key, so a lost
// response cannot create a duplicate. Once the server returns the draft id,
// further saves are updates of that draft (including "save succeeded, post
// failed" retries).
//
// The key is replaced only when the previous create was definitively rejected
// by the server (a 4xx other than 409, so nothing was stored) and the payload
// has since changed. After an ambiguous failure (network error, timeout, 5xx)
// the same key is kept: if the first request did land, the server either
// replays it or answers 409, never a silent duplicate.

const REJECTED = 'rejected';
const AMBIGUOUS = 'ambiguous';

export function isDefinitiveRejection(status) {
  return typeof status === 'number' && status >= 400 && status < 500 && status !== 409;
}

export function createDraftAttempt(generateKey) {
  let key = null;
  let signature = null;
  let lastFailure = null;
  let draftId = null;

  return {
    begin(existingDraftId = null) {
      key = null; signature = null; lastFailure = null;
      draftId = existingDraftId ?? null;
    },
    keyFor(payloadSignature) {
      if (draftId !== null) throw new Error('Draft already created; update it instead of creating another.');
      if (key === null || (lastFailure === REJECTED && payloadSignature !== signature)) {
        key = generateKey();
      }
      signature = payloadSignature;
      lastFailure = null;
      return key;
    },
    created(id) {
      draftId = id; key = null; signature = null; lastFailure = null;
    },
    createFailed(status) {
      lastFailure = isDefinitiveRejection(status) ? REJECTED : AMBIGUOUS;
    },
    get draftId() { return draftId; },
  };
}
