import { cn } from '@/lib/utils';
import { creditLabel } from '../format';
import type { PIListItem } from '../types';


/** Status wording from the prototype: "Submitted · pending review", "Accepted · credit Sep 2026". */
export default function PIStatusTag({ pi, className }: { pi: Pick<PIListItem, 'status' | 'credit_month' | 'is_duplicate'>; className?: string }) {
  const text = {
    submitted: 'Submitted · pending review',
    info_requested: 'Info requested',
    accepted: `Accepted · credit ${creditLabel(pi.credit_month)}`,
    rejected: 'Not accepted',
  }[pi.status];
  return (
    <span className={cn(
      'inline-block rounded-sm px-2 py-0.5 text-xs',
      pi.status === 'accepted' && 'bg-accent-100 text-accent-800',
      pi.status === 'submitted' && 'bg-neutral-200 text-neutral-800',
      pi.status === 'info_requested' && 'border border-accent-500 text-accent-800',
      pi.status === 'rejected' && 'border border-neutral-400 text-neutral-700',
      className,
    )}>
      {text}{pi.status === 'accepted' && pi.is_duplicate ? ' · duplicate' : ''}
    </span>
  );
}
