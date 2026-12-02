import api from './api';

export const paymentService = {
  getPayments: () => api.get('/payments/'),
  getPaymentById: (id: number) => api.get(`/payments/${id}`),
  createPayment: (data: any, idempotencyKey?: string) => api.post('/payments/', data, idempotencyKey ? { headers: { 'Idempotency-Key': idempotencyKey } } : undefined),
  updatePayment: (id: number, data: any) => api.put(`/payments/${id}`, data),
  toggleStatus: (id: number, isActive: boolean) => api.patch(`/payments/${id}/status?is_active=${isActive}`),
  voidPayment: (id: number, void_reason: string) => api.patch(`/payments/${id}/void`, { void_reason }),
};
