import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { documentsApi, type DocumentFilters } from '../api/documentsApi';

export const docKeys = {
  all: ['documents'] as const,
  list: (params: DocumentFilters) => ['documents', 'list', params] as const,
  detail: (id: string) => ['documents', 'detail', id] as const,
  attention: ['documents', 'attention'] as const,
  settings: ['documents', 'settings'] as const,
  changeRequests: (params: object) => ['document-change-requests', params] as const,
  recordClasses: ['record-classes'] as const,
  records: (params: object) => ['records', params] as const,
};

export function useDocuments(params: DocumentFilters) {
  return useQuery({ queryKey: docKeys.list(params), queryFn: () => documentsApi.list(params) });
}

export function useDocument(id: string) {
  return useQuery({ queryKey: docKeys.detail(id), queryFn: () => documentsApi.get(id), enabled: Boolean(id) });
}

export function useDocumentAttention(enabled: boolean) {
  return useQuery({ queryKey: docKeys.attention, queryFn: documentsApi.attention, enabled, staleTime: 60_000 });
}

export function useDocumentSettings(enabled: boolean) {
  return useQuery({ queryKey: docKeys.settings, queryFn: documentsApi.settings, enabled });
}

export function useChangeRequests(params: { status?: string; mine?: 1 }) {
  return useQuery({ queryKey: docKeys.changeRequests(params), queryFn: () => documentsApi.changeRequests(params) });
}

export function useRecordClasses(enabled = true) {
  return useQuery({ queryKey: docKeys.recordClasses, queryFn: documentsApi.recordClasses, enabled });
}

export function useRecords(params: { record_class?: string; q?: string; due_disposal?: 1; page?: number }) {
  return useQuery({ queryKey: docKeys.records(params), queryFn: () => documentsApi.records(params) });
}

/** Any register change: refresh documents, attention counts and change requests. */
export function useDocumentMutation<A, R>(call: (arg: A) => Promise<R>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: call,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: docKeys.all });
      void qc.invalidateQueries({ queryKey: ['document-change-requests'] });
      void qc.invalidateQueries({ queryKey: ['records'] });
      void qc.invalidateQueries({ queryKey: ['record-classes'] });
    },
  });
}
