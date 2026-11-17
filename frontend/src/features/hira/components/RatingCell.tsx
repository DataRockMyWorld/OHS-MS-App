import { cn } from '@/lib/utils';
import type { Rating } from '@/features/context/types';

const FILL: Record<string, string> = { low: 'bg-[#00B050]', medium: 'bg-[#FFFF00]', high: 'bg-[#FF0000]' };

/** A rating in the workbook's colours: the score on its fill, then the band. */
export default function RatingCell({ rating, size = 'md' }: { rating: Rating | null | undefined; size?: 'md' | 'lg' }) {
  if (!rating) return <span className="text-sm text-neutral-500">Not scored</span>;
  return (
    <span className="inline-flex items-center gap-2">
      <span className={cn('inline-flex items-center justify-center font-semibold tabular-nums lining-nums text-black',
        FILL[rating.tone] ?? 'bg-neutral-200', size === 'lg' ? 'h-9 min-w-[3rem] px-2 text-lg' : 'h-7 min-w-[2.25rem] px-1.5 text-sm')}
            title={`Probability ${rating.probability} × effect ${rating.effect}`}>
        {rating.score}
      </span>
      <span className="text-sm">{rating.label}</span>
    </span>
  );
}
