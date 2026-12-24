import { formatDate } from '@/lib/utils';
import type { CellStatus, CompactCell, Cell } from './types';

export { apiError, ghost, input, label, openBlob, primary, secondary, today } from '@/features/documents/format';

/** The workbook's codes as symbol + word — never colour alone. */
export const CELL: Record<CellStatus, { symbol: string; word: string; tone: string; fill: string }> = {
  closed:         { symbol: '✓', word: 'Closed',        tone: 'text-emerald-800', fill: 'bg-[#DDF1E3]' },
  gap:            { symbol: '✕', word: 'Gap',           tone: 'text-red-800',     fill: 'bg-[#FBE3E1]' },
  expired:        { symbol: '✕', word: 'Expired',       tone: 'text-red-800',     fill: 'bg-[#FBE3E1]' },
  not_assessed:   { symbol: '○', word: 'Not assessed',  tone: 'text-neutral-700', fill: 'bg-paper' },
  conditional:    { symbol: '?', word: 'Assign or N/A', tone: 'text-amber-900',   fill: 'bg-[#FFF2CC]' },
  not_applicable: { symbol: '—', word: 'N/A',           tone: 'text-neutral-500', fill: 'bg-neutral-50' },
  not_required:   { symbol: '',  word: '',              tone: 'text-neutral-400', fill: 'bg-neutral-50' },
};

export function cellNotes(c: Pick<Cell, 'evidence_needed' | 'expiring' | 'valid_until' | 'restrictions'> | null): string[] {
  if (!c) return [];
  const notes: string[] = [];
  if (c.evidence_needed) notes.push('evidence date needed');
  if (c.expiring && c.valid_until) notes.push(`refresher due ${formatDate(c.valid_until)}`);
  if (c.restrictions) notes.push('⚠ restricted');
  return notes;
}

export function compactNotes(c: CompactCell): string {
  return [c.n && 'evidence date needed', c.e && 'refresher due soon'].filter(Boolean).join(' · ');
}

export function sessionDate(s: { planned_date: string | null; date_is_month: boolean; actual_date?: string | null; status?: string }): string {
  const d = s.status === 'held' && s.actual_date && !s.date_is_month ? s.actual_date : s.planned_date;
  if (!d) return '—';
  if (s.date_is_month) return new Date(`${d}T00:00:00`).toLocaleDateString('en-GB', { month: 'short', year: 'numeric' });
  return formatDate(d);
}

export const AUTH_STATUS_TONE: Record<string, string> = {
  Authorized: 'bg-[#DDF1E3] text-emerald-900',
  'Supervised only': 'bg-[#E3ECF7] text-accent-900',
  Restricted: 'bg-[#FFF2CC] text-amber-900',
  'Hold / verify': 'bg-[#FBE3E1] text-red-900',
  'Review overdue': 'bg-[#FBE3E1] text-red-900',
  Pending: 'bg-neutral-100 text-neutral-700',
  Superseded: 'bg-neutral-100 text-neutral-500 line-through',
};
