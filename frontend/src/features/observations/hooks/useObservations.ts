import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { observationsApi } from '../api/observationsApi';
import type { PotentialIncident } from '../types';

export const piKeys = {
  all: ['potential-incidents'] as const,
  list: (params: object) => ['potential-incidents', 'list', params] as const,
  detail: (id: string) => ['potential-incidents', 'detail', id] as const,
  counts: ['potential-incidents', 'counts'] as const,
  issues: (params: object) => ['issues', 'list', params] as const,
  issue: (id: string) => ['issues', 'detail', id] as const,
  league: (month: string) => ['pi-league', month] as const,
  targets: ['pi-targets'] as const,
};

export function usePIs(params: { status?: string; month?: string; mine?: 1; page?: number }) {
  return useQuery({ queryKey: piKeys.list(params), queryFn: () => observationsApi.list(params) });
}

export function usePI(id: string) {
  return useQuery({ queryKey: piKeys.detail(id), queryFn: () => observationsApi.get(id), enabled: Boolean(id) });
}

export function usePICounts(enabled: boolean) {
  return useQuery({ queryKey: piKeys.counts, queryFn: observationsApi.counts, enabled, staleTime: 60_000 });
}

export function usePossibleDuplicates(id: string, enabled: boolean) {
  return useQuery({
    queryKey: ['potential-incidents', 'duplicates', id],
    queryFn: () => observationsApi.possibleDuplicates(id),
    enabled,
  });
}

/** Wraps a review call so the detail, lists, counts, issues and league refresh. */
export function usePIDecision<A>(id: string, call: (id: string, arg: A) => Promise<PotentialIncident>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (arg: A) => call(id, arg),
    onSuccess: (data) => {
      qc.setQueryData(piKeys.detail(id), data);
      qc.invalidateQueries({ queryKey: piKeys.all });
      qc.invalidateQueries({ queryKey: ['issues'] });
      qc.invalidateQueries({ queryKey: ['pi-league'] });
    },
  });
}

export function useIssues(params: { status?: string; page?: number }) {
  return useQuery({ queryKey: piKeys.issues(params), queryFn: () => observationsApi.issues(params) });
}

export function useIssue(id: string) {
  return useQuery({ queryKey: piKeys.issue(id), queryFn: () => observationsApi.issue(id), enabled: Boolean(id) });
}

export function useLeague(month: string) {
  return useQuery({ queryKey: piKeys.league(month), queryFn: () => observationsApi.league(month) });
}

export function useTargets() {
  return useQuery({ queryKey: piKeys.targets, queryFn: observationsApi.targets });
}

export function useSites() {
  return useQuery({ queryKey: ['sites'], queryFn: observationsApi.sites, staleTime: 10 * 60_000 });
}
