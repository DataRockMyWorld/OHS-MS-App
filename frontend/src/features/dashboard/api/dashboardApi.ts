import apiClient from '@/lib/axios';
import type { Overview } from '../types/dashboard.types';

export async function getOverview(month: string): Promise<Overview> {
  const { data } = await apiClient.get<Overview>('/dashboard/', { params: { month } });
  return data;
}
