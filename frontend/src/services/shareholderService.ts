import api from './api';

// Decimal fields arrive from the API as strings (e.g. "100.00").
export interface Shareholder {
  id: number;
  shareholder_no: string;
  share_certificate_no: string | null;
  share_count: number;
  share_value: string;
  total_share_capital: string;
  joining_date: string | null;
  is_active: boolean;
  farmer_id: number;
  organization_id: number;
  created_at: string | null;
  updated_at: string | null;
  farmer_name: string | null;
  farmer_mobile: string | null;
  farmer_code: string | null;
  farmer_is_active: boolean | null;
  village_id: number | null;
  village_name: string | null;
}

export interface ShareholderPage {
  items: Shareholder[];
  total: number;
  page: number;
  page_size: number;
}

export interface ShareholderSummary {
  total_shareholders: number;
  active_shareholders: number;
  inactive_shareholders: number;
  total_shares: number;
  total_share_capital: string;
}

export interface EligibleFarmer {
  id: number;
  farmer_code: string;
  farmer_name: string;
  mobile_number: string;
  village_id: number | null;
  village_name: string | null;
}

export interface ShareholderListParams {
  page: number;
  page_size: number;
  search?: string;
  is_active?: boolean;
  village_id?: number;
}

// Organization, shareholder number and total capital are derived on the server.
export interface ShareholderCreatePayload {
  farmer_id: number;
  share_certificate_no: string | null;
  share_count: number;
  share_value: string;
  joining_date: string;
  is_active: boolean;
}

export type ShareholderUpdatePayload = Omit<ShareholderCreatePayload, 'farmer_id'>;

export const shareholderService = {
  getShareholders: () => api.get<Shareholder[]>('/shareholders/'),
  getShareholdersPage: (params: ShareholderListParams) =>
    api.get<ShareholderPage>('/shareholders/paginated', { params }),
  getSummary: () => api.get<ShareholderSummary>('/shareholders/summary'),
  getEligibleFarmers: () => api.get<EligibleFarmer[]>('/shareholders/eligible-farmers'),
  getShareholder: (id: number) => api.get<Shareholder>(`/shareholders/${id}`),
  createShareholder: (data: ShareholderCreatePayload) => api.post<Shareholder>('/shareholders/', data),
  updateShareholder: (id: number, data: ShareholderUpdatePayload) =>
    api.put<Shareholder>(`/shareholders/${id}`, data),
  toggleStatus: (id: number, isActive: boolean) =>
    api.patch<Shareholder>(`/shareholders/${id}/status`, null, { params: { is_active: isActive } }),
};
