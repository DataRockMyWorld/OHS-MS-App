import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { getOverview } from '../api/dashboardApi';

export const dashboardKeys = {
  all: ['dashboard'] as const,
  overview: (month: string) => [...dashboardKeys.all, 'overview', month] as const,
};

export function useOverview(month: string) {
  return useQuery({
    queryKey: dashboardKeys.overview(month),
    queryFn: () => getOverview(month),
    placeholderData: keepPreviousData, // keep the page steady while switching months
    staleTime: 60_000,
  });
}
