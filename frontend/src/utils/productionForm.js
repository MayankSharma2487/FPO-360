const DECIMAL = /^\d+(?:\.\d{1,6})?$/;

function positive(value) {
  return DECIMAL.test(String(value ?? '')) && /[1-9]/.test(String(value));
}

function nonNegative(value) {
  return DECIMAL.test(String(value ?? ''));
}

// Client-side checks that mirror the server rules; the server remains authoritative.
// Returns a map of field -> message; an empty object means the form may be submitted.
export function validateProductionForm(form) {
  const errors = {};
  if (!form.production_date) errors.production_date = 'Date is required';
  if (!form.finished_item_id) errors.finished_item_id = 'Select the output product';
  if (!positive(form.output_quantity)) errors.output_quantity = 'Enter a positive quantity (max 6 decimals)';
  if (!nonNegative(form.wastage_quantity)) errors.wastage_quantity = 'Wastage is required; enter 0 if none';
  else if (/[1-9]/.test(String(form.wastage_quantity)) && !String(form.wastage_reason ?? '').trim()) {
    errors.wastage_reason = 'A reason is required when wastage is greater than 0';
  }
  const inputs = form.inputs ?? [];
  if (!inputs.length) errors.inputs = 'Add at least one input';
  inputs.forEach((line, index) => {
    if (!line.item_id) errors[`inputs.${index}.item_id`] = 'Select an item';
    if (!positive(line.quantity)) errors[`inputs.${index}.quantity`] = 'Enter a positive quantity';
  });
  const ids = inputs.map(line => line.item_id).filter(Boolean);
  if (new Set(ids).size !== ids.length) errors.inputs = 'Use one row per input item';
  if (form.kind === 'PACKING' && form.inputs?.[0]?.item_id && form.inputs[0].item_id === form.finished_item_id) {
    errors.finished_item_id = 'Packed product must differ from the bulk product';
  }
  return errors;
}
