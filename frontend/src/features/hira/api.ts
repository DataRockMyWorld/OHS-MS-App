import apiClient from '@/lib/axios';
import type { Area, Hazard, HazardDetail, HiraReview, HiraSummary, ValidationAction } from './types';

type Params = Record<string, string | undefined>;
const clean = (p?: Params) => Object.fromEntries(Object.entries(p ?? {}).filter(([, v]) => v));

export const hiraApi = {
  areas: () => apiClient.get<Area[]>('/hira/assessments/').then((r) => r.data),
  saveArea: (id: string | undefined, data: Partial<Area>) =>
    (id ? apiClient.patch<Area>(`/hira/assessments/${id}/`, data) : apiClient.post<Area>('/hira/assessments/', data)).then((r) => r.data),
  hazards: (params?: Params) => apiClient.get<Hazard[]>('/hira/hazards/', { params: clean(params) }).then((r) => r.data),
  hazard: (id: string) => apiClient.get<HazardDetail>(`/hira/hazards/${id}/`).then((r) => r.data),
  save: (id: string | undefined, data: Record<string, unknown>) =>
    (id ? apiClient.patch<Hazard>(`/hira/hazards/${id}/`, data) : apiClient.post<Hazard>('/hira/hazards/', data)).then((r) => r.data),
  remove: (id: string) => apiClient.delete(`/hira/hazards/${id}/`),
  verify: (id: string, data: { evidence: string; verified_on: string }) =>
    apiClient.post<HazardDetail>(`/hira/hazards/${id}/verify/`, data).then((r) => r.data),
  summary: (assessment?: string) =>
    apiClient.get<HiraSummary>('/hira/summary/', { params: clean({ assessment }) }).then((r) => r.data),
  reviews: () => apiClient.get<HiraReview[]>('/hira/reviews/').then((r) => r.data),
  validation: () => apiClient.get<ValidationAction[]>('/hira/validation/').then((r) => r.data),
  saveValidation: (id: string | undefined, data: Partial<ValidationAction>) =>
    (id ? apiClient.patch<ValidationAction>(`/hira/validation/${id}/`, data)
      : apiClient.post<ValidationAction>('/hira/validation/', data)).then((r) => r.data),
  addReview: (data: Record<string, unknown>) => apiClient.post<HiraReview>('/hira/reviews/', data).then((r) => r.data),
};
