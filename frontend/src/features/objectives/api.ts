import apiClient from '@/lib/axios';
import type { Objective, ObjectiveDetail, ObjectiveYear, PiFigure } from './types';

type Data = Record<string, unknown>;
const base = '/objectives';

export const objectivesApi = {
  years: () => apiClient.get<ObjectiveYear[]>(`${base}/years/`).then((r) => r.data),
  createYear: (year: number) => apiClient.post<ObjectiveYear>(`${base}/years/`, { year }).then((r) => r.data),
  approve: (id: string, data: Data) => apiClient.post<ObjectiveYear>(`${base}/years/${id}/approve/`, data).then((r) => r.data),
  close: (id: string, note: string) => apiClient.post<ObjectiveYear>(`${base}/years/${id}/close/`, { note }).then((r) => r.data),
  list: (year?: number) => apiClient.get<Objective[]>(`${base}/`, { params: year ? { year } : {} }).then((r) => r.data),
  get: (id: string) => apiClient.get<ObjectiveDetail>(`${base}/${id}/`).then((r) => r.data),
  save: (id: string | undefined, data: Data) =>
    (id ? apiClient.patch<ObjectiveDetail>(`${base}/${id}/`, data) : apiClient.post<ObjectiveDetail>(`${base}/`, data)).then((r) => r.data),
  remove: (id: string, reason: string) => apiClient.delete(`${base}/${id}/`, { data: { reason } }),
  /** An indicator or programme step: added under its objective, changed and removed by its own id. */
  savePart: (kind: 'indicators' | 'steps', objective: string, id: string | undefined, data: Data) =>
    (id ? apiClient.patch<ObjectiveDetail>(`${base}/${kind}/${id}/`, data)
      : apiClient.post<ObjectiveDetail>(`${base}/${objective}/${kind}/`, data)).then((r) => r.data),
  removePart: (kind: 'indicators' | 'steps', id: string, reason: string) =>
    apiClient.delete<ObjectiveDetail>(`${base}/${kind}/${id}/`, { data: { reason } }).then((r) => r.data),
  measure: (indicator: string, data: Data) =>
    apiClient.post<ObjectiveDetail>(`${base}/indicators/${indicator}/measure/`, data).then((r) => r.data),
  suggestion: (indicator: string, period: string) =>
    apiClient.get<{ figure: PiFigure | null }>(`${base}/indicators/${indicator}/suggestion/`, { params: { period } }).then((r) => r.data.figure),
  score: (objective: string, data: Data) =>
    apiClient.post<ObjectiveDetail>(`${base}/${objective}/score/`, data).then((r) => r.data),
  exportYear: (year: number) =>
    apiClient.get<Blob>('/context/export/objectives/', { params: { year }, responseType: 'blob', timeout: 120_000 }).then((r) => r.data),
};
