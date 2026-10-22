import apiClient from '@/lib/axios';
import type {
  Issue, IssueListItem, IssueStub, League, PIListItem, PIPhoto, PISubmission, PITarget, PotentialIncident, Site,
} from '../types';

interface Paginated<T> { count: number; results: T[] }

export const observationsApi = {
  list: (params?: { status?: string; month?: string; mine?: 1; page?: number }) =>
    apiClient.get<Paginated<PIListItem>>('/potential-incidents/', { params }).then((r) => r.data),

  get: (id: string) =>
    apiClient.get<PotentialIncident>(`/potential-incidents/${id}/`).then((r) => r.data),

  /** Idempotent: a retry with the same client_submission_id returns the original (200). */
  submit: (payload: PISubmission) =>
    apiClient.post<PotentialIncident>('/potential-incidents/', payload).then((r) => r.data),

  /** Idempotent per report via client_upload_id. */
  uploadPhoto: (id: string, file: Blob, name: string, clientUploadId: string) => {
    const form = new FormData();
    form.append('file', file, name);
    form.append('client_upload_id', clientUploadId);
    return apiClient
      .post<PIPhoto>(`/potential-incidents/${id}/photos/`, form, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 120_000,
      })
      .then((r) => r.data);
  },

  accept: (id: string, body: { issue?: string | null; note?: string }) =>
    apiClient.post<PotentialIncident>(`/potential-incidents/${id}/accept/`, body).then((r) => r.data),
  reject: (id: string, reason: string) =>
    apiClient.post<PotentialIncident>(`/potential-incidents/${id}/reject/`, { reason }).then((r) => r.data),
  requestInfo: (id: string, reason: string) =>
    apiClient.post<PotentialIncident>(`/potential-incidents/${id}/request-info/`, { reason }).then((r) => r.data),
  respond: (id: string, body: { response: string; description?: string; immediate_action?: string; location_detail?: string }) =>
    apiClient.post<PotentialIncident>(`/potential-incidents/${id}/respond/`, body).then((r) => r.data),
  reopenReview: (id: string, reason: string) =>
    apiClient.post<PotentialIncident>(`/potential-incidents/${id}/reopen-review/`, { reason }).then((r) => r.data),
  possibleDuplicates: (id: string) =>
    apiClient.get<IssueStub[]>(`/potential-incidents/${id}/possible-duplicates/`).then((r) => r.data),
  counts: () =>
    apiClient.get<Record<string, number>>('/potential-incidents/counts/').then((r) => r.data),

  issues: (params?: { status?: string; page?: number }) =>
    apiClient.get<Paginated<IssueListItem>>('/issues/', { params }).then((r) => r.data),
  issue: (id: string) => apiClient.get<Issue>(`/issues/${id}/`).then((r) => r.data),
  closeIssue: (id: string, reason: string) =>
    apiClient.post<Issue>(`/issues/${id}/close/`, { reason }).then((r) => r.data),
  reopenIssue: (id: string) => apiClient.post<Issue>(`/issues/${id}/reopen/`).then((r) => r.data),

  league: (month?: string) =>
    apiClient.get<League>('/pi-league/', { params: month ? { month } : undefined }).then((r) => r.data),
  targets: () => apiClient.get<PITarget[]>('/pi-targets/').then((r) => r.data),
  scheduleTarget: (body: { job_role: string | null; monthly_target: number; effective_from: string; note?: string }) =>
    apiClient.post<PITarget>('/pi-targets/', body).then((r) => r.data),

  sites: () => apiClient.get<Site[]>('/sites/').then((r) => r.data),
};
