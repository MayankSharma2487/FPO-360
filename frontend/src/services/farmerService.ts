import api from './api';

export const farmerService = {
  getFarmers: () => api.get('/farmers/'),
  getFarmersPage: (params: Record<string, unknown>) => api.get('/farmers/paginated', { params }),
  getFarmer: (id: number) => api.get(`/farmers/${id}`),
  createFarmer: (data: any) => api.post('/farmers/', data),
  updateFarmer: (id: number, data: any) => api.put(`/farmers/${id}`, data),
  toggleStatus: (id: number, isActive: boolean) => 
    api.patch(`/farmers/${id}/status?is_active=${isActive}`),
};
