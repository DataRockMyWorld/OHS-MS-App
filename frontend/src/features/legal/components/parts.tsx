import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';
import {
  APPLICABILITY_LABELS, APPLICABILITY_TONE, STATUS_CELL, STATUS_LABELS, type Applicability, type LegalSummary,
  type Status,
} from '../types';

export function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={on}
            className={cn('rounded-sm px-2.5 py-1 text-xs', on ? 'bg-accent text-white' : 'border border-divider bg-paper text-ink')}>
      {children}
    </button>
  );
}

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

const SEGMENTS: [Status, string][] = [
  ['compliant', 'bg-[#9CD3AE]'], ['partially_compliant', 'bg-[#E9A3A3]'], ['non_compliant', 'bg-[#D46A6A]'],
  ['not_assessed', 'bg-[#F5DC8C]'], ['not_applicable', 'bg-neutral-300'],
];

/** Where the register stands: one bar, segments in the workbook's status colours, every count labelled. */
export function StatusBar({ counts, onPick }: { counts: LegalSummary['by_status']; onPick: (s: Status) => void }) {
  const total = Object.values(counts).reduce((a, b) => a + b, 0);
  if (!total) return null;
  return (
    <div className="space-y-2">
      <div className="flex h-3 overflow-hidden rounded-full bg-neutral-100" role="img"
           aria-label={SEGMENTS.map(([s]) => `${STATUS_LABELS[s]} ${counts[s]}`).join(', ')}>
        {SEGMENTS.filter(([s]) => counts[s]).map(([s, fill]) => (
          <div key={s} className={cn(fill, 'h-full border-r border-paper last:border-r-0')} style={{ width: `${(counts[s] / total) * 100}%` }} />
        ))}
      </div>
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-neutral-700">
        {SEGMENTS.map(([s, fill]) => (
          <li key={s}>
            <button type="button" onClick={() => onPick(s)} className="inline-flex items-center gap-1.5 hover:text-ink hover:underline">
              <span className={cn('h-2.5 w-2.5 rounded-sm', fill)} aria-hidden />
              {STATUS_LABELS[s]} <b className="tabular-nums">{counts[s]}</b>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** A figure that filters the register when clicked. */
export function Tile({ value, label, hint, tone, onClick }: {
  value: ReactNode; label: string; hint?: string; tone?: 'warn' | 'bad' | 'good'; onClick?: () => void;
}) {
  const accent = { warn: 'border-l-amber-400', bad: 'border-l-red-500', good: 'border-l-emerald-500' }[tone ?? 'warn'] ?? '';
  const Tag = onClick ? 'button' : 'div';
  return (
    <Tag type={onClick ? 'button' : undefined} onClick={onClick}
         className={cn('flex flex-col rounded border border-l-[3px] border-divider bg-paper px-3 py-2 text-left',
           tone ? accent : 'border-l-accent-400', onClick && 'hover:border-accent-400')}>
      <span className="font-heading text-2xl font-medium lining-nums tabular-nums text-ink">{value}</span>
      <span className="text-sm text-ink">{label}</span>
      {hint && <span className="text-xs text-neutral-600">{hint}</span>}
    </Tag>
  );
}
