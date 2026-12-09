// Maps an inventory ledger movement to the page of the record that caused it.
// Returns null when the source has no viewable page (e.g. manual adjustments).
export function sourceLink(referenceType, referenceId) {
  if (referenceId == null) return null;
  switch (referenceType) {
    case 'PROCUREMENT': return `/procurement/${referenceId}`;
    case 'PRODUCTION': return `/production?id=${referenceId}`;
    case 'SALE': return '/sales';
    default: return null;
  }
}
