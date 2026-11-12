import { cn } from '@/lib/utils';
import { STATE_TONE } from '../format';
import { STATE_LABELS, type RevisionState } from '../types';

export default function StateTag({ state, className }: { state: RevisionState; className?: string }) {
  return (
    <span className={cn('inline-flex items-center rounded-sm border px-2 py-0.5 text-xs', STATE_TONE[state], className)}>
      {STATE_LABELS[state]}
    </span>
  );
}
