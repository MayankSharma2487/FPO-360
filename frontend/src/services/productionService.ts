import api from './api';

export type ProductionKind = 'PROCESSING' | 'PACKING';
export type ProductionStatus = 'DRAFT' | 'POSTED' | 'CANCELLED' | 'REVERSED';

export type ProductionInput = {
  item_id: number;
  quantity: string;
  unit: string;
};

export type ProductionCreate = {
  production_date: string;
  finished_item_id: number;
  output_quantity: string;
  output_unit: string;
  inputs: ProductionInput[];
  wastage_quantity: string;
  wastage_unit: string;
  notes?: string;
};

export type ProductionDraftPayload = ProductionCreate & {
  kind: ProductionKind;
  wastage_reason?: string;
  source_production_id?: number | null;
};

export type ProductionListParams = {
  page?: number;
  page_size?: number;
  kind?: ProductionKind;
  status?: ProductionStatus | '';
  date_from?: string;
  date_to?: string;
  search?: string;
};

export type ProductionRecord = {
  id: number;
  reference_no: string;
  kind: ProductionKind;
  production_date: string;
  finished_item_id: number;
  finished_item_name: string;
  output_quantity: string;
  output_unit: string;
  output_base_quantity: string;
  base_unit: string;
  wastage_quantity: string;
  wastage_unit: string;
  wastage_base_quantity: string;
  wastage_reason?: string | null;
  total_input_consumption: { quantity: string; unit: string }[];
  inputs: { id: number; item_id: number; item_name: string; item_type: string; quantity: string; unit: string; base_quantity: string; base_unit: string }[];
  status: ProductionStatus;
  notes?: string | null;
  source_production_id?: number | null;
  source_reference_no?: string | null;
  created_by?: number | null;
  created_at: string;
  posted_at?: string | null;
  posted_by?: number | null;
  cancelled_at?: string | null;
  cancelled_by?: number | null;
  reversed_at?: string | null;
  reversed_by?: number | null;
  reversal_reason?: string | null;
  linked_packing?: { id: number; reference_no: string; status: string; production_date: string; output_quantity: string; output_unit: string; finished_item_name: string }[] | null;
  movements?: { id: number; item_id: number; item_name: string; transaction_type: 'IN' | 'OUT'; quantity: string; reverses_id?: number | null; created_at: string }[] | null;
};

export type PaginatedProduction = { items: ProductionRecord[]; total: number; page: number; page_size: number };

export const productionService = {
  list: () => api.get<any[]>('/production/'),
  get: (id: number) => api.get<ProductionRecord>(`/production/${id}`),
  paginated: (params: ProductionListParams) => {
    const clean = Object.fromEntries(Object.entries(params).filter(([, value]) => value !== '' && value != null));
    return api.get<PaginatedProduction>('/production/paginated', { params: clean });
  },
  createDraft: (payload: ProductionDraftPayload, key: string) =>
    api.post<ProductionRecord>('/production/drafts', payload, { headers: { 'Idempotency-Key': key } }),
  updateDraft: (id: number, payload: ProductionDraftPayload) => api.put<ProductionRecord>(`/production/${id}`, payload),
  post: (id: number) => api.post<ProductionRecord>(`/production/${id}/post`),
  cancel: (id: number) => api.post<ProductionRecord>(`/production/${id}/cancel`),
  reverse: (id: number, reason: string) => api.post<ProductionRecord>(`/production/${id}/reverse`, { reason }),
};
