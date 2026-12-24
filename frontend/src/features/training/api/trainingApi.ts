import apiClient from '@/lib/axios';
import type {
  Authorization, Employee, ImportResult, InviteResult, Matrix, Overview, Profile, RecordDetail, Requirement,
  SessionDetail, SessionSummary, Task, EmployeeStub,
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

  employees: () => apiClient.get<Employee[]>('/training/employees/').then((r) => r.data),
  saveEmployee: (body: Record<string, unknown>, id?: string) =>
    (id ? apiClient.patch(`/training/employees/${id}/`, body) : apiClient.post(`/training/employees/`, body)).then((r) => r.data),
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

  authorizations: () =>
    apiClient.get<{ results: Authorization[]; tasks: Task[] }>('/training/authorizations/').then((r) => r.data),
  authorization: (id: string) => apiClient.get<Authorization>(`/training/authorizations/${id}/`).then((r) => r.data),
  saveAuthorization: (body: Record<string, string | null>, file: File | null, id?: string) => {
    const data = file ? form({ ...body, file }) : body;
    return (id ? apiClient.patch<Authorization>(`/training/authorizations/${id}/`, data, file ? multipart : undefined)
      : apiClient.post<Authorization>('/training/authorizations/', data, file ? multipart : undefined)).then((r) => r.data);
  },
  authorizationFile: (id: string) =>
    apiClient.get<Blob>(`/training/authorizations/${id}/file/`, { responseType: 'blob' }).then((r) => r.data),

  sessions: (params?: { year?: number | string; status?: string }) =>
    apiClient.get<{ results: SessionSummary[]; count: number; years: number[] }>('/training/sessions/', { params }).then((r) => r.data),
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
    apiClient.get<EmployeeStub[]>('/training/sessions/gap-candidates/', { params: { requirement } }).then((r) => r.data),

  importWorkbook: (file: File, apply: boolean) =>
    apiClient.post<ImportResult>('/training/workbook/import/', form({ file, apply: apply ? '1' : '0' }), multipart).then((r) => r.data),
  exportWorkbook: (which: '720-004' | '720-009') =>
    apiClient.get<Blob>('/training/workbook/export/', { params: { file: which }, responseType: 'blob' }).then((r) => r.data),
};
