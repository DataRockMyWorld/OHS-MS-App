import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { objectivesApi } from './api';

type Data = Record<string, unknown>;
type Part = 'indicators' | 'steps';
const all = ['objectives'] as const;

export const useYears = () => useQuery({ queryKey: [...all, 'years'], queryFn: objectivesApi.years, staleTime: 30_000 });
export const useObjectives = (year?: number, enabled = true) =>
  useQuery({ queryKey: [...all, 'list', year ?? 'all'], queryFn: () => objectivesApi.list(year), enabled, staleTime: 30_000 });
export const useObjective = (id?: string) =>
  useQuery({ queryKey: [...all, 'one', id], queryFn: () => objectivesApi.get(id!), enabled: !!id });
/** The PI tracker's figure for a period, for HSE to confirm. */
export const usePiFigure = (indicator: string, period: string, enabled: boolean) =>
  useQuery({ queryKey: [...all, 'pi', indicator, period], queryFn: () => objectivesApi.suggestion(indicator, period), enabled });

/** Any write refreshes the register and the overview. */
function useWrite<A, T>(fn: (args: A) => Promise<T>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: all });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });
}

export const useCreateYear = () => useWrite((year: number) => objectivesApi.createYear(year));
export const useApproveYear = (id: string) => useWrite((data: Data) => objectivesApi.approve(id, data));
export const useCloseYear = (id: string) => useWrite((note: string) => objectivesApi.close(id, note));
export const useSaveObjective = () => useWrite(({ id, data }: { id?: string; data: Data }) => objectivesApi.save(id, data));
export const useRemoveObjective = () => useWrite(({ id, reason }: { id: string; reason: string }) => objectivesApi.remove(id, reason));
export const useSavePart = (kind: Part, objective: string) =>
  useWrite(({ id, data }: { id?: string; data: Data }) => objectivesApi.savePart(kind, objective, id, data));
export const useRemovePart = (kind: Part) => useWrite(({ id, reason }: { id: string; reason: string }) => objectivesApi.removePart(kind, id, reason));
export const useMeasure = (indicator: string) => useWrite((data: Data) => objectivesApi.measure(indicator, data));
export const useScore = (objective: string) => useWrite((data: Data) => objectivesApi.score(objective, data));
