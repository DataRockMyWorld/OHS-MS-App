import apiClient from '@/lib/axios';
import type {
  ContextReview, ControlledRegister, ImportBatch, Issue, MatrixData, Party, Register, RegisterControl, Risk, ScopeStatement, Summary,
  WithHistory,
} from '../types';

type Params = Record<string, string | undefined>;
const clean = (p?: Params) => Object.fromEntries(Object.entries(p ?? {}).filter(([, v]) => v));

/** One register's endpoints (issues, parties and risks behave alike). */
function register<T>(path: string) {
  return {
    list: (params?: Params) => apiClient.get<T[]>(`/context/${path}/`, { params: clean(params) }).then((r) => r.data),
    get: (id: string) => apiClient.get<WithHistory<T>>(`/context/${path}/${id}/`).then((r) => r.data),
    create: (data: Record<string, unknown>) => apiClient.post<T>(`/context/${path}/`, data).then((r) => r.data),
    update: (id: string, data: Record<string, unknown>) =>
      apiClient.patch<T>(`/context/${path}/${id}/`, data).then((r) => r.data),
    remove: (id: string) => apiClient.delete(`/context/${path}/${id}/`),
  };
}

export const contextApi = {
  issues: register<Issue>('issues'),
  parties: register<Party>('parties'),
  risks: register<Risk>('risks'),
  quarter: (id: string, data: Record<string, unknown>) =>
    apiClient.post<WithHistory<Risk>>(`/context/risks/${id}/quarter/`, data).then((r) => r.data),
  residual: (id: string, data: Record<string, unknown>) =>
    apiClient.post<WithHistory<Risk>>(`/context/risks/${id}/residual/`, data).then((r) => r.data),
  saveControl: (reg: ControlledRegister, data: Record<string, unknown>) =>
    apiClient.patch<RegisterControl>(`/context/control/${reg}/`, data).then((r) => r.data),
  summary: () => apiClient.get<Summary>('/context/summary/').then((r) => r.data),
  matrix: () => apiClient.get<MatrixData>('/context/matrix/').then((r) => r.data),
  saveMatrix: (cells: MatrixData['cells']) => apiClient.put<MatrixData>('/context/matrix/', { cells }).then((r) => r.data),
  reviews: () => apiClient.get<ContextReview[]>('/context/reviews/').then((r) => r.data),
  addReview: (data: Record<string, unknown>) => apiClient.post<ContextReview>('/context/reviews/', data).then((r) => r.data),
  scope: () => apiClient.get<ScopeStatement | null>('/context/scope/').then((r) => r.data),
  saveScope: (data: ScopeStatement) => apiClient.put<ScopeStatement>('/context/scope/', data).then((r) => r.data),
  imports: () => apiClient.get<Omit<ImportBatch, 'preview' | 'result'>[]>('/context/imports/').then((r) => r.data),
  importBatch: (id: string) => apiClient.get<ImportBatch>(`/context/imports/${id}/`).then((r) => r.data),
  upload: (file: File, createDepartments: boolean) => {
    const form = new FormData();
    form.append('file', file);
    form.append('create_departments', String(createDepartments));
    return apiClient.post<ImportBatch>('/context/imports/', form, {
      headers: { 'Content-Type': 'multipart/form-data' }, timeout: 120_000,
    }).then((r) => r.data);
  },
  repreview: (id: string, createDepartments: boolean) =>
    apiClient.post<ImportBatch>(`/context/imports/${id}/preview/`, { create_departments: createDepartments },
      { timeout: 120_000 }).then((r) => r.data),
  apply: (id: string) =>
    apiClient.post<ImportBatch>(`/context/imports/${id}/apply/`, {}, { timeout: 120_000 }).then((r) => r.data),
  discard: (id: string) => apiClient.post<ImportBatch>(`/context/imports/${id}/discard/`).then((r) => r.data),
  /** The register as a GPS workbook (blank = template). */
  exportFile: (reg: Register, blank = false) =>
    apiClient.get<Blob>(`/context/export/${reg}/`, { params: blank ? { blank: '1' } : {}, responseType: 'blob', timeout: 120_000 })
      .then((r) => r.data),
};
