import { useQuery } from '@tanstack/react-query';
import { correctiveActionsApi } from '@/features/corrective_actions/api/correctiveActionsApi';
import type { CAListItem } from '@/features/corrective_actions/types/ca.types';

/**
 * Fetches the corrective actions linked to a given investigation.
 * Used by the report generation flow to get CA data without
 * modifying the investigation detail serializer.
 */
export function useInvestigationCAs(investigationId: string) {
  return useQuery({
    queryKey: ['investigation-cas', investigationId],
    queryFn: async (): Promise<CAListItem[]> => {
      // The list endpoint is paginated (25 per page); only the first page is
      // included in the report.
      const response = await correctiveActionsApi.list({
        source_investigation: investigationId,
      });
      return response.results ?? [];
    },
    enabled: !!investigationId,
    staleTime: 60_000,
  });
}
