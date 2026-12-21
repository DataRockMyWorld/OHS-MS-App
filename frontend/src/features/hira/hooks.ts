import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { hiraApi } from './api';

type Params = Record<string, string | undefined>;
const all = ['hira'] as const;

export const useAreas = () => useQuery({ queryKey: [...all, 'areas'], queryFn: hiraApi.areas, staleTime: 60_000 });
export const useHazards = (params?: Params) =>
  useQuery({ queryKey: [...all, 'hazards', params ?? {}], queryFn: () => hiraApi.hazards(params), staleTime: 30_000 });
export const useHazard = (id?: string) =>
  useQuery({ queryKey: [...all, 'hazard', id], queryFn: () => hiraApi.hazard(id!), enabled: !!id });
export const useHiraSummary = (assessment?: string) =>
  useQuery({ queryKey: [...all, 'summary', assessment ?? ''], queryFn: () => hiraApi.summary(assessment), staleTime: 30_000 });
export const useValidation = () => useQuery({ queryKey: [...all, 'validation'], queryFn: hiraApi.validation });
export const useHiraReviews = () => useQuery({ queryKey: [...all, 'reviews'], queryFn: hiraApi.reviews });

/** Any HIRA write refreshes the register, the matrix counts and the overview. */
function useHiraMutation<A, T>(fn: (args: A) => Promise<T>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: all });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });
}

export const useSaveHazard = () =>
  useHiraMutation(({ id, data }: { id?: string; data: Record<string, unknown> }) => hiraApi.save(id, data));
export const useDeleteHazard = () => useHiraMutation((id: string) => hiraApi.remove(id));
export const useVerifyControls = (id: string) =>
  useHiraMutation((data: { evidence: string; verified_on: string }) => hiraApi.verify(id, data));
export const useAddHiraReview = () => useHiraMutation((data: Record<string, unknown>) => hiraApi.addReview(data));
export const useSaveArea = () =>
  useHiraMutation(({ id, data }: { id?: string; data: Record<string, string> }) => hiraApi.saveArea(id, data));
export const useSaveValidation = () =>
  useHiraMutation(({ id, data }: { id?: string; data: Record<string, string> }) => hiraApi.saveValidation(id, data));
