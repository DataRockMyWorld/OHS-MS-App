import { cn } from '@/lib/utils';

export { apiError, ghost, input, label, openBlob, primary, secondary, today } from '@/features/documents/format';

/** Band chip colours by tone; the label is always shown, never colour alone. */
export const TONE_CLASS: Record<string, string> = {
  low: 'border-emerald-600 bg-emerald-50 text-emerald-900',
  medium: 'border-amber-500 bg-amber-50 text-amber-900',
  high: 'border-red-600 bg-red-50 text-red-900',
};

export function toneClass(tone: string | undefined): string {
  return cn('inline-flex items-center gap-1 whitespace-nowrap rounded-sm border px-1.5 py-0.5 text-xs tabular-nums',
    TONE_CLASS[tone ?? ''] ?? 'border-divider text-neutral-600');
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** Every word must appear somewhere in the row's texts. */
export function matches(q: string, texts: (string | null | undefined)[]): boolean {
  const all = texts.join(' ').toLowerCase();
  return q.toLowerCase().split(/\s+/).every((w) => all.includes(w));
}
