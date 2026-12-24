import apiClient from '@/lib/axios';
import type {
  Authorization, Employee, EmployeeStub, InviteResult, Login, Matrix, Overview, Profile, RecordDetail, Requirement,
  SessionDetail, SessionSummary,
} from '../types';

function form(fields: Record<string, string | Blob | null | undefined>): FormData {
  const data = new FormData();
  Object.entries(fields).forEach(([k, v]) => { if (v !== undefined && v !== null) data.append(k, v); });
  return data;
}

const record = (employeeId: string, reqId: string) => `/training/employees/${employeeId}/requirements/${reqId}/`;
const multipart = { headers: { 'Content-Type': 'multipart/form-data' } };

export const trainingApi = {
  overview: () => apiClient.get<Overview>('/training/overview/').then((r) => r.data),
  matrix: () => apiClient.get<Matrix>('/training/matrix/').then((r) => r.data),

  requirements: () =>
    apiClient.get<{ requirements: Requirement[]; roles: { id: string; name: string }[] }>('/training/requirements/').then((r) => r.data),
  saveRequirement: (body: Partial<Requirement>, id?: string) =>
    (id ? apiClient.patch<Requirement>(`/training/requirements/${id}/`, body) : apiClient.post<Requirement>('/training/requirements/', body))
      .then((r) => r.data),
  /** Deleted when nothing was recorded against it, otherwise retired. */
  removeRequirement: (id: string) =>
    apiClient.delete<{ result: 'deleted' | 'retired' }>(`/training/requirements/${id}/`).then((r) => r.data),

  employees: () => apiClient.get<Employee[]>('/training/employees/').then((r) => r.data),
  saveEmployee: (body: Record<string, unknown>, id?: string) =>
    (id ? apiClient.patch(`/training/employees/${id}/`, body) : apiClient.post(`/training/employees/`, body)).then((r) => r.data),
  removeEmployee: (id: string) =>
    apiClient.delete<{ result: 'deleted' | 'retired' }>(`/training/employees/${id}/`).then((r) => r.data),
  /** Members with a login not yet linked to an employee. */
  logins: () => apiClient.get<Login[]>('/training/employees/logins/').then((r) => r.data),
  profile: (id: string) => apiClient.get<Profile>(`/training/employees/${id}/profile/`).then((r) => r.data),
  me: () => apiClient.get<Profile>('/training/me/').then((r) => r.data),
  invite: (id: string, email: string) =>
    apiClient.post<Profile & InviteResult>(`/training/employees/${id}/invite/`, { email }).then((r) => r.data),
  resend: (id: string) => apiClient.post<InviteResult>(`/training/employees/${id}/resend/`).then((r) => r.data),

  record: (employeeId: string, reqId: string) => apiClient.get<RecordDetail>(record(employeeId, reqId)).then((r) => r.data),
  /** completion | assessment | restrictions | applicability; a file goes as multipart. */
  step: (employeeId: string, reqId: string, step: string, fields: Record<string, string | null>, file?: File | null) =>
    apiClient.post<RecordDetail>(`${record(employeeId, reqId)}${step}/`, file ? form({ ...fields, file }) : fields,
      file ? multipart : undefined).then((r) => r.data),
  evidence: (eventId: string) =>
    apiClient.get<Blob>(`/training/evidence/${eventId}/`, { responseType: 'blob' }).then((r) => r.data),

  /** Blank optional fields (review date, restrictions) are left out rather than sent empty. */
  authorize: (fields: Record<string, string>, file: File | null) => {
    const body = Object.fromEntries(Object.entries(fields).filter(([, v]) => v !== ''));
    return apiClient.post<Authorization>('/training/authorizations/', file ? form({ ...body, file }) : body,
      file ? multipart : undefined).then((r) => r.data);
  },
  authorizationFile: (id: string) =>
    apiClient.get<Blob>(`/training/authorizations/${id}/file/`, { responseType: 'blob' }).then((r) => r.data),

  sessions: (params?: { year?: number | string; status?: string }) =>
    apiClient.get<{ results: SessionSummary[]; count: number; years: number[] }>('/training/sessions/', { params }).then((r) => r.data),
  session: (id: string) => apiClient.get<SessionDetail>(`/training/sessions/${id}/`).then((r) => r.data),
  createSession: (body: Record<string, unknown>) => apiClient.post<SessionDetail>('/training/sessions/', body).then((r) => r.data),
  updateSession: (id: string, body: Record<string, unknown>) =>
    apiClient.patch<SessionDetail>(`/training/sessions/${id}/`, body).then((r) => r.data),
  removeSession: (id: string) => apiClient.delete(`/training/sessions/${id}/`).then((r) => r.data),
  markHeld: (id: string, body: { actual_date: string; follow_up_date: string; attendance: Record<string, string> }) =>
    apiClient.post<SessionDetail>(`/training/sessions/${id}/held/`, body).then((r) => r.data),
  cancelSession: (id: string, reason: string) =>
    apiClient.post<SessionDetail>(`/training/sessions/${id}/cancel/`, { reason }).then((r) => r.data),
  effectiveness: (id: string, body: { result: string; note: string; evaluated_on: string }) =>
    apiClient.post<SessionDetail>(`/training/sessions/${id}/effectiveness/`, body).then((r) => r.data),
  gapCandidates: (requirement: string) =>
    apiClient.get<EmployeeStub[]>('/training/sessions/gap-candidates/', { params: { requirement } }).then((r) => r.data),

  exportWorkbook: () => apiClient.get<Blob>('/training/workbook/export/', { responseType: 'blob' }).then((r) => r.data),
};
