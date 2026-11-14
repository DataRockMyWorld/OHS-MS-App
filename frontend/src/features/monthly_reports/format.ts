import type { Figure } from './types';

export { apiError, ghost, input, label, openBlob, primary, secondary } from '@/features/documents/format';

export function monthLabel(month: string, style: 'long' | 'short' = 'long'): string {
  const [y, m] = month.split('-').map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString('en-GB', { month: style, year: 'numeric' });
}

/** A figure's value; null is "—" (missing), never 0. */
export function formatValue(value: number | null | undefined, unit: Figure['unit'] | string = 'count'): string {
  if (value === null || value === undefined) return '—';
  if (unit === 'percent') return `${value}%`;
  return Number.isInteger(value) ? value.toLocaleString('en-GB') : value.toLocaleString('en-GB', { maximumFractionDigits: 2 });
}

export function currentMonth(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
}
