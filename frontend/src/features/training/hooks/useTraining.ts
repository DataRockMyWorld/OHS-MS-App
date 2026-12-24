import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { trainingApi } from '../api/trainingApi';

export const trainingKeys = {
  all: ['training'] as const,
  overview: ['training', 'overview'] as const,
  matrix: ['training', 'matrix'] as const,
  requirements: ['training', 'requirements'] as const,
  employees: ['training', 'employees'] as const,
  profile: (id: string) => ['training', 'profile', id] as const,
  me: ['training', 'me'] as const,
  record: (e: string, r: string) => ['training', 'record', e, r] as const,
  authorizations: ['training', 'authorizations'] as const,
  authorization: (id: string) => ['training', 'authorization', id] as const,
  sessions: (p: object) => ['training', 'sessions', p] as const,
  session: (id: string) => ['training', 'session', id] as const,
};

export const useOverview = (enabled = true) => useQuery({ queryKey: trainingKeys.overview, queryFn: trainingApi.overview, enabled });
export const useMatrix = (enabled = true) => useQuery({ queryKey: trainingKeys.matrix, queryFn: trainingApi.matrix, enabled });
export const useRequirements = (enabled = true) =>
  useQuery({ queryKey: trainingKeys.requirements, queryFn: trainingApi.requirements, enabled });
export const useEmployees = (enabled = true) => useQuery({ queryKey: trainingKeys.employees, queryFn: trainingApi.employees, enabled });
export const useProfile = (id: string | undefined) =>
  useQuery({ queryKey: trainingKeys.profile(id ?? ''), queryFn: () => trainingApi.profile(id!), enabled: Boolean(id) });
export const useMyTraining = (enabled = true) => useQuery({ queryKey: trainingKeys.me, queryFn: trainingApi.me, enabled });
export const useRecord = (e: string, r: string) =>
  useQuery({ queryKey: trainingKeys.record(e, r), queryFn: () => trainingApi.record(e, r), enabled: Boolean(e && r) });
export const useAuthorizations = (enabled = true) =>
  useQuery({ queryKey: trainingKeys.authorizations, queryFn: trainingApi.authorizations, enabled });
export const useAuthorization = (id: string) =>
  useQuery({ queryKey: trainingKeys.authorization(id), queryFn: () => trainingApi.authorization(id), enabled: Boolean(id) });
export const useSessions = (p: { year?: number | string; status?: string }, enabled = true) =>
  useQuery({ queryKey: trainingKeys.sessions(p), queryFn: () => trainingApi.sessions(p), enabled });
export const useSession = (id: string) =>
  useQuery({ queryKey: trainingKeys.session(id), queryFn: () => trainingApi.session(id), enabled: Boolean(id) });

/** Any training change refreshes the matrix, profiles, plan and counts. */
export function useTrainingMutation<A, R>(call: (arg: A) => Promise<R>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: call,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: trainingKeys.all });
      void qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });
}
