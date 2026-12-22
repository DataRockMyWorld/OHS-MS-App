import apiClient from '@/lib/axios';
import type {
  Attention, ChangeRequest, ContentResponse, ControlledCopy, DocContent, Distribution, DocumentDetail, DocumentListItem,
  DocumentSettings, DocumentWrite, ImportPreview, NumberSuggestion, RecordClass, RetainedRecord, Revision,
} from '../types';

interface Paginated<T> { count: number; results: T[] }

export interface DocumentFilters {
  category?: string;
  external?: '0' | '1';
  q?: string;
  state?: 'current' | 'in_preparation' | 'review_due' | 'withdrawn' | 'not_in_effect';
  for_me?: 1;
}

function form(fields: Record<string, string | Blob | null | undefined>): FormData {
  const data = new FormData();
  Object.entries(fields).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') data.append(key, value);
  });
  return data;
}

const multipart = { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 180_000 };

export const documentsApi = {
  list: (params: DocumentFilters) =>
    apiClient.get<DocumentListItem[]>('/documents/', { params }).then((r) => r.data),
  get: (id: string) => apiClient.get<DocumentDetail>(`/documents/${id}/`).then((r) => r.data),
  create: (body: DocumentWrite) => apiClient.post<DocumentDetail>('/documents/', body).then((r) => r.data),
  update: (id: string, body: Partial<DocumentWrite>) =>
    apiClient.patch<DocumentDetail>(`/documents/${id}/`, body).then((r) => r.data),
  withdraw: (id: string, reason: string) =>
    apiClient.post<DocumentDetail>(`/documents/${id}/withdraw/`, { reason }).then((r) => r.data),
  startRevision: (id: string, body: { change_summary?: string; change_type?: 'substantive' | 'editorial' }) =>
    apiClient.post<DocumentDetail>(`/documents/${id}/revisions/`, body).then((r) => r.data),
  recordReview: (id: string, body: { reviewed_on: string; reviewer_name: string; trigger: string; outcome: string; note?: string }) =>
    apiClient.post<DocumentDetail>(`/documents/${id}/reviews/`, body).then((r) => r.data),
  issueCopy: (id: string, body: {
    revision: string; medium: string; holder_name: string; location?: string; issued_on: string; replacement_arrangement: string;
  }) => apiClient.post<DocumentDetail>(`/documents/${id}/copies/`, body).then((r) => r.data),
  withdrawCopy: (copyId: string, note: string) =>
    apiClient.post<ControlledCopy>(`/controlled-copies/${copyId}/withdraw/`, { note }).then((r) => r.data),
  suggestNumber: (params: { category: string; parent?: string; clause?: string }) =>
    apiClient.get<NumberSuggestion>('/documents/suggest-number/', { params }).then((r) => r.data),
  attention: () => apiClient.get<Attention>('/documents/attention/').then((r) => r.data),
  settings: () => apiClient.get<DocumentSettings>('/document-settings/').then((r) => r.data),
  updateSettings: (body: Partial<DocumentSettings>) =>
    apiClient.patch<DocumentSettings>('/document-settings/', body).then((r) => r.data),
  logo: () => apiClient.get<Blob>('/document-settings/logo/', { responseType: 'blob' }).then((r) => r.data),
  setLogo: (file: File) =>
    apiClient.post<DocumentSettings>('/document-settings/logo/', form({ file }), multipart).then((r) => r.data),
  /** Word import: without ``apply`` it returns the preview and writes nothing. */
  previewDocx: (file: File) =>
    apiClient.post<ImportPreview>('/documents/import-docx/', form({ file }), multipart).then((r) => r.data),
  importDocx: (file: File, fields: Record<string, string>, approvedPdf: File | null) =>
    apiClient.post<DocumentDetail>('/documents/import-docx/', form({ ...fields, file, approved_pdf: approvedPdf, apply: 'true' }),
      multipart).then((r) => r.data),

  // Revisions
  updateRevision: (id: string, body: Partial<Pick<Revision,
    'change_type' | 'change_summary' | 'author_name' | 'author_role' | 'prepared_on' | 'edition' |
    'technical_reviewer_name' | 'technical_reviewer_role' | 'technical_reviewed_on'>>) =>
    apiClient.patch<Revision>(`/document-revisions/${id}/`, body).then((r) => r.data),
  upload: (id: string, kind: 'file' | 'source', file: File) =>
    apiClient.post<Revision>(`/document-revisions/${id}/upload/`, form({ kind, file }), multipart).then((r) => r.data),
  recordApproval: (id: string, fields: Record<string, string>, evidence: File | null) =>
    apiClient.post<Revision>(`/document-revisions/${id}/record-approval/`, form({ ...fields, evidence }), multipart)
      .then((r) => r.data),
  returnToDraft: (id: string, reason: string) =>
    apiClient.post<Revision>(`/document-revisions/${id}/return-to-draft/`, { reason }).then((r) => r.data),
  release: (id: string, body: { effective_date: string; valid_until?: string | null; notify: boolean }) =>
    apiClient.post<Revision>(`/document-revisions/${id}/release/`, body).then((r) => r.data),
  cancel: (id: string, reason: string) =>
    apiClient.post<Revision>(`/document-revisions/${id}/cancel/`, { reason }).then((r) => r.data),
  /** Files are fetched with the session token; links to storage are never handed out. */
  file: (id: string, kind: 'file' | 'source' | 'evidence' = 'file') =>
    apiClient.get<Blob>(`/document-revisions/${id}/file/`, { params: { kind }, responseType: 'blob', timeout: 120_000 })
      .then((r) => r.data),
  content: (id: string) =>
    apiClient.get<ContentResponse>(`/document-revisions/${id}/content/`).then((r) => r.data),
  saveContent: (id: string, content: DocContent) =>
    apiClient.put<ContentResponse>(`/document-revisions/${id}/content/`, { content }).then((r) => r.data),
  /** The PDF as it prints now (drafts carry the DRAFT mark). */
  preview: (id: string) =>
    apiClient.get<Blob>(`/document-revisions/${id}/preview/`, { responseType: 'blob', timeout: 120_000 }).then((r) => r.data),
  distribution: (id: string) =>
    apiClient.get<Distribution[]>(`/document-revisions/${id}/distribution/`).then((r) => r.data),
  recordDistribution: (id: string, body: { recipient?: string | null; recipient_name?: string; method: string; note?: string }) =>
    apiClient.post<Distribution>(`/document-revisions/${id}/distribution/`, body).then((r) => r.data),

  // Change requests
  changeRequests: (params?: { status?: string; mine?: 1 }) =>
    apiClient.get<Paginated<ChangeRequest>>('/document-change-requests/', { params }).then((r) => r.data),
  submitChangeRequest: (body: { document?: string | null; proposed_title?: string; proposed_category?: string; description: string }) =>
    apiClient.post<ChangeRequest>('/document-change-requests/', body).then((r) => r.data),
  acceptChangeRequest: (id: string, note = '') =>
    apiClient.post<ChangeRequest>(`/document-change-requests/${id}/accept/`, { note }).then((r) => r.data),
  declineChangeRequest: (id: string, reason: string) =>
    apiClient.post<ChangeRequest>(`/document-change-requests/${id}/decline/`, { reason }).then((r) => r.data),

  // Records and retention
  recordClasses: () => apiClient.get<RecordClass[]>('/record-classes/').then((r) => r.data),
  saveRecordClass: (body: Partial<RecordClass>, id?: string) =>
    (id ? apiClient.patch<RecordClass>(`/record-classes/${id}/`, body) : apiClient.post<RecordClass>('/record-classes/', body))
      .then((r) => r.data),
  records: (params?: { record_class?: string; q?: string; due_disposal?: 1; page?: number }) =>
    apiClient.get<Paginated<RetainedRecord>>('/records/', { params }).then((r) => r.data),
  createRecord: (fields: Record<string, string>, file: File) =>
    apiClient.post<RetainedRecord>('/records/', form({ ...fields, file }), multipart).then((r) => r.data),
  correctRecord: (id: string, corrects: string, note: string, file: File) =>
    apiClient.post<RetainedRecord>(`/records/${id}/correct/`, form({ corrects, note, file }), multipart).then((r) => r.data),
  disposeRecord: (id: string, body: { authorized_by: string; note: string }) =>
    apiClient.post<RetainedRecord>(`/records/${id}/dispose/`, body).then((r) => r.data),
  recordFile: (id: string, fileId: string) =>
    apiClient.get<Blob>(`/records/${id}/files/${fileId}/`, { responseType: 'blob', timeout: 120_000 }).then((r) => r.data),
};
