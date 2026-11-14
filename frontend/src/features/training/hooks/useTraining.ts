import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { trainingApi } from '../api/trainingApi';

export const trainingKeys = {
  all: ['training'] as const,
  requirements: ['training', 'requirements'] as const,
  matrix: (role: string) => ['training', 'matrix', role] as const,
  attention: ['training', 'attention'] as const,
  worker: (id: string) => ['training', 'worker', id] as const,
  record: (u: string, r: string) => ['training', 'record', u, r] as const,
  sessions: (p: object) => ['training', 'sessions', p] as const,
  session: (id: string) => ['training', 'session', id] as const,
};

export const useRequirements = (enabled = true) =>
  useQuery({ queryKey: trainingKeys.requirements, queryFn: trainingApi.requirements, enabled });
export const useMatrix = (role: string, enabled = true) =>
  useQuery({ queryKey: trainingKeys.matrix(role), queryFn: () => trainingApi.matrix(role), enabled: enabled && Boolean(role) });
export const useTrainingAttention = (enabled: boolean) =>
  useQuery({ queryKey: trainingKeys.attention, queryFn: trainingApi.attention, enabled });
export const useWorkerProfile = (id: string | undefined) =>
  useQuery({ queryKey: trainingKeys.worker(id ?? ''), queryFn: () => trainingApi.worker(id!), enabled: Boolean(id) });
export const useRecord = (u: string, r: string) =>
  useQuery({ queryKey: trainingKeys.record(u, r), queryFn: () => trainingApi.record(u, r), enabled: Boolean(u && r) });
export const useSessions = (p: { status?: string; page?: number }) =>
  useQuery({ queryKey: trainingKeys.sessions(p), queryFn: () => trainingApi.sessions(p) });
export const useSession = (id: string) =>
  useQuery({ queryKey: trainingKeys.session(id), queryFn: () => trainingApi.session(id), enabled: Boolean(id) });

/** Any training change refreshes the matrix, profiles, sessions and attention counts. */
export function useTrainingMutation<A, R>(call: (arg: A) => Promise<R>) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: call, onSuccess: () => { void qc.invalidateQueries({ queryKey: trainingKeys.all }); } });
}
