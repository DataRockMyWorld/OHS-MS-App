import apiClient from '@/lib/axios';
import type {
  AiRequest, Decision, LegalReview, LegalSummary, Renewal, Requirement, RequirementDetail, Source,
} from './types';

type Params = Record<string, string | string[] | undefined>;
const clean = (p?: Params) => Object.fromEntries(Object.entries(p ?? {}).filter(([, v]) => (Array.isArray(v) ? v.length : v)));

/** One table of the register: list, read, create / update, delete. */
function table<T, D = T>(path: string) {
  return {
    list: (params?: Params) => apiClient.get<T[]>(`/legal/${path}/`, { params: clean(params) }).then((r) => r.data),
    get: (id: string) => apiClient.get<D>(`/legal/${path}/${id}/`).then((r) => r.data),
    save: (id: string | undefined, data: Record<string, unknown>) =>
      (id ? apiClient.patch<T>(`/legal/${path}/${id}/`, data) : apiClient.post<T>(`/legal/${path}/`, data)).then((r) => r.data),
    remove: (id: string) => apiClient.delete(`/legal/${path}/${id}/`),
  };
}

export const legalApi = {
  requirements: table<Requirement, RequirementDetail>('requirements'),
  sources: table<Source>('sources'),
  renewals: table<Renewal>('renewals'),
  decisions: table<Decision>('decisions'),
  evaluate: (id: string, data: Record<string, unknown>) =>
    apiClient.post<RequirementDetail>(`/legal/requirements/${id}/evaluate/`, data).then((r) => r.data),
  summary: () => apiClient.get<LegalSummary>('/legal/summary/').then((r) => r.data),
  reviews: () => apiClient.get<LegalReview[]>('/legal/reviews/').then((r) => r.data),
  addReview: (data: Record<string, unknown>) => apiClient.post<LegalReview>('/legal/reviews/', data).then((r) => r.data),
  ai: {
    list: (kind: 'ask' | 'update') => apiClient.get<AiRequest[]>('/legal/ai/', { params: { kind } }).then((r) => r.data),
    get: (id: string) => apiClient.get<AiRequest>(`/legal/ai/${id}/`).then((r) => r.data),
    start: (data: { kind: 'ask' | 'update'; prompt: string; source_note?: string }) =>
      apiClient.post<AiRequest>('/legal/ai/', data).then((r) => r.data),
    accept: (id: string, index: number, edits?: Record<string, string>) =>
      apiClient.post<AiRequest>(`/legal/ai/${id}/accept/`, { index, edits }).then((r) => r.data),
  },
};
