import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { legalApi } from './api';

type Params = Record<string, string | string[] | undefined>;
const all = ['legal'] as const;

export const useRequirements = (params?: Params) =>
  useQuery({ queryKey: [...all, 'requirements', params ?? {}], queryFn: () => legalApi.requirements.list(params), staleTime: 30_000 });
export const useRequirement = (id?: string) =>
  useQuery({ queryKey: [...all, 'requirement', id], queryFn: () => legalApi.requirements.get(id!), enabled: !!id });
export const useSources = (params?: Params) =>
  useQuery({ queryKey: [...all, 'sources', params ?? {}], queryFn: () => legalApi.sources.list(params), staleTime: 60_000 });
export const useRenewals = (params?: Params) =>
  useQuery({ queryKey: [...all, 'renewals', params ?? {}], queryFn: () => legalApi.renewals.list(params), staleTime: 30_000 });
export const useDecisions = () =>
  useQuery({ queryKey: [...all, 'decisions'], queryFn: () => legalApi.decisions.list(), staleTime: 30_000 });
export const useLegalSummary = () =>
  useQuery({ queryKey: [...all, 'summary'], queryFn: legalApi.summary, staleTime: 30_000 });
export const useLegalReviews = () => useQuery({ queryKey: [...all, 'reviews'], queryFn: legalApi.reviews });

/** Any register write refreshes the register and the overview. */
function useLegalMutation<A, T>(fn: (args: A) => Promise<T>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: all });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });
}

type Table = 'requirements' | 'sources' | 'renewals' | 'decisions';
export const useSave = (t: Table) =>
  useLegalMutation(({ id, data }: { id?: string; data: Record<string, unknown> }) =>
    (legalApi[t].save(id, data) as Promise<unknown>).then((saved) => saved as { id: string }));
export const useRemove = (t: Table) => useLegalMutation((id: string) => legalApi[t].remove(id));
export const useEvaluate = (id: string) => useLegalMutation((data: Record<string, unknown>) => legalApi.evaluate(id, data));
export const useAddLegalReview = () => useLegalMutation((data: Record<string, unknown>) => legalApi.addReview(data));

/** AI requests are answered by a worker: poll until done or failed. */
export const useAiRequest = (id?: string) =>
  useQuery({
    queryKey: [...all, 'ai', id], queryFn: () => legalApi.ai.get(id!), enabled: !!id,
    refetchInterval: (q) => (q.state.data?.status === 'pending' ? 1500 : false),
  });
export const useAiHistory = (kind: 'ask' | 'update') =>
  useQuery({ queryKey: [...all, 'ai-history', kind], queryFn: () => legalApi.ai.list(kind) });
export const useStartAi = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: legalApi.ai.start,
    onSuccess: () => qc.invalidateQueries({ queryKey: [...all, 'ai-history'] }),
  });
};
export const useAcceptSuggestion = (id: string) =>
  useLegalMutation(({ index, edits }: { index: number; edits?: Record<string, string> }) => legalApi.ai.accept(id, index, edits));
