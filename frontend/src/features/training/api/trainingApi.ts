import apiClient from '@/lib/axios';
import type {
  Attention, Matrix, RecordDetail, Requirement, SessionDetail, SessionSummary, WorkerProfile, Person,
} from '../types';

interface Paginated<T> { count: number; results: T[] }

function form(fields: Record<string, string | Blob | null | undefined>): FormData {
  const data = new FormData();
  Object.entries(fields).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') data.append(k, v); });
  return data;
}

const record = (userId: string, reqId: string) => `/training/workers/${userId}/requirements/${reqId}/`;

export const trainingApi = {
  requirements: () => apiClient.get<Requirement[]>('/training/requirements/').then((r) => r.data),
  saveRequirement: (body: Partial<Requirement>, id?: string) =>
    (id ? apiClient.patch<Requirement>(`/training/requirements/${id}/`, body) : apiClient.post<Requirement>('/training/requirements/', body))
      .then((r) => r.data),
  addStarter: () => apiClient.post<{ created: number }>('/training/requirements/starter/').then((r) => r.data),
  matrix: (jobRole: string) => apiClient.get<Matrix>('/training/matrix/', { params: { job_role: jobRole } }).then((r) => r.data),
  attention: () => apiClient.get<Attention>('/training/attention/').then((r) => r.data),
  worker: (userId: string) => apiClient.get<WorkerProfile>(`/training/workers/${userId}/`).then((r) => r.data),
  record: (userId: string, reqId: string) => apiClient.get<RecordDetail>(record(userId, reqId)).then((r) => r.data),
  /** completion | assessment | authorize | revoke | restrictions | applicability; a file goes as multipart. */
  step: (userId: string, reqId: string, step: string, fields: Record<string, string | null>, file?: File | null) =>
    apiClient.post<RecordDetail>(`${record(userId, reqId)}${step}/`, file ? form({ ...fields, file }) : fields,
      file ? { headers: { 'Content-Type': 'multipart/form-data' } } : undefined).then((r) => r.data),
  evidence: (eventId: string) =>
    apiClient.get<Blob>(`/training/evidence/${eventId}/`, { responseType: 'blob' }).then((r) => r.data),

  sessions: (params?: { status?: string; page?: number }) =>
    apiClient.get<Paginated<SessionSummary>>('/training/sessions/', { params }).then((r) => r.data),
  session: (id: string) => apiClient.get<SessionDetail>(`/training/sessions/${id}/`).then((r) => r.data),
  createSession: (body: Record<string, unknown>) => apiClient.post<SessionDetail>('/training/sessions/', body).then((r) => r.data),
  updateSession: (id: string, body: Record<string, unknown>) =>
    apiClient.patch<SessionDetail>(`/training/sessions/${id}/`, body).then((r) => r.data),
  markHeld: (id: string, body: { actual_date: string; follow_up_date: string; attendance: Record<string, string> }) =>
    apiClient.post<SessionDetail>(`/training/sessions/${id}/held/`, body).then((r) => r.data),
  cancelSession: (id: string, reason: string) =>
    apiClient.post<SessionDetail>(`/training/sessions/${id}/cancel/`, { reason }).then((r) => r.data),
  effectiveness: (id: string, body: { result: string; note: string; evaluated_on: string }) =>
    apiClient.post<SessionDetail>(`/training/sessions/${id}/effectiveness/`, body).then((r) => r.data),
  gapCandidates: (requirement: string) =>
    apiClient.get<Person[]>('/training/sessions/gap-candidates/', { params: { requirement } }).then((r) => r.data),
};
