import { formatDate } from '@/lib/utils';
import type { Cell } from './types';

export { apiError, ghost, input, label, openBlob, primary, secondary, today } from '@/features/documents/format';

/** A matrix cell in symbols and words — never colour alone (prototype legend). */
export function cellText(cell: Cell): { symbol: string; text: string; detail: string[] } {
  const detail: string[] = [];
  if (cell.competence) {
    detail.push({ verified: 'competence ✓', not_assessed: 'competence pending', gap: 'competence gap', supervised: 'under supervision' }[cell.competence]);
  }
  if (cell.authorization) detail.push(cell.authorization === 'authorized' ? 'authorized' : 'not authorized');
  if (cell.restrictions) detail.push('⚠ restricted');
  switch (cell.status) {
    case 'not_required': return { symbol: '—', text: 'Not required', detail: [] };
    case 'not_applicable': return { symbol: '—', text: 'Not applicable', detail: [] };
    case 'expired': return { symbol: '✕', text: `Expired ${formatDate(cell.valid_until)}`, detail };
    case 'not_done': return { symbol: '○', text: 'Not completed', detail };
    default:
      return { symbol: '✓', text: cell.valid_until ? `Current to ${formatDate(cell.valid_until)}` : 'Current', detail };
  }
}

export function cellTone(cell: Cell): string {
  if (cell.compliant === null) return 'text-neutral-500';
  if (cell.compliant) return cell.expiring ? 'text-amber-800' : 'text-emerald-800';
  return 'text-red-800';
}
