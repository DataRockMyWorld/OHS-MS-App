import apiClient from '@/lib/axios';
import type { InputDefinition, InputRow, Narrative, ReportListRow, ReportMonth, SnapshotSummary } from '../types';

const base = (month: string) => `/monthly-reports/${month}/`;

export const monthlyReportsApi = {
  list: () => apiClient.get<ReportListRow[]>('/monthly-reports/').then((r) => r.data),
  get: (month: string) => apiClient.get<ReportMonth>(base(month)).then((r) => r.data),
  start: (month: string) => apiClient.post('/monthly-reports/', { month }).then((r) => r.data),
  saveNarrative: (month: string, body: Partial<Narrative>) => apiClient.patch(base(month), body).then((r) => r.data),
  saveInput: (month: string, body: { definition: string; value: string | null; not_applicable: boolean; na_reason: string }) =>
    apiClient.post<InputRow[]>(`${base(month)}inputs/`, body).then((r) => r.data),
  draftSummary: (month: string) =>
    apiClient.get<{ text: string }>(`${base(month)}draft-summary/`).then((r) => r.data.text),
  approve: (month: string) => apiClient.post<SnapshotSummary>(`${base(month)}approve/`).then((r) => r.data),
  correct: (month: string, reason: string) => apiClient.post(`${base(month)}correct/`, { reason }).then((r) => r.data),
  retryPdf: (month: string, revision: number) =>
    apiClient.post<SnapshotSummary>(`${base(month)}snapshots/${revision}/retry-pdf/`).then((r) => r.data),
  /** PDFs are fetched with the session; storage links are never handed out. */
  previewPdf: (month: string) =>
    apiClient.get<Blob>(`${base(month)}preview-pdf/`, { responseType: 'blob', timeout: 120_000 }).then((r) => r.data),
  snapshotPdf: (month: string, revision: number) =>
    apiClient.get<Blob>(`${base(month)}snapshots/${revision}/pdf/`, { responseType: 'blob', timeout: 120_000 })
      .then((r) => r.data),
  inputDefinitions: () => apiClient.get<InputDefinition[]>('/report-inputs/').then((r) => r.data),
  saveInputDefinition: (body: Partial<InputDefinition>, id?: string) =>
    (id ? apiClient.patch<InputDefinition>(`/report-inputs/${id}/`, body) : apiClient.post<InputDefinition>('/report-inputs/', body))
      .then((r) => r.data),
};
