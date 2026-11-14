import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { monthlyReportsApi } from '../api/monthlyReportsApi';

export const reportKeys = {
  all: ['monthly-reports'] as const,
  list: ['monthly-reports', 'list'] as const,
  month: (month: string) => ['monthly-reports', 'month', month] as const,
  inputs: ['monthly-reports', 'inputs'] as const,
};

export function useReportList() {
  return useQuery({ queryKey: reportKeys.list, queryFn: monthlyReportsApi.list });
}

/** Polls while an approved PDF is still being generated. */
export function useReportMonth(month: string) {
  return useQuery({
    queryKey: reportKeys.month(month),
    queryFn: () => monthlyReportsApi.get(month),
    retry: (count, error) => (error as { response?: { status?: number } }).response?.status !== 404 && count < 2,
    refetchInterval: (query) =>
      query.state.data?.snapshots.some((s) => s.pdf_status === 'pending') ? 3000 : false,
  });
}

export function useInputDefinitions(enabled: boolean) {
  return useQuery({ queryKey: reportKeys.inputs, queryFn: monthlyReportsApi.inputDefinitions, enabled });
}

export function useReportMutation<A, R>(call: (arg: A) => Promise<R>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: call,
    onSuccess: () => { void qc.invalidateQueries({ queryKey: reportKeys.all }); },
  });
}
