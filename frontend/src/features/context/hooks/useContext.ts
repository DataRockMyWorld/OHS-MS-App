import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { contextApi } from '../api/contextApi';
import type { ContextRegister, ControlledRegister, Issue, MatrixData, Party, Risk, ScopeStatement, WithHistory } from '../types';

type Params = Record<string, string | undefined>;

export const contextKeys = {
  all: ['context'] as const,
  list: (reg: ContextRegister, params?: Params) => [...contextKeys.all, reg, 'list', params ?? {}] as const,
  entry: (reg: ContextRegister, id: string) => [...contextKeys.all, reg, 'entry', id] as const,
};

type EntryOf = { issues: Issue; parties: Party; risks: Risk };

const apis = { issues: contextApi.issues, parties: contextApi.parties, risks: contextApi.risks };

export function useRegister<R extends ContextRegister>(reg: R, params?: Params, enabled = true) {
  return useQuery<EntryOf[R][]>({
    queryKey: contextKeys.list(reg, params),
    queryFn: () => apis[reg].list(params) as unknown as Promise<EntryOf[R][]>,
    enabled,
    staleTime: 30_000,
  });
}

export function useEntry<R extends ContextRegister>(reg: R, id: string | undefined) {
  return useQuery<WithHistory<EntryOf[R]>>({
    queryKey: contextKeys.entry(reg, id ?? ''),
    queryFn: () => apis[reg].get(id!) as unknown as Promise<WithHistory<EntryOf[R]>>,
    enabled: !!id,
  });
}

/** Any register write: refresh everything context (lists, summary, the overview). */
function useContextMutation<A, T>(fn: (args: A) => Promise<T>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: contextKeys.all });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });
}

export function useSaveEntry(reg: ContextRegister) {
  return useContextMutation(({ id, data }: { id?: string; data: Record<string, unknown> }): Promise<{ id: string }> =>
    id ? apis[reg].update(id, data) : apis[reg].create(data));
}

export function useDeleteEntry(reg: ContextRegister) {
  return useContextMutation((id: string) => apis[reg].remove(id));
}

export function useRecordQuarter(id: string) {
  return useContextMutation((data: Record<string, unknown>) => contextApi.quarter(id, data));
}

export function useRecordResidual(id: string) {
  return useContextMutation((data: Record<string, unknown>) => contextApi.residual(id, data));
}

export function useSaveControl(reg: ControlledRegister) {
  const qc = useQueryClient();
  const save = useContextMutation((data: Record<string, unknown>) => contextApi.saveControl(reg, data));
  return {
    ...save,
    // The HIRA and training pages read their document control from their own summaries.
    mutate: (data: Record<string, unknown>, opts?: Parameters<typeof save.mutate>[1]) => save.mutate(data, {
      ...opts, onSuccess: (...args) => { qc.invalidateQueries({ queryKey: ['hira'] }); qc.invalidateQueries({ queryKey: ['training'] }); opts?.onSuccess?.(...args); },
    }),
  };
}

export function useSummary() {
  return useQuery({ queryKey: [...contextKeys.all, 'summary'], queryFn: contextApi.summary, staleTime: 30_000 });
}

export function useMatrix() {
  return useQuery({ queryKey: [...contextKeys.all, 'matrix'], queryFn: contextApi.matrix, staleTime: 5 * 60_000 });
}

export function useSaveMatrix() {
  return useContextMutation((cells: MatrixData['cells']) => contextApi.saveMatrix(cells));
}

export function useReviews() {
  return useQuery({ queryKey: [...contextKeys.all, 'reviews'], queryFn: contextApi.reviews });
}

export function useAddReview() {
  return useContextMutation((data: Record<string, unknown>) => contextApi.addReview(data));
}

export function useScope() {
  return useQuery({ queryKey: [...contextKeys.all, 'scope'], queryFn: contextApi.scope });
}

export function useSaveScope() {
  return useContextMutation((data: ScopeStatement) => contextApi.saveScope(data));
}

export function useImports() {
  return useQuery({ queryKey: [...contextKeys.all, 'imports'], queryFn: contextApi.imports });
}

export function useUpload() {
  return useContextMutation(({ file, createDepartments }: { file: File; createDepartments: boolean }) =>
    contextApi.upload(file, createDepartments));
}

export function useImportAction() {
  return useContextMutation(({ id, step, createDepartments }: { id: string; step: 'preview' | 'apply' | 'discard'; createDepartments?: boolean }) =>
    step === 'apply' ? contextApi.apply(id)
      : step === 'discard' ? contextApi.discard(id)
        : contextApi.repreview(id, !!createDepartments));
}

/** Open risk & opportunity entries, for linking an objective (objectives feature). */
export function useRisksOpportunities(params?: Params) {
  return useRegister('risks', params);
}
