import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';
import { input, label } from '@/features/context/format';
import type { YearStatus } from '../types';

export function Badge({ fill, children }: { fill?: string; children: ReactNode }) {
  return (
    <span className={cn('inline-flex whitespace-nowrap rounded-sm px-1.5 py-0.5 text-xs text-ink', fill ?? 'border border-neutral-300 text-neutral-700')}>
      {children}
    </span>
  );
}

const YEAR_TONE: Record<YearStatus, string> = {
  proposed: 'border-amber-500 bg-amber-50 text-amber-900', approved: 'border-emerald-600 bg-emerald-50 text-emerald-900',
  closed: 'border-neutral-400 bg-neutral-100 text-neutral-700',
};
export function YearBadge({ status, text }: { status: YearStatus; text: string }) {
  return <span className={cn('inline-flex rounded-sm border px-1.5 py-0.5 text-xs', YEAR_TONE[status])}>{text}</span>;
}

export function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={on}
            className={cn('rounded-sm px-2.5 py-1 text-xs', on ? 'bg-accent text-white' : 'border border-divider bg-paper text-ink')}>
      {children}
    </button>
  );
}

/** Asked for whenever the plan is approved: plan changes are refused without it. */
export function Reason({ id, value, onChange }: { id: string; value: string; onChange: (v: string) => void }) {
  return (
    <div className="sm:col-span-2">
      <label className={label} htmlFor={id}>Reason for the change</label>
      <input id={id} className={input} value={value} onChange={(e) => onChange(e.target.value)} />
      <p className="mt-1 text-xs text-neutral-600">The plan is approved. Changing its objectives, targets, weights or steps needs a reason; progress, figures and scores do not.</p>
    </div>
  );
}
