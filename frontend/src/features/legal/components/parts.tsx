import { cn } from '@/lib/utils';
import { APPLICABILITY_LABELS, APPLICABILITY_TONE, STATUS_CELL, STATUS_LABELS, type Applicability, type Status } from '../types';

export function StatusBadge({ status, label }: { status: Status; label?: string }) {
  return (
    <span className={cn('inline-flex whitespace-nowrap rounded-sm px-1.5 py-0.5 text-xs',
      STATUS_CELL[status] ?? 'border border-neutral-300 text-neutral-600')}>
      {label ?? STATUS_LABELS[status]}
    </span>
  );
}

export function ApplicabilityBadge({ value, label }: { value: Applicability; label?: string }) {
  return (
    <span className={cn('inline-flex whitespace-nowrap rounded-sm border px-1.5 py-0.5 text-xs', APPLICABILITY_TONE[value])}>
      {label ?? APPLICABILITY_LABELS[value]}
    </span>
  );
}
