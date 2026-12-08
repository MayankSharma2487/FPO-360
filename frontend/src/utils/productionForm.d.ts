export type ProductionFormInput = { item_id: number | ''; quantity: string; unit: string };
export type ProductionFormValues = {
  kind: 'PROCESSING' | 'PACKING';
  production_date: string;
  finished_item_id: number | '';
  output_quantity: string;
  wastage_quantity: string;
  wastage_reason?: string;
  inputs: ProductionFormInput[];
};
export function validateProductionForm(form: ProductionFormValues): Record<string, string>;
