import { cn } from '@/lib/utils';
import type { ReactNode } from 'react';

type Accent = 'default' | 'primary' | 'success' | 'warning' | 'danger' | 'info';

const accentText: Record<Accent, string> = {
  default: 'text-accent-800',
  primary: 'text-accent-800',
  success: 'text-emerald-600',
  warning: 'text-amber-600',
  danger:  'text-red-600',
  info:    'text-blue-600',
};

const accentBorder: Record<Accent, string> = {
  default: 'border-l-accent',
  primary: 'border-l-accent',
  success: 'border-l-emerald-400',
  warning: 'border-l-amber-400',
  danger:  'border-l-red-400',
  info:    'border-l-accent-400',
};

interface StatCardProps {
  label: string;
  value: number | string | undefined;
  description?: string;
  accent?: Accent;
  icon?: ReactNode;
  className?: string;
}

export default function StatCard({
  label,
  value,
  description,
  accent = 'default',
  icon,
  className,
}: StatCardProps) {
  return (
    <div
      className={cn(
        'card border-l-[3px]',
        accentBorder[accent],
        'pl-5 pr-5 py-5',
        className,
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex-1 min-w-0">
          <p className="text-[13px] text-ink">{label}</p>
          <p className={cn('mt-2 font-heading text-[28px] font-medium leading-none tabular-nums', accentText[accent])}>
            {value ?? '—'}
          </p>
          {description && (
            <p className="mt-1.5 text-xs text-neutral-600">{description}</p>
          )}
        </div>
        {icon && (
          <div className="flex items-center justify-center w-9 h-9 rounded-xl bg-stone-50 border border-stone-100 text-slate-400 shrink-0">
            {icon}
          </div>
        )}
      </div>
    </div>
  );
}
