import { cn } from '@/lib/utils';
import { cellText, cellTone } from '../format';
import type { Cell } from '../types';

export default function CellLabel({ cell, compact }: { cell: Cell; compact?: boolean }) {
  const t = cellText(cell);
  return (
    <span className={cn('block text-left leading-snug', cellTone(cell))}>
      <span className="font-medium">{t.symbol} {t.text}</span>
      {cell.expiring && <span className="text-xs"> · expiring</span>}
      {t.detail.length > 0 && (
        <span className={cn('block text-xs', compact ? 'text-neutral-600' : '')}>{t.detail.join(' · ')}</span>
      )}
    </span>
  );
}
